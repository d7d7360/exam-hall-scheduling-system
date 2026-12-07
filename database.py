"""
====================================================
  ملف قاعدة البيانات - database.py
  مشروع: نظام جدولة اختبارات القاعات
====================================================
"""

import sqlite3
import hashlib
import hmac
import os
import shutil
from datetime import datetime, timedelta


BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DB_PATH    = os.path.join(BASE_DIR, "exam_scheduler.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")


def get_connection():
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    """
    ينتج تجزئة آمنة بصيغة:  pbkdf2$<iterations>$<salt_hex>$<hash_hex>
    (بدلاً من SHA-256 المجرّد الذي كان عرضة لهجمات جداول القوس قزح).
    """
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                             salt, PBKDF2_ITERATIONS)
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """
    يتحقق من كلمة المرور. يدعم الصيغة الجديدة (pbkdf2) والقديمة (sha256)
    حتى لا تتعطّل الحسابات المُنشأة قبل التحديث.
    """
    if not stored:
        return False
    if stored.startswith("pbkdf2$"):
        try:
            _, iters, salt_hex, hash_hex = stored.split("$")
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex), int(iters))
            return hmac.compare_digest(dk.hex(), hash_hex)
        except Exception:
            return False
    # صيغة قديمة: SHA-256 مجرّد
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored)


def _normalize_capacity(value) -> str:
    """
    يوحّد قيمة السعة إلى إحدى الفئات النصية الثلاث المعتمدة،
    حتى لو مُرِّرت كرقم (كان الكود يخزّن 200/100/49 أحياناً ونصاً أحياناً).
    """
    CATS = ("أكثر من 100 طالب", "من 50 إلى 100 طالب", "أقل من 50 طالب")
    v = str(value).strip()
    if v in CATS:
        return v
    try:
        n = int(float(v))
    except Exception:
        return CATS[2]
    if n > 100:
        return CATS[0]
    if n >= 50:
        return CATS[1]
    return CATS[2]


def initialize_database():
    """
    تُنشئ قاعدة البيانات وجميع الجداول إذا لم تكن موجودة.
    تدعم الترقية (Migration) من الإصدارات القديمة.
    """
    conn   = get_connection()
    cursor = conn.cursor()

    # ── جدول المستخدمين ────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            username        TEXT    NOT NULL UNIQUE,
            password        TEXT    NOT NULL,
            full_name       TEXT    NOT NULL,
            role            TEXT    NOT NULL DEFAULT 'staff',
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until    TEXT,
            created_at      TEXT    DEFAULT (datetime('now','localtime'))
        )
    """)

    # ── جدول القاعات ───────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS halls (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL UNIQUE,
            capacity    TEXT NOT NULL DEFAULT 'أقل من 50 طالب',
            building    TEXT,
            floor       TEXT,
            hall_type   TEXT    NOT NULL DEFAULT 'regular',
            is_active   INTEGER NOT NULL DEFAULT 1,
            notes       TEXT
        )
    """)

    # ── جدول المواد ────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            code            TEXT    NOT NULL UNIQUE,
            name            TEXT    NOT NULL,
            department      TEXT,
            student_count   INTEGER NOT NULL DEFAULT 0 CHECK(student_count >= 0),
            instructor_name TEXT,
            is_active       INTEGER NOT NULL DEFAULT 1
        )
    """)

    # ── جدول الاختبارات ────────────────────────────
    # doctor_name حقل مستقل — لا يُخزّن في notes
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS exams (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id           INTEGER NOT NULL,
            hall_id             INTEGER NOT NULL,
            exam_date           TEXT    NOT NULL,
            start_time          TEXT    NOT NULL,
            end_time            TEXT    NOT NULL,
            doctor_name         TEXT    NOT NULL DEFAULT '',
            status              TEXT    NOT NULL DEFAULT 'scheduled',
            notes               TEXT,
            created_by_user_id  INTEGER,
            created_at          TEXT    DEFAULT (datetime('now','localtime')),

            FOREIGN KEY (course_id)          REFERENCES courses(id) ON DELETE CASCADE,
            FOREIGN KEY (hall_id)            REFERENCES halls(id)   ON DELETE CASCADE,
            FOREIGN KEY (created_by_user_id) REFERENCES users(id)   ON DELETE SET NULL
        )
    """)

    # ── جدول سجل العمليات ──────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER,
            action     TEXT NOT NULL,
            details    TEXT,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
    """)

    # ── Indexes ─────────────────────────────────────
    # جدول العطل المخصصة
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS custom_holidays (
            date TEXT PRIMARY KEY,
            name TEXT NOT NULL
        )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_exams_date ON exams(exam_date)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_exams_hall ON exams(hall_id, exam_date)")

    # ── Migrations من الإصدار القديم ────────────────
    for col, dfn in [
        ("doctor_name",        "TEXT NOT NULL DEFAULT ''"),
        ("failed_attempts",    "INTEGER NOT NULL DEFAULT 0"),
        ("locked_until",       "TEXT"),
        ("created_by_user_id", "INTEGER"),
    ]:
        try:
            table = "users" if col in ("failed_attempts", "locked_until") else "exams"
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {dfn}")
        except Exception:
            pass

    # نقل اسم الدكتور من notes إلى doctor_name (إصدار قديم)
    old_rows = cursor.execute(
        "SELECT id, notes FROM exams WHERE doctor_name='' AND notes LIKE 'د. %'"
    ).fetchall()
    for row in old_rows:
        n = row["notes"] or ""
        parts  = n.split(" | ", 1)
        doctor = parts[0]
        rest   = parts[1] if len(parts) > 1 else ""
        cursor.execute(
            "UPDATE exams SET doctor_name=?, notes=? WHERE id=?",
            (doctor, rest, row["id"])
        )

    # ── إصلاح البيانات القديمة: توحيد صيغة الوقت إلى 24 ساعة ──
    for r in cursor.execute(
            "SELECT id, start_time, end_time FROM exams").fetchall():
        s_old, e_old = r["start_time"], r["end_time"]
        s_new, e_new = _normalize_time(s_old), _normalize_time(e_old)
        if s_new is None or e_new is None:
            continue
        s_fix, e_fix = _min_to_hhmm(s_new), _min_to_hhmm(e_new)
        if s_fix != s_old or e_fix != e_old:
            cursor.execute("UPDATE exams SET start_time=?, end_time=? WHERE id=?",
                           (s_fix, e_fix, r["id"]))

    # ── إصلاح البيانات القديمة: توحيد صيغة السعة ──
    for r in cursor.execute("SELECT id, capacity FROM halls").fetchall():
        fixed = _normalize_capacity(r["capacity"])
        if fixed != r["capacity"]:
            cursor.execute("UPDATE halls SET capacity=? WHERE id=?", (fixed, r["id"]))

    # ── حساب Admin الافتراضي ────────────────────────
    if not cursor.execute("SELECT id FROM users WHERE username='admin'").fetchone():
        cursor.execute(
            "INSERT INTO users (username,password,full_name,role) VALUES (?,?,?,?)",
            ("admin", hash_password("admin123"), "مدير النظام", "admin")
        )
        print("✅ تم إنشاء حساب الأدمن: admin / admin123")

    conn.commit()
    conn.close()
    print(f"✅ قاعدة البيانات جاهزة: {DB_PATH}")

    # تحديث حالة الاختبارات المنتهية إلى "منتهي"
    n_done = auto_complete_past_exams()
    if n_done:
        print(f"ℹ تم تحديث {n_done} اختبار إلى حالة (منتهي)")

    # نسخ احتياطي تلقائي عند التشغيل
    auto_backup_if_needed()


# ====================================================
#  Audit Log
# ====================================================

def log_action(user_id, action: str, details: str = ""):
    try:
        conn = get_connection()
        conn.execute(
            "INSERT INTO audit_log (user_id, action, details) VALUES (?,?,?)",
            (user_id, action, details)
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


# ====================================================
#  المستخدمون
# ====================================================

def verify_login(username: str, password: str):
    """
    تُعيد (user_dict, None) عند النجاح، أو (None, error_msg) عند الفشل.
    تدعم الإقفال بعد 5 محاولات خاطئة لمدة 30 ثانية.
    """
    conn = get_connection()
    user = conn.execute(
        "SELECT * FROM users WHERE username=?", (username,)
    ).fetchone()
    conn.close()

    if not user:
        return None, "اسم المستخدم أو كلمة المرور غير صحيحة"

    user = dict(user)

    # فحص الإقفال
    if user.get("locked_until"):
        try:
            locked_dt = datetime.strptime(user["locked_until"], "%Y-%m-%d %H:%M:%S")
            if datetime.now() < locked_dt:
                remaining = int((locked_dt - datetime.now()).total_seconds())
                return None, f"الحساب مقفل — حاول بعد {remaining} ثانية"
            # انتهى الإقفال
            conn = get_connection()
            conn.execute(
                "UPDATE users SET failed_attempts=0, locked_until=NULL WHERE id=?",
                (user["id"],)
            )
            conn.commit()
            conn.close()
        except Exception:
            pass

    if not verify_password(password, user["password"]):
        attempts = (user.get("failed_attempts") or 0) + 1
        lock_sql  = None
        if attempts >= 5:
            lock_sql = (datetime.now() + timedelta(seconds=30)).strftime("%Y-%m-%d %H:%M:%S")
            attempts = 0

        conn = get_connection()
        conn.execute(
            "UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?",
            (attempts, lock_sql, user["id"])
        )
        conn.commit()
        conn.close()
        log_action(user["id"], "LOGIN_FAIL", username)

        if lock_sql:
            return None, "تم إقفال الحساب 30 ثانية بسبب تكرار الخطأ"
        return None, "اسم المستخدم أو كلمة المرور غير صحيحة"

    # نجح — نصفّر العداد
    conn = get_connection()
    conn.execute(
        "UPDATE users SET failed_attempts=0, locked_until=NULL WHERE id=?",
        (user["id"],)
    )
    # ترقية تلقائية للتجزئة القديمة (SHA-256) إلى PBKDF2
    if not str(user["password"]).startswith("pbkdf2$"):
        conn.execute("UPDATE users SET password=? WHERE id=?",
                     (hash_password(password), user["id"]))
    conn.commit()
    conn.close()
    log_action(user["id"], "LOGIN_SUCCESS", username)
    user.pop("password", None)   # لا نمرّر التجزئة إلى الواجهة
    return user, None


def get_all_users():
    conn  = get_connection()
    users = conn.execute(
        "SELECT id, username, full_name, role, created_at FROM users ORDER BY id"
    ).fetchall()
    conn.close()
    return [dict(u) for u in users]


def add_user(username: str, password: str, full_name: str, role: str = "staff"):
    # ملاحظة: الإغلاق في finally. النسخة السابقة كانت تغلق داخل try فقط،
    # فعند IntegrityError يبقى الاتصال مفتوحاً بمعاملة كتابة معلّقة،
    # وفي وضع WAL يقفل ذلك القاعدة أمام أي كتابة لاحقة في نفس الجلسة.
    conn = None
    try:
        conn = get_connection()
        conn.execute(
            "INSERT INTO users (username,password,full_name,role) VALUES (?,?,?,?)",
            (username, hash_password(password), full_name, role)
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.close()


def delete_user(user_id: int):
    conn = get_connection()
    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()


def change_password(user_id: int, new_password: str):
    conn = get_connection()
    conn.execute(
        "UPDATE users SET password=? WHERE id=?",
        (hash_password(new_password), user_id)
    )
    conn.commit()
    conn.close()


# ====================================================
#  القاعات
# ====================================================

def get_all_halls(active_only: bool = True):
    conn = get_connection()
    q    = "SELECT * FROM halls WHERE is_active=1 ORDER BY name" if active_only else "SELECT * FROM halls ORDER BY name"
    halls = conn.execute(q).fetchall()
    conn.close()
    return [dict(h) for h in halls]


def add_hall(name, capacity, building="", floor="", hall_type="regular", notes=""):
    conn = None
    try:
        conn = get_connection()
        conn.execute(
            "INSERT INTO halls (name,capacity,building,floor,hall_type,notes) VALUES (?,?,?,?,?,?)",
            (name, _normalize_capacity(capacity), building, floor, hall_type, notes)
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.close()


def deactivate_hall(hall_id: int):
    conn = get_connection()
    conn.execute("UPDATE halls SET is_active=0 WHERE id=?", (hall_id,))
    conn.commit()
    conn.close()


# ====================================================
#  المواد
# ====================================================

def get_all_courses(active_only: bool = True):
    conn = get_connection()
    q    = "SELECT * FROM courses WHERE is_active=1 ORDER BY code" if active_only else "SELECT * FROM courses ORDER BY code"
    courses = conn.execute(q).fetchall()
    conn.close()
    return [dict(c) for c in courses]


def add_course(code, name, department="", student_count=0, instructor_name=""):
    conn = None
    try:
        conn = get_connection()
        conn.execute(
            "INSERT INTO courses (code,name,department,student_count,instructor_name) VALUES (?,?,?,?,?)",
            (code, name, department, student_count, instructor_name)
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.close()


def make_course_code(name: str) -> str:
    """
    يولّد كوداً فريداً للمادة.
    (النسخة السابقة كانت تأخذ أول 10 حروف فقط، فتتصادم بسهولة في العربية:
     "نظم المعلومات الإدارية المتقدمة" و"نظم المعلومات الإدارية التطبيقية"
     ينتجان الكود نفسه، فتُرفض الثانية ثم ينهار الاستدعاء التالي.)
    نضيف بصمة قصيرة من اسم المادة الكامل لضمان التفرّد.
    """
    base = "".join(ch for ch in str(name) if not ch.isspace())[:12] or "COURSE"
    tag  = hashlib.sha256(str(name).encode("utf-8")).hexdigest()[:6].upper()
    return f"{base}-{tag}"


def get_or_create_course(name: str, department: str = "",
                         student_count: int = 0) -> int:
    """
    يُعيد معرّف المادة، ويُنشئها إن لم تكن موجودة.
    يستبدل النمط الذي كان مكرراً في الواجهة والذي كان يرمي StopIteration
    إذا فشل الإدخال (تصادم كود).
    """
    name = (name or "").strip()
    if not name:
        return None
    for c in get_all_courses(active_only=False):
        if c["name"] == name:
            if student_count and not c.get("student_count"):
                conn = get_connection()
                conn.execute("UPDATE courses SET student_count=? WHERE id=?",
                             (student_count, c["id"]))
                conn.commit(); conn.close()
            return c["id"]

    add_course(code=make_course_code(name), name=name,
               department=department, student_count=student_count)
    for c in get_all_courses(active_only=False):
        if c["name"] == name:
            return c["id"]
    return None


def get_or_create_hall(name: str, capacity="أقل من 50 طالب") -> int:
    """يُعيد معرّف القاعة، ويُنشئها إن لم تكن موجودة. لا يرمي StopIteration."""
    name = (name or "").strip()
    if not name:
        return None
    for h in get_all_halls(active_only=False):
        if h["name"] == name:
            return h["id"]
    add_hall(name, capacity)
    for h in get_all_halls(active_only=False):
        if h["name"] == name:
            return h["id"]
    return None


def deactivate_course(course_id: int):
    conn = get_connection()
    conn.execute("UPDATE courses SET is_active=0 WHERE id=?", (course_id,))
    conn.commit()
    conn.close()


# ====================================================
#  الاختبارات
# ====================================================

def _to_minutes(t: str) -> int:
    try:
        h, m = t.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return 0


def _to24h(t: str) -> str:
    """يحوّل أي صيغة وقت إلى HH:MM (24h) نظيفة للتخزين."""
    if not t:
        return "00:00"
    t = str(t).strip().replace("\u202a","").replace("\u202c","")
    if "AM" in t.upper() or "PM" in t.upper():
        try:
            parts  = t.upper().split()
            period = parts[1]
            h, m   = map(int, parts[0].split(":"))
            if period == "AM":
                h = 0 if h == 12 else h
            else:
                h = 12 if h == 12 else h + 12
            return f"{h:02d}:{m:02d}"
        except Exception:
            return t
    try:
        h, m = t.split(":")
        return f"{int(h):02d}:{int(m):02d}"
    except Exception:
        return t


def _normalize_time(t):
    """
    يحوّل أي صيغة وقت (24h أو 12h) إلى عدد دقائق منذ منتصف الليل.
    يُعيد None إذا كانت الصيغة غير صالحة — لا يُعيد 0 صامتاً
    (كان الإرجاع 0 يجعل الأوقات التالفة تبدو كأنها 00:00 فيختفي التعارض).
    """
    if t is None:
        return None
    t = str(t).strip().replace("\u202a", "").replace("\u202b", "") \
                      .replace("\u202c", "").replace("\u200f", "")
    if not t:
        return None
    up = t.upper()
    try:
        if "AM" in up or "PM" in up:
            up = up.replace("AM", " AM").replace("PM", " PM")
            parts = up.split()
            period = parts[-1]
            h, m = map(int, parts[0].split(":")[:2])
            if not (1 <= h <= 12) or not (0 <= m <= 59):
                return None
            if period == "AM":
                h = 0 if h == 12 else h
            else:
                h = 12 if h == 12 else h + 12
            return h * 60 + m
        h, m = map(int, t.split(":")[:2])
        if not (0 <= h <= 23) or not (0 <= m <= 59):
            return None
        return h * 60 + m
    except Exception:
        return None


def _min_to_hhmm(mins: int) -> str:
    return f"{mins // 60:02d}:{mins % 60:02d}"


def check_conflict(hall_id, exam_date, start_time, end_time, exclude_exam_id=None):
    """
    يتحقق من تعارض القاعة. مبدأ العمل: الفشل الآمن (fail-closed)
    — أي وقت غير قابل للقراءة يُعتبر تعارضاً بدل السماح بالحجز.
    """
    ns = _normalize_time(start_time)
    ne = _normalize_time(end_time)
    if ns is None or ne is None or ns >= ne:
        return True   # مدخل غير صالح → امنع الحجز

    conn   = get_connection()
    excl   = "AND id != ?" if exclude_exam_id else ""
    params = [hall_id, exam_date]
    if exclude_exam_id:
        params.append(exclude_exam_id)
    rows = conn.execute(f"""
        SELECT start_time, end_time FROM exams
        WHERE hall_id=? AND exam_date=? AND status!='cancelled' {excl}
    """, params).fetchall()
    conn.close()

    for r in rows:
        rs = _normalize_time(r["start_time"])
        rev = _normalize_time(r["end_time"])
        if rs is None or rev is None or rs >= rev:
            return True   # صف تالف في القاعدة → اعتبره محجوزاً
        if ns < rev and ne > rs:
            return True
    return False


def check_doctor_conflict(doctor_name, exam_date, start_time, end_time,
                          exclude_exam_id=None):
    """
    يتحقق أن الدكتور نفسه غير مرتبط باختبارين في وقت واحد
    (ولو في قاعتين مختلفتين). يُعيد اسم القاعة المتعارضة أو None.
    """
    doctor_name = (doctor_name or "").strip()
    if not doctor_name or doctor_name == "د.":
        return None
    ns = _normalize_time(start_time)
    ne = _normalize_time(end_time)
    if ns is None or ne is None:
        return None

    conn   = get_connection()
    excl   = "AND e.id != ?" if exclude_exam_id else ""
    params = [doctor_name, exam_date]
    if exclude_exam_id:
        params.append(exclude_exam_id)
    rows = conn.execute(f"""
        SELECT e.start_time, e.end_time, h.name AS hall_name
        FROM exams e JOIN halls h ON e.hall_id = h.id
        WHERE e.doctor_name=? AND e.exam_date=?
          AND e.status!='cancelled' {excl}
    """, params).fetchall()
    conn.close()

    for r in rows:
        rs  = _normalize_time(r["start_time"])
        rev = _normalize_time(r["end_time"])
        if rs is None or rev is None:
            continue
        if ns < rev and ne > rs:
            return r["hall_name"]
    return None


def now_minutes() -> int:
    """عدد الدقائق المنقضية من اليوم الحالي."""
    n = datetime.now()
    return n.hour * 60 + n.minute


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def is_past_slot(exam_date: str, start_time: str) -> bool:
    """هل بداية الفترة في الماضي؟ (اليوم نفسه: نقارن بالساعة الحالية)."""
    if not exam_date:
        return False
    td = today_str()
    if exam_date < td:
        return True
    if exam_date > td:
        return False
    ns = _normalize_time(start_time)
    if ns is None:
        return False
    return ns <= now_minutes()


def check_past_time(exam_date: str, start_time: str):
    """
    يمنع الحجز في وقت مضى. القاعدة: يُمنع فقط ما بدايته عدّت،
    أما ما تبقّى من اليوم فمسموح.
    يُعيد رسالة الخطأ أو None.
    """
    if not exam_date:
        return None
    td = today_str()
    if exam_date < td:
        return "لا يمكن الحجز في تاريخ مضى"
    if exam_date == td:
        ns = _normalize_time(start_time)
        if ns is not None and ns <= now_minutes():
            cur = _min_to_hhmm(now_minutes())
            return f"هذا الوقت مضى — الساعة الآن {cur}. اختر وقتاً لاحقاً"
    return None


def auto_complete_past_exams() -> int:
    """
    يحوّل كل اختبار مجدول انتهى وقته فعلاً إلى حالة 'منتهي'.
    يُستدعى عند بدء التشغيل وعند تحديث صفحة الاستعلام.
    يُعيد عدد الصفوف التي تغيّرت.
    """
    try:
        conn = get_connection()
        rows = conn.execute("""
            SELECT id, exam_date, end_time FROM exams
            WHERE status='scheduled'
        """).fetchall()
        td, nm = today_str(), now_minutes()
        done = []
        for r in rows:
            d = r["exam_date"]
            if d < td:
                done.append(r["id"])
            elif d == td:
                ne = _normalize_time(r["end_time"])
                if ne is not None and ne <= nm:
                    done.append(r["id"])
        for eid in done:
            conn.execute("UPDATE exams SET status='completed' WHERE id=?", (eid,))
        conn.commit()
        conn.close()
        return len(done)
    except Exception:
        return 0


def doctor_conflict_details(doctor_name, exam_date, start_time, end_time,
                            exclude_exam_id=None):
    """تفاصيل اختبار الدكتور المتعارض — لعرضها في حوار التأكيد."""
    ns = _normalize_time(start_time); ne = _normalize_time(end_time)
    if ns is None or ne is None or not (doctor_name or "").strip():
        return None
    conn   = get_connection()
    excl   = "AND e.id != ?" if exclude_exam_id else ""
    params = [doctor_name.strip(), exam_date]
    if exclude_exam_id:
        params.append(exclude_exam_id)
    rows = conn.execute(f"""
        SELECT e.start_time, e.end_time, h.name AS hall_name,
               c.name AS course_name
        FROM exams e
        JOIN halls h   ON e.hall_id  = h.id
        JOIN courses c ON e.course_id = c.id
        WHERE e.doctor_name=? AND e.exam_date=?
          AND e.status!='cancelled' {excl}
    """, params).fetchall()
    conn.close()
    for r in rows:
        rs, rev = _normalize_time(r["start_time"]), _normalize_time(r["end_time"])
        if rs is None or rev is None:
            continue
        if ns < rev and ne > rs:
            return dict(r)
    return None


def _validate_slot(hall_id, exam_date, start_time, end_time,
                   doctor_name="", exclude_exam_id=None,
                   allow_doctor_conflict=False):
    """
    تحقق موحّد يُستخدم في الإضافة والتعديل معاً:
    صيغة الوقت، ترتيبه، الوقت الماضي، العطلة، تعارض القاعة، تعارض الدكتور.

    تعارض القاعة = منع قاطع (استحالة مادية).
    تعارض الدكتور = تحذير يحتاج تأكيد، لأنه قد يكون مقصوداً
    (دكتور يشرف على قاعتين، أو الاسم حساب إداري لا شخص حقيقي).

    يُعيد (start24, end24, None) عند النجاح،
    أو (None, None, dict) عند الرفض؛ الـ dict يحمل message و code.
    """
    ns = _normalize_time(start_time)
    ne = _normalize_time(end_time)
    if ns is None or ne is None:
        return None, None, {"message": "صيغة الوقت غير صحيحة", "code": "bad_time"}
    if ns >= ne:
        return None, None, {"message": "وقت البداية يجب أن يكون قبل وقت النهاية", "code": "bad_order"}

    start24, end24 = _min_to_hhmm(ns), _min_to_hhmm(ne)

    past_err = check_past_time(exam_date, start24)
    if past_err:
        return None, None, {"message": past_err, "code": "past"}

    is_h, hname = is_any_holiday(exam_date)
    if is_h:
        return None, None, {"message": f"لا يمكن الحجز: {hname}", "code": "holiday"}

    if check_conflict(hall_id, exam_date, start24, end24, exclude_exam_id):
        return None, None, {"message": "القاعة محجوزة في هذا الوقت — يوجد تعارض!", "code": "hall_conflict"}

    if not allow_doctor_conflict:
        busy_hall = check_doctor_conflict(doctor_name, exam_date, start24, end24,
                                          exclude_exam_id)
        if busy_hall:
            return None, None, {
                "message": (f"القاعة متاحة، لكن «{doctor_name}» مسجَّل على "
                            f"اختبار آخر في نفس الوقت بقاعة {busy_hall}."),
                "code": "doctor_conflict",
                "doctor": doctor_name,
                "other_hall": busy_hall,
            }
    return start24, end24, None


def add_exam(course_id, hall_id, exam_date, start_time, end_time,
             doctor_name="", notes="", created_by_user_id=None,
             allow_doctor_conflict=False) -> dict:
    """
    يضيف اختباراً جديداً بعد تحقق كامل.
    allow_doctor_conflict=True يتخطى تحذير ازدواج الدكتور بعد تأكيد المستخدم.
    """
    start24, end24, err = _validate_slot(
        hall_id, exam_date, start_time, end_time, doctor_name,
        allow_doctor_conflict=allow_doctor_conflict)
    if err:
        return {"success": False, "error": err["message"],
                "code": err.get("code"), "detail": err}

    conn   = get_connection()
    cursor = conn.execute("""
        INSERT INTO exams
            (course_id,hall_id,exam_date,start_time,end_time,
             doctor_name,notes,created_by_user_id)
        VALUES (?,?,?,?,?,?,?,?)
    """, (course_id, hall_id, exam_date, start24, end24,
          doctor_name, notes, created_by_user_id))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    log_action(created_by_user_id, "EXAM_ADD", f"exam_id={new_id}")
    return {"success": True, "exam_id": new_id}


def get_exams_full(date_from=None, date_to=None):
    conn          = get_connection()
    where_clauses = []
    params        = []
    if date_from:
        where_clauses.append("e.exam_date >= ?"); params.append(date_from)
    if date_to:
        where_clauses.append("e.exam_date <= ?"); params.append(date_to)
    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    exams = conn.execute(f"""
        SELECT e.id, e.exam_date, e.start_time, e.end_time,
               e.status, e.doctor_name, e.notes,
               e.created_by_user_id,
               c.code AS course_code, c.name AS course_name,
               c.department, c.student_count,
               h.name AS hall_name, h.capacity AS hall_capacity,
               h.building, h.floor
        FROM   exams   e
        JOIN   courses c ON e.course_id = c.id
        JOIN   halls   h ON e.hall_id   = h.id
        {where_sql}
        ORDER BY e.exam_date, e.start_time
    """, params).fetchall()
    conn.close()
    return [dict(e) for e in exams]


def can_modify_exam(exam_id: int, user_id: int, role: str) -> tuple:
    """
    يتحقق هل يملك المستخدم صلاحية تعديل أو حذف الحجز.
    Admin → دائماً نعم.
    Staff → فقط إذا كان هو صاحب الحجز.
    تُعيد (True, None) أو (False, رسالة_الرفض).
    """
    if role == "admin":
        return True, None

    conn = get_connection()
    row  = conn.execute(
        "SELECT created_by_user_id, doctor_name FROM exams WHERE id=?",
        (exam_id,)
    ).fetchone()
    conn.close()

    if not row:
        return False, "الحجز غير موجود"

    owner_id = row["created_by_user_id"]
    if owner_id is None:
        # حجوزات قديمة بدون مالك — Admin فقط يعدّلها
        return False, "هذا الحجز لا يمكن تعديله — يرجى التواصل مع المدير"

    if owner_id != user_id:
        doc = row["doctor_name"] or "دكتور آخر"
        return False, f"هذا الحجز خاص بـ {doc} — لا تملك صلاحية تعديله"

    return True, None


def update_exam(exam_id, exam_date, start_time, end_time,
                status, doctor_name="", notes="",
                requesting_user_id=None, requesting_role="staff",
                allow_doctor_conflict=False):
    """
    يعدّل الحجز بعد التحقق من الصلاحية *ومن التعارض*.
    (الإصدار السابق كان يحفظ التعديل مباشرة بلا أي فحص تعارض،
     فكان بإمكان دكتور أن ينقل حجزه فوق حجز دكتور آخر.)
    """
    if requesting_user_id is not None:
        ok, msg = can_modify_exam(exam_id, requesting_user_id, requesting_role)
        if not ok:
            return {"success": False, "error": msg}

    conn = get_connection()
    row  = conn.execute("SELECT hall_id FROM exams WHERE id=?", (exam_id,)).fetchone()
    conn.close()
    if not row:
        return {"success": False, "error": "الحجز غير موجود"}
    hall_id = row["hall_id"]

    if status == "cancelled":
        # الحجز الملغي لا يحجز وقتاً — نتخطى فحص التعارض ونكتفي بفحص الصيغة
        ns, ne = _normalize_time(start_time), _normalize_time(end_time)
        if ns is None or ne is None or ns >= ne:
            return {"success": False, "error": "صيغة الوقت غير صحيحة"}
        start24, end24 = _min_to_hhmm(ns), _min_to_hhmm(ne)
    else:
        start24, end24, err = _validate_slot(
            hall_id, exam_date, start_time, end_time,
            doctor_name, exclude_exam_id=exam_id,
            allow_doctor_conflict=allow_doctor_conflict)
        if err:
            return {"success": False, "error": err["message"],
                    "code": err.get("code"), "detail": err}

    conn = get_connection()
    conn.execute("""
        UPDATE exams
        SET exam_date=?, start_time=?, end_time=?, status=?, doctor_name=?, notes=?
        WHERE id=?
    """, (exam_date, start24, end24, status, doctor_name, notes, exam_id))
    conn.commit()
    conn.close()
    log_action(requesting_user_id, "EXAM_UPDATE", f"exam_id={exam_id}")
    return {"success": True}


def delete_exam(exam_id: int,
                requesting_user_id=None, requesting_role="staff"):
    """
    يحذف الحجز بعد التحقق من الصلاحية.
    تُعيد {"success": True} أو {"success": False, "error": "..."}
    """
    if requesting_user_id is not None:
        ok, msg = can_modify_exam(exam_id, requesting_user_id, requesting_role)
        if not ok:
            return {"success": False, "error": msg}

    conn = get_connection()
    conn.execute("DELETE FROM exams WHERE id=?", (exam_id,))
    conn.commit()
    conn.close()
    log_action(requesting_user_id, "EXAM_DELETE", f"exam_id={exam_id}")
    return {"success": True}


def get_my_exams(user_id: int, date_from=None, date_to=None) -> list:
    """
    يُعيد حجوزات مستخدم معين فقط — لصفحة "حجوزاتي".
    """
    conn          = get_connection()
    where_clauses = ["e.created_by_user_id = ?"]
    params        = [user_id]
    if date_from:
        where_clauses.append("e.exam_date >= ?"); params.append(date_from)
    if date_to:
        where_clauses.append("e.exam_date <= ?"); params.append(date_to)

    where_sql = "WHERE " + " AND ".join(where_clauses)

    exams = conn.execute(f"""
        SELECT e.id, e.exam_date, e.start_time, e.end_time,
               e.status, e.doctor_name, e.notes,
               e.created_by_user_id, e.created_at,
               c.name AS course_name, c.department,
               h.name AS hall_name
        FROM   exams   e
        JOIN   courses c ON e.course_id = c.id
        JOIN   halls   h ON e.hall_id   = h.id
        {where_sql}
        ORDER BY e.exam_date, e.start_time
    """, params).fetchall()
    conn.close()
    return [dict(e) for e in exams]


# ====================================================
#  إحصائيات
# ====================================================

def get_dashboard_stats() -> dict:
    conn  = get_connection()
    today = datetime.now().strftime("%Y-%m-%d")

    busiest = conn.execute("""
        SELECT h.name, COUNT(*) cnt FROM exams e
        JOIN halls h ON e.hall_id=h.id
        WHERE e.status != 'cancelled'
        GROUP BY e.hall_id ORDER BY cnt DESC LIMIT 1
    """).fetchone()

    stats = {
        "total_halls":     conn.execute("SELECT COUNT(*) FROM halls    WHERE is_active=1").fetchone()[0],
        "total_courses":   conn.execute("SELECT COUNT(*) FROM courses  WHERE is_active=1").fetchone()[0],
        "upcoming_exams":  conn.execute("SELECT COUNT(*) FROM exams WHERE status='scheduled' AND exam_date>=?", (today,)).fetchone()[0],
        "completed_exams": conn.execute("SELECT COUNT(*) FROM exams WHERE status='completed'").fetchone()[0],
        "today_exams":     conn.execute("SELECT COUNT(*) FROM exams WHERE exam_date=? AND status='scheduled'", (today,)).fetchone()[0],
        "total_exams":     conn.execute("SELECT COUNT(*) FROM exams WHERE status!='cancelled'").fetchone()[0],
        "busiest_hall":    dict(busiest) if busiest else None,
    }
    conn.close()
    return stats


# ====================================================
#  النسخ الاحتياطي
# ====================================================

def create_backup() -> str:
    """تنشئ نسخة احتياطية وتحتفظ بآخر 10 نسخ. تُعيد المسار أو None."""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(BACKUP_DIR, f"backup_{ts}.db")
        shutil.copy2(DB_PATH, dest)

        # حذف النسخ القديمة (أبقِ آخر 10)
        files = sorted(
            f for f in os.listdir(BACKUP_DIR) if f.endswith(".db")
        )
        while len(files) > 10:
            os.remove(os.path.join(BACKUP_DIR, files.pop(0)))

        return dest
    except Exception as e:
        print(f"خطأ في النسخ الاحتياطي: {e}")
        return None


def auto_backup_if_needed():
    """نسخ احتياطي تلقائي إذا مر أكثر من يوم على آخر نسخة."""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        files = sorted(f for f in os.listdir(BACKUP_DIR) if f.endswith(".db"))
        if files:
            ts_str  = files[-1].replace("backup_", "").replace(".db", "")
            last_dt = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
            if (datetime.now() - last_dt).total_seconds() < 86400:
                return
        create_backup()
    except Exception:
        pass


# ====================================================
#  تنبيهات الاختبارات القادمة
# ====================================================

def get_upcoming_alerts(hours_ahead: int = 24) -> list:
    """
    تُعيد الاختبارات المجدولة خلال الـ N ساعة القادمة.
    تُستخدم لإظهار تنبيه عند فتح البرنامج.
    """
    conn  = get_connection()
    now   = datetime.now()
    limit = now + timedelta(hours=hours_ahead)

    # نجيب كل الاختبارات المجدولة ونفلترها بالوقت الكامل
    rows = conn.execute("""
        SELECT e.id, e.exam_date, e.start_time, e.end_time,
               e.doctor_name, c.name AS course_name,
               c.department, h.name AS hall_name
        FROM   exams   e
        JOIN   courses c ON e.course_id = c.id
        JOIN   halls   h ON e.hall_id   = h.id
        WHERE  e.status = 'scheduled'
          AND  e.exam_date >= ?
        ORDER BY e.exam_date, e.start_time
    """, (now.strftime("%Y-%m-%d"),)).fetchall()
    conn.close()

    alerts = []
    for r in rows:
        try:
            exam_dt = datetime.strptime(
                f"{r['exam_date']} {r['start_time']}", "%Y-%m-%d %H:%M"
            )
            if now <= exam_dt <= limit:
                diff_h = int((exam_dt - now).total_seconds() // 3600)
                diff_m = int(((exam_dt - now).total_seconds() % 3600) // 60)
                alerts.append({
                    **dict(r),
                    "diff_h": diff_h,
                    "diff_m": diff_m,
                })
        except Exception:
            pass
    return alerts


# ====================================================
#  اقتراح وقت بديل عند التعارض
# ====================================================

def suggest_free_slots(hall_id: int, exam_date: str,
                       duration_minutes: int = 120) -> list:
    """
    تقترح أوقاتاً متاحة في القاعة المحددة خلال نفس اليوم.
    تُعيد قائمة من أزواج (start, end) كـ strings HH:MM.
    """
    conn = get_connection()
    booked = conn.execute("""
        SELECT start_time, end_time FROM exams
        WHERE  hall_id=? AND exam_date=? AND status!='cancelled'
        ORDER BY start_time
    """, (hall_id, exam_date)).fetchall()
    conn.close()

    # نحول الحجوزات لفترات بالدقائق
    blocked = []
    for b in booked:
        bs = _normalize_time(b["start_time"])
        be = _normalize_time(b["end_time"])
        if bs is None or be is None or bs >= be:
            continue
        blocked.append((bs, be))

    # ساعات العمل 8:00 → 20:00
    work_start = 8 * 60
    work_end   = 20 * 60
    step       = 30   # نبحث كل 30 دقيقة

    slots = []
    t = work_start
    while t + duration_minutes <= work_end:
        end_t = t + duration_minutes
        # هل هذه الفترة خالية؟
        conflict = any(t < b_end and end_t > b_start for b_start, b_end in blocked)
        if not conflict:
            slots.append((
                f"{t//60:02d}:{t%60:02d}",
                f"{end_t//60:02d}:{end_t%60:02d}"
            ))
        t += step

    return slots[:6]   # أعد أفضل 6 فترات


# ====================================================
#  العطل الرسمية
# ====================================================

OFFICIAL_HOLIDAYS = {
    # عطل ثابتة (شهر-يوم)
    "fixed": [
        (9, 23),   # اليوم الوطني
        (2, 22),   # يوم التأسيس
    ],
    # أيام الإجازة الأسبوعية
    "weekend_days": [4, 5],  # الجمعة=4، السبت=5 (weekday Python: Mon=0)
}

HOLIDAY_NAMES = {
    (9, 23): "اليوم الوطني السعودي",
    (2, 22): "يوم التأسيس",
}

def is_holiday(date_str: str) -> tuple:
    """
    تتحقق إذا كان التاريخ عطلة.
    تُعيد (True, اسم_العطلة) أو (False, None).
    """
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except Exception:
        return False, None

    # عطلة نهاية الأسبوع
    if dt.weekday() in OFFICIAL_HOLIDAYS["weekend_days"]:
        day_names = {4: "الجمعة", 5: "السبت"}
        return True, f"إجازة {day_names.get(dt.weekday(), 'نهاية الأسبوع')}"

    # عطل رسمية ثابتة
    key = (dt.month, dt.day)
    if key in OFFICIAL_HOLIDAYS["fixed"]:
        return True, HOLIDAY_NAMES.get(key, "عطلة رسمية")

    return False, None


def get_custom_holidays() -> list:
    """تُعيد العطل المخصصة المخزنة في قاعدة البيانات."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT date, name FROM custom_holidays ORDER BY date"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_custom_holiday(date_str: str, name: str) -> bool:
    """تُضيف عطلة مخصصة (عطل جامعية، إجازات طارئة...)."""
    conn = None
    try:
        conn = get_connection()
        conn.execute(
            "INSERT OR IGNORE INTO custom_holidays (date, name) VALUES (?,?)",
            (date_str, name)
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.close()


def remove_custom_holiday(date_str: str):
    conn = get_connection()
    conn.execute("DELETE FROM custom_holidays WHERE date=?", (date_str,))
    conn.commit()
    conn.close()


def is_any_holiday(date_str: str) -> tuple:
    """يجمع العطل الرسمية والمخصصة معاً."""
    is_h, name = is_holiday(date_str)
    if is_h:
        return True, name
    # العطل المخصصة
    for h in get_custom_holidays():
        if h["date"] == date_str:
            return True, h["name"]
    return False, None


# ====================================================
#  استيراد من Excel
# ====================================================

def import_from_excel(filepath: str, created_by_user_id=None) -> dict:
    """
    يستورد قائمة اختبارات من ملف Excel.

    الأعمدة المطلوبة (بأي ترتيب):
      القسم | المادة | الدكتور | القاعة | التاريخ | من | إلى

    تُعيد:
      {
        "imported": N,     # عدد الاختبارات المضافة بنجاح
        "skipped":  N,     # تجاوزات (تعارض أو عطلة)
        "errors":   [...], # رسائل الأخطاء
      }
    """
    try:
        import openpyxl
    except ImportError:
        return {"imported": 0, "skipped": 0,
                "errors": ["مكتبة openpyxl غير مثبتة. شغّل: pip install openpyxl"]}

    result = {"imported": 0, "skipped": 0, "errors": []}

    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
        ws = wb.active
    except Exception as e:
        return {"imported": 0, "skipped": 0, "errors": [f"تعذّر فتح الملف: {e}"]}

    # استخرج رؤوس الأعمدة من الصف الأول
    header_row = [str(ws.cell(1, c).value or "").strip() for c in range(1, ws.max_column + 1)]

    COL_MAP = {
        "القسم":    ["القسم", "department", "dept"],
        "المادة":   ["المادة", "course", "المقرر"],
        "الدكتور":  ["الدكتور", "doctor", "المحاضر", "الأستاذ"],
        "القاعة":   ["القاعة", "hall", "room"],
        "التاريخ":  ["التاريخ", "date", "exam_date"],
        "من":       ["من", "start", "start_time", "البداية"],
        "إلى":      ["إلى", "end", "end_time", "النهاية"],
    }

    def find_col(key):
        aliases = COL_MAP[key]
        for i, h in enumerate(header_row):
            if h in aliases:
                return i  # 0-based
        return None

    cols = {k: find_col(k) for k in COL_MAP}
    missing = [k for k, v in cols.items() if v is None]
    if missing:
        return {"imported": 0, "skipped": 0,
                "errors": [f"أعمدة مفقودة في الملف: {', '.join(missing)}"]}

    # نقرأ القاعات والمواد مرة واحدة بدل استعلامين لكل صف
    _halls_cache   = get_all_halls()
    _courses_cache = get_all_courses()

    for row_idx in range(2, ws.max_row + 1):
        def cell(key):
            c = cols[key]
            v = ws.cell(row_idx, c + 1).value
            return str(v).strip() if v is not None else ""

        dept       = cell("القسم")
        course_n   = cell("المادة")
        doctor     = cell("الدكتور")
        hall_n     = cell("القاعة")
        date_raw   = cell("التاريخ")
        start_raw  = cell("من")
        end_raw    = cell("إلى")

        if not any([dept, course_n, hall_n, date_raw]):
            continue   # صف فارغ

        # تحويل التاريخ
        exam_date = None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                exam_date = datetime.strptime(date_raw, fmt).strftime("%Y-%m-%d")
                break
            except Exception:
                pass
        if not exam_date:
            result["errors"].append(f"صف {row_idx}: تاريخ غير صالح '{date_raw}'")
            result["skipped"] += 1
            continue

        # تحقق من العطلة
        is_h, hname = is_any_holiday(exam_date)
        if is_h:
            result["errors"].append(f"صف {row_idx}: {exam_date} — {hname}")
            result["skipped"] += 1
            continue

        # تحويل الوقت
        def parse_time(raw):
            raw = str(raw).strip().replace("،", ":").replace("٫", ":")
            for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
                try:
                    return datetime.strptime(raw, fmt).strftime("%H:%M")
                except Exception:
                    pass
            # لو كان رقماً مثل 9 أو 10.5
            try:
                h = float(raw)
                return f"{int(h):02d}:{int((h % 1)*60):02d}"
            except Exception:
                pass
            return None

        start_time = parse_time(start_raw)
        end_time   = parse_time(end_raw)
        if not start_time or not end_time:
            result["errors"].append(f"صف {row_idx}: وقت غير صالح '{start_raw}' / '{end_raw}'")
            result["skipped"] += 1
            continue

        # القاعة
        hall_obj = next((h for h in _halls_cache if h["name"] == hall_n), None)
        if hall_obj:
            hall_id = hall_obj["id"]
        else:
            hall_id = get_or_create_hall(hall_n, "من 50 إلى 100 طالب")
            _halls_cache[:] = get_all_halls()

        if not hall_id:
            result["errors"].append(f"صف {row_idx}: تعذّر إضافة القاعة '{hall_n}'")
            result["skipped"] += 1
            continue

        # المادة
        course_obj = next((c for c in _courses_cache if c["name"] == course_n), None)
        if course_obj:
            course_id = course_obj["id"]
        else:
            course_id = get_or_create_course(course_n, dept)
            _courses_cache[:] = get_all_courses()

        if not course_id:
            result["errors"].append(f"صف {row_idx}: تعذّر إضافة المادة '{course_n}'")
            result["skipped"] += 1
            continue

        doctor_full = f"د. {doctor}" if doctor and not doctor.startswith("د.") else doctor

        res = add_exam(
            course_id=course_id, hall_id=hall_id,
            exam_date=exam_date,
            start_time=start_time, end_time=end_time,
            doctor_name=doctor_full, notes="",
            created_by_user_id=created_by_user_id
        )
        if res["success"]:
            result["imported"] += 1
        else:
            result["errors"].append(f"صف {row_idx}: {res['error']} ({course_n})")
            result["skipped"] += 1

    return result


def unlock_user(user_id: int):
    """يفك قفل حساب مستخدم يدوياً."""
    conn = get_connection()
    conn.execute(
        "UPDATE users SET failed_attempts=0, locked_until=NULL WHERE id=?",
        (user_id,)
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    initialize_database()
    stats = get_dashboard_stats()
    for k, v in stats.items():
        print(f"   {k}: {v}")