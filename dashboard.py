"""
====================================================
  ملف الداشبورد الرئيسي - dashboard.py
====================================================
"""
import tkinter as tk
from tkinter import ttk, messagebox
import database
import export
from halls_inquiry_page import HallsInquiryPage
from settings_page import SettingsPage
import calendar
try:
    import logo_utils
except ImportError:
    logo_utils = None
import os
from datetime import datetime, timedelta
from tkinter import filedialog


# ── استيراد الثيم الموحد (بدلاً من التعريف المكرر) ──────────
from theme import (
    COLORS, FONTS, DEPARTMENTS, HALL_CATEGORIES,
    MONTHS, MONTHS_REV, ARABIC_DAYS, TIMES, TIMES_24, YEARS, fmt_time,
    to12, to24, clean_to24
)


# نهاية دوام الجامعة بالدقائق — يعتمدها الحجز واستعلام القاعات معاً
WORK_END = 20 * 60


class Toast:
    """إشعار يطفو أسفل النافذة ويختفي تلقائياً بعد 3 ثوانٍ."""
    def __init__(self, root, message: str, kind: str = "success"):
        bg_map   = {"success": "#38A169", "error": "#E53E3E", "info": "#2D6BE4", "warning": "#D69E2E"}
        bg_color = bg_map.get(kind, "#2D6BE4")

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=bg_color)

        icon_map = {"success": "✔", "error": "✖", "info": "ℹ", "warning": "⚠"}
        icon = icon_map.get(kind, "ℹ")

        tk.Label(self.win, text=f"  {icon}  {message}  ",
                 font=("Segoe UI", 10, "bold"), bg=bg_color, fg="white",
                 padx=8, pady=10).pack()

        # موضع: أسفل يمين النافذة الرئيسية
        self.win.update_idletasks()
        rw = root.winfo_x() + root.winfo_width()
        rh = root.winfo_y() + root.winfo_height()
        tw = self.win.winfo_width()
        th = self.win.winfo_height()
        self.win.geometry(f"+{rw - tw - 20}+{rh - th - 40}")

        self._fade_out(root, 3000)

    def _fade_out(self, root, delay_ms):
        root.after(delay_ms, self._destroy)

    def _destroy(self):
        try:
            self.win.destroy()
        except Exception:
            pass


# ─────────────────────────────────────────
#  DashboardWindow
# ─────────────────────────────────────────

def make_page_header(parent, title: str, buttons=None) -> tk.Frame:
    """
    ينشئ هيدر موحد لكل صفحة:
    - يسار: أزرار الإجراءات (اختياري)
    - وسط: عنوان الصفحة
    - يمين: شعار الجامعة + اسمها
    يُعيد الـ Frame عشان تقدر تضيف عليه أزرار إضافية.
    """
    hdr = tk.Frame(parent, bg=COLORS["card"],
                   highlightthickness=1,
                   highlightbackground=COLORS["border"])
    hdr.pack(fill="x", padx=20, pady=(20, 0))

    # ── يمين: شعار + اسم الجامعة ──────────────────────
    logo_frame = tk.Frame(hdr, bg=COLORS["card"])
    logo_frame.pack(side="right", padx=(10, 16), pady=8)

    _has_logo = False
    if logo_utils:
        try:
            if not hasattr(hdr, "_logo_ref"):
                hdr._logo_ref = logo_utils.get_logo_header()
            if hdr._logo_ref:
                tk.Label(logo_frame, image=hdr._logo_ref,
                         bg=COLORS["card"]).pack(side="right", padx=(6, 0))
                _has_logo = True
        except Exception:
            pass

    if not _has_logo:
        # fallback: نص فقط لما الشعار مو موجود
        uni_f = tk.Frame(logo_frame, bg=COLORS["card"])
        uni_f.pack(side="right")
        tk.Label(uni_f, text="جامعة الأمير سطام بن عبدالعزيز",
                 font=("Segoe UI", 8, "bold"),
                 bg=COLORS["card"], fg=COLORS["primary"],
                 anchor="e").pack(fill="x")
        tk.Label(uni_f, text="نظام جدولة الاختبارات",
                 font=("Segoe UI", 7),
                 bg=COLORS["card"], fg=COLORS["text_gray"],
                 anchor="e").pack(fill="x")

    # ── وسط: عنوان الصفحة ─────────────────────────────
    tk.Label(hdr, text=title,
             font=FONTS["title"], bg=COLORS["card"],
             fg=COLORS["text_dark"]).pack(side="right", padx=(0, 20), pady=14)

    return hdr


class DashboardWindow:
    def __init__(self, user_data):
        self.user_data    = user_data
        self.current_page = None
        self.root = tk.Tk()
        self.root.title("نظام جدولة اختبارات القاعات")
        self.root.configure(bg=COLORS["bg"])
        self.root.state("zoomed")
        self.root.minsize(900, 600)

        main = tk.Frame(self.root, bg=COLORS["bg"])
        main.pack(fill="both", expand=True)
        self._build_sidebar(main)
        self.content = tk.Frame(main, bg=COLORS["bg"])
        self.content.pack(fill="both", expand=True, side="right")

        self._show("stats")
        # اختصارات لوحة المفاتيح
        self.root.bind("<Control-n>", lambda e: self._show("booking"))
        self.root.bind("<Control-N>", lambda e: self._show("booking"))
        self.root.bind("<Control-e>", lambda e: self._show("view"))
        self.root.bind("<Control-E>", lambda e: self._show("view"))
        self.root.bind("<Control-s>", lambda e: self._show("stats"))
        self.root.bind("<Control-S>", lambda e: self._show("stats"))
        self.root.bind("<F5>",        lambda e: self._refresh_current())
        self.root.bind("<Control-k>", lambda e: self._open_global_search())
        self.root.bind("<Control-h>", lambda e: self._show("halls_inquiry"))
        self.root.bind("<Control-H>", lambda e: self._show("halls_inquiry"))
        self.root.bind("<Control-K>", lambda e: self._open_global_search())
        # تحقق من التنبيهات بعد 800ms (بعد ما تتحمل الواجهة)
        self.root.after(800, self._check_alerts)

    def toast(self, message: str, kind: str = "success"):
        Toast(self.root, message, kind)

    def _build_sidebar(self, parent):
        sb = tk.Frame(parent, bg=COLORS["sidebar"], width=220)
        sb.pack(fill="y", side="right")
        sb.pack_propagate(False)

        # شعار الجامعة في الـ sidebar
        self._sb_logo = None
        if logo_utils:
            try:
                self._sb_logo = logo_utils.get_logo_sidebar()
            except Exception:
                pass
        if self._sb_logo:
            tk.Label(sb, image=self._sb_logo,
                     bg=COLORS["sidebar"]).pack(pady=(16, 8))
        else:
            tk.Label(sb, text="🎓", font=("Segoe UI Emoji", 24),
                     bg=COLORS["sidebar"], fg="white").pack(pady=(16, 4))
            tk.Label(sb, text="جامعة الأمير سطام",
                     font=("Segoe UI", 9, "bold"),
                     bg=COLORS["sidebar"], fg="white").pack()
            tk.Label(sb, text="نظام جدولة الاختبارات",
                     font=("Segoe UI", 8),
                     bg=COLORS["sidebar"], fg="#94A3B8").pack(pady=(1, 0))

        tk.Frame(sb, bg="#2D3F55", height=1).pack(fill="x", padx=20, pady=12)

        # بيانات المستخدم
        uf = tk.Frame(sb, bg=COLORS["sidebar"])
        uf.pack(fill="x", padx=15, pady=(0, 15))
        initials = self.user_data.get("full_name", "م")[:1]
        tk.Label(uf, text=initials, font=("Segoe UI", 14, "bold"),
                 bg=COLORS["primary"], fg="white", width=3, height=1).pack(side="right", padx=(0, 8))
        inf = tk.Frame(uf, bg=COLORS["sidebar"])
        inf.pack(side="right", fill="x", expand=True)
        tk.Label(inf, text=self.user_data.get("full_name", ""),
                 font=("Segoe UI", 10, "bold"),
                 bg=COLORS["sidebar"], fg="white", anchor="e").pack(fill="x")
        role_text = "مدير النظام" if self.user_data.get("role") == "admin" else "موظف"
        tk.Label(inf, text=role_text, font=FONTS["small"],
                 bg=COLORS["sidebar"], fg="#94A3B8", anchor="e").pack(fill="x")

        tk.Frame(sb, bg="#2D3F55", height=1).pack(fill="x", padx=20, pady=(0, 10))

        # قائمة التنقل
        self.nav_btns = {}
        nav_items = [
            ("stats",         "📊", "الإحصائيات"),
            ("halls_inquiry", "🏛", "استعلام القاعات"),
            ("booking",       "➕", "حجز قاعة"),
            ("my_exams",      "⭐", "حجوزاتي"),
            ("view",          "📋", "جميع الحجوزات"),
            ("calendar",      "📅", "التقويم"),
        ]
        if self.user_data.get("role") == "admin":
            pass  # انتقلت لصفحة الإعدادات
        nav_items.append(("import_xl","📥", "استيراد Excel"))
        nav_items.append(("settings", "⚙️",  "الإعدادات"))

        for pid, icon, lbl in nav_items:
            btn = tk.Button(sb, text=f"  {icon}  {lbl}",
                            font=FONTS["sidebar"], bg=COLORS["sidebar"],
                            fg="#CBD5E1", relief="flat", bd=0,
                            cursor="hand2", anchor="e", padx=20, pady=10,
                            command=lambda p=pid: self._show(p))
            btn.pack(fill="x")
            btn.bind("<Enter>", lambda e, b=btn, p=pid: b.config(
                bg=COLORS["sidebar_active"] if p == self.current_page else COLORS["sidebar_hover"]))
            btn.bind("<Leave>", lambda e, b=btn, p=pid: b.config(
                bg=COLORS["sidebar_active"] if p == self.current_page else COLORS["sidebar"]))
            self.nav_btns[pid] = btn

        tk.Frame(sb, bg=COLORS["sidebar"]).pack(fill="both", expand=True)
        tk.Frame(sb, bg="#2D3F55", height=1).pack(fill="x", padx=20, pady=10)

        # زر النسخ الاحتياطي
        bk = tk.Button(sb, text="  💾  نسخ احتياطي",
                       font=FONTS["sidebar"], bg=COLORS["sidebar"],
                       fg="#94A3B8", relief="flat", bd=0,
                       cursor="hand2", anchor="e", padx=20,
                       command=self._backup)
        bk.pack(fill="x")
        bk.bind("<Enter>", lambda e: bk.config(fg="white", bg=COLORS["sidebar_hover"]))
        bk.bind("<Leave>", lambda e: bk.config(fg="#94A3B8", bg=COLORS["sidebar"]))

        lo = tk.Button(sb, text="  🚪  تسجيل الخروج",
                       font=FONTS["sidebar"], bg=COLORS["sidebar"],
                       fg="#94A3B8", relief="flat", bd=0,
                       cursor="hand2", anchor="e", padx=20,
                       command=self._logout)
        lo.pack(fill="x", pady=(0, 20))
        lo.bind("<Enter>", lambda e: lo.config(fg=COLORS["error"], bg="#2D3F55"))
        lo.bind("<Leave>", lambda e: lo.config(fg="#94A3B8", bg=COLORS["sidebar"]))

    def _backup(self):
        path = database.create_backup()
        if path:
            self.toast(f"تم حفظ النسخة الاحتياطية", "success")
        else:
            self.toast("فشل النسخ الاحتياطي", "error")

    def _show(self, pid, preset=None):
        self.current_page = pid
        for p, b in self.nav_btns.items():
            b.config(bg=COLORS["sidebar_active"] if p == pid else COLORS["sidebar"],
                     fg="white" if p == pid else "#CBD5E1")
        for w in self.content.winfo_children():
            w.destroy()

        pages = {
            "stats":     lambda: StatsPage(self.content, self.user_data, self),
            "booking":   lambda: BookingPage(self.content, self.user_data, self,
                                             preset=preset),
            "my_exams":  lambda: MyExamsPage(self.content, self.user_data, self),
            "view":      lambda: ViewPage(self.content, self.user_data, self),
            "calendar":  lambda: CalendarPage(self.content, self.user_data),
            "users":     lambda: UsersPage(self.content, self.user_data, self),
            "holidays":  lambda: HolidaysPage(self.content, self.user_data, self),
            "import_xl": lambda: ImportExcelPage(self.content, self.user_data, self),
            "halls_inquiry": lambda: HallsInquiryPage(self.content, self.user_data, self),
            "settings":      lambda: SettingsPage(self.content, self.user_data, self),
        }
        if pid in pages:
            self._cur_page = pages[pid]()

    def notify_new_booking(self):
        """يُستدعى بعد كل حجز ناجح — يحدّث صفحة الاستعلام لو كانت مفتوحة."""
        try:
            if (self.current_page == "halls_inquiry"
                    and hasattr(self, '_cur_page')
                    and self._cur_page is not None
                    and hasattr(self._cur_page, '_full_refresh')):
                self._cur_page._full_refresh()
        except Exception:
            pass

    def _logout(self):
        if messagebox.askyesno("تسجيل الخروج", "هل تريد تسجيل الخروج؟"):
            self.root.destroy()
            from login import LoginWindow
            LoginWindow().run()

    def _check_alerts(self):
        """يفحص الاختبارات القادمة خلال 24 ساعة ويعرض تنبيهاً."""
        try:
            alerts = database.get_upcoming_alerts(hours_ahead=24)
            if not alerts:
                return
            lines = []
            for a in alerts[:5]:
                h, m = a["diff_h"], a["diff_m"]
                when = f"بعد {h} ساعة و{m} دقيقة" if h > 0 else f"بعد {m} دقيقة"
                lines.append(f"• {a['course_name']}  |  {a['hall_name']}  ({when})")
            if len(alerts) > 5:
                lines.append(f"... و{len(alerts)-5} اختبارات أخرى")
            AlertsWindow(self.root, alerts)
        except Exception as ex:
            print(f"خطأ في التنبيهات: {ex}")

    def _refresh_current(self):
        """F5 — يعيد تحميل الصفحة الحالية."""
        if self.current_page:
            self._show(self.current_page)

    def _open_global_search(self):
        """Ctrl+K — يفتح نافذة البحث العالمي."""
        GlobalSearchWindow(self.root)

    def run(self):
        self.root.mainloop()


# ─────────────────────────────────────────
#  صفحة الإحصائيات
# ─────────────────────────────────────────

# ─────────────────────────────────────────
#  دوال مساعدة لصفحة الإحصائيات
# ─────────────────────────────────────────

def _make_dark_panel(parent, padx=0, pady=0, expand=False, fill="both"):
    """بانل بتصميم dark."""
    f = tk.Frame(parent, bg=COLORS["dk_panel"],
                 highlightthickness=1, highlightbackground=COLORS["dk_border"],
                 bd=0)
    f.pack(fill=fill, expand=expand, padx=padx, pady=pady)
    return f


def _dark_label(parent, text, size=10, bold=False, color=None, anchor="e", pady=0):
    color = color or COLORS["dk_text"]
    weight = "bold" if bold else "normal"
    tk.Label(parent, text=text, font=("Segoe UI", size, weight),
             bg=COLORS["dk_panel"], fg=color,
             anchor=anchor).pack(fill="x", pady=pady)


class StatsPage:
    """لوحة إحصائيات احترافية — خلفية بيضاء متناسقة مع البرنامج."""

    def __init__(self, parent, user_data, dashboard):
        self.parent    = parent
        self.user_data = user_data
        self.dashboard = dashboard
        self._bar_refs = []   # نحتفظ بمراجع الأشرطة لتحديثها
        self._build()

    # ─────────────────────────────────────────
    def _build(self):
        hdr = make_page_header(self.parent, "📊  لوحة الإحصائيات")
        tk.Button(hdr, text="🔄  تحديث", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white", relief="flat",
                  cursor="hand2", padx=12, pady=6,
                  command=self._refresh).pack(side="left", padx=20, pady=15)

        # Scrollable body
        outer = tk.Frame(self.parent, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True)

        cv  = tk.Canvas(outer, bg=COLORS["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)

        self.body = tk.Frame(cv, bg=COLORS["bg"])
        wid = cv.create_window((0, 0), window=self.body, anchor="nw")

        def _cfg(e):
            cv.configure(scrollregion=cv.bbox("all"))
            cv.itemconfig(wid, width=cv.winfo_width())
        self.body.bind("<Configure>", _cfg)
        cv.bind("<Configure>", lambda e: cv.itemconfig(wid, width=e.width))

        def _scroll(e):
            cv.yview_scroll(int(-1*(e.delta/120)), "units")
        cv.bind_all("<MouseWheel>", _scroll)

        self._load()

    # ─────────────────────────────────────────
    def _refresh(self):
        self._bar_refs = []
        for w in self.body.winfo_children():
            w.destroy()
        self._load()

    # ─────────────────────────────────────────
    def _card(self, parent, side="right", expand=True, padx=(0,0), pady=(0,8),
              fill="both", width=None):
        """بانل أبيض موحد."""
        kw = dict(bg=COLORS["card"],
                  highlightthickness=1,
                  highlightbackground=COLORS["border"])
        if width:
            kw["width"] = width
        f = tk.Frame(parent, **kw)
        pk = dict(fill=fill, expand=expand, padx=padx, pady=pady)
        if side:
            pk["side"] = side
        if width:
            pk["expand"] = False
        f.pack(**pk)
        if width:
            f.pack_propagate(False)
        return f

    def _card_hdr(self, panel, title, badge=None):
        h = tk.Frame(panel, bg=COLORS["card"])
        h.pack(fill="x", padx=12, pady=(10, 8))
        tk.Label(h, text=title,
                 font=("Segoe UI", 10, "bold"),
                 bg=COLORS["card"], fg=COLORS["text_dark"],
                 anchor="e").pack(side="right")
        if badge:
            tk.Label(h, text=badge,
                     font=("Segoe UI", 8),
                     bg=COLORS["bg"], fg=COLORS["text_gray"],
                     padx=6, pady=2,
                     relief="flat").pack(side="left")

    # ─────────────────────────────────────────
    def _load(self):
        PAD = 16
        now       = datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        # جلب البيانات
        stats     = database.get_dashboard_stats()
        all_exams = database.get_exams_full(date_from=today_str)

        # اختبارات اليوم فقط
        today_exams = [
            e for e in all_exams
            if e["exam_date"] == today_str and e["status"] == "scheduled"
        ]

        # اختبارات الأسبوع القادم
        week_end  = (now + timedelta(days=7)).strftime("%Y-%m-%d")
        week_exams = [
            e for e in all_exams
            if e["status"] == "scheduled" and e["exam_date"] <= week_end
        ]

        # ─ ① التاريخ والوقت ─────────────────────
        self._build_datetime_bar(now, PAD)

        # ─ ② بانر تحذير ذكي ──────────────────────
        self._build_alert_banner(today_exams, now, PAD)

        # ─ ③ KPI Cards ────────────────────────────
        self._build_kpi_row(stats, today_exams, all_exams, week_exams, PAD)

        # ─ ④ جدول اليوم + القاعات ──────────────────
        self._build_middle_row(today_exams, all_exams, stats, now, PAD)

        # ─ ⑤ الرسم البياني + الأقسام + النشاط ─────
        self._build_bottom_row(all_exams, PAD)

        # padding سفلي
        tk.Frame(self.body, bg=COLORS["bg"], height=16).pack()

    # ─────────────────────────────────────────
    def _build_datetime_bar(self, now, pad):
        ar_days   = {"Monday":"الاثنين","Tuesday":"الثلاثاء","Wednesday":"الأربعاء",
                     "Thursday":"الخميس","Friday":"الجمعة","Saturday":"السبت","Sunday":"الأحد"}
        ar_months = {"January":"يناير","February":"فبراير","March":"مارس",
                     "April":"أبريل","May":"مايو","June":"يونيو","July":"يوليو",
                     "August":"أغسطس","September":"سبتمبر","October":"أكتوبر",
                     "November":"نوفمبر","December":"ديسمبر"}
        day_en   = now.strftime("%A")
        month_en = now.strftime("%B")
        date_str = f"{ar_days.get(day_en,day_en)}، {now.day} {ar_months.get(month_en,month_en)} {now.year}"

        bar = tk.Frame(self.body, bg=COLORS["bg"])
        bar.pack(fill="x", padx=pad, pady=(8, 4))
        tk.Label(bar, text=date_str,
                 font=("Segoe UI", 9), bg=COLORS["bg"],
                 fg=COLORS["text_gray"], anchor="e").pack(side="right")
        tk.Label(bar, text=f"⟳  آخر تحديث: {now.strftime('%H:%M')}",
                 font=("Segoe UI", 9), bg=COLORS["bg"],
                 fg=COLORS["text_gray"], anchor="w").pack(side="left")

    # ─────────────────────────────────────────
    def _get_now_mins(self, now):
        return now.hour * 60 + now.minute

    def _exam_mins(self, exam, key):
        try:
            h, m = exam[key].split(":")
            return int(h)*60 + int(m)
        except Exception:
            return 0

    def _is_running(self, exam, now):
        nm = self._get_now_mins(now)
        return (exam["exam_date"] == now.strftime("%Y-%m-%d")
                and self._exam_mins(exam,"start_time") <= nm < self._exam_mins(exam,"end_time"))

    # ─────────────────────────────────────────
    def _build_alert_banner(self, today_exams, now, pad):
        if not today_exams:
            return
        nm = self._get_now_mins(now)
        current = next((e for e in today_exams
                        if self._exam_mins(e,"start_time") <= nm
                           < self._exam_mins(e,"end_time")), None)
        nxt = next((e for e in sorted(today_exams, key=lambda x: x["start_time"])
                    if self._exam_mins(e,"start_time") > nm), None)

        msg = None
        is_warn = False
        if current and nxt:
            gap = self._exam_mins(nxt,"start_time") - self._exam_mins(current,"end_time")
            if gap < 15:
                msg = (f"⚠  تحذير: «{current['course_name']}» جارٍ الآن في "
                       f"{current['hall_name']} — ينتهي {to12(current['end_time'])}. "
                       f"الاختبار التالي «{nxt['course_name']}» يبدأ بعد {gap} دقيقة فقط!")
                is_warn = True
        elif current:
            rem = self._exam_mins(current,"end_time") - nm
            msg = (f"●  اختبار جارٍ الآن: «{current['course_name']}» في "
                   f"{current['hall_name']} — ينتهي خلال {rem} دقيقة  ({to12(current['end_time'])})")

        if not msg:
            return
        bg  = "#FFF5F5" if is_warn else "#F0FFF4"
        brd = "#FEB2B2" if is_warn else "#9AE6B4"
        fg  = "#C53030" if is_warn else "#276749"
        banner = tk.Frame(self.body, bg=bg,
                          highlightthickness=1, highlightbackground=brd)
        banner.pack(fill="x", padx=pad, pady=(0,8), ipady=7)
        tk.Label(banner, text=msg, font=("Segoe UI", 9),
                 bg=bg, fg=fg, wraplength=900,
                 justify="right", anchor="e").pack(fill="x", padx=14)

    # ─────────────────────────────────────────
    def _build_kpi_row(self, stats, today_exams, all_exams, week_exams, pad):
        row = tk.Frame(self.body, bg=COLORS["bg"])
        row.pack(fill="x", padx=pad, pady=(0,10))

        now = datetime.now()
        running = sum(1 for e in today_exams if self._is_running(e, now))

        active_doctors = len(set(
            e.get("doctor_name","") for e in all_exams
            if e["status"] != "cancelled" and e.get("doctor_name")
        ))

        kpis = [
            ("📅", str(stats["upcoming_exams"]),  "اختبارات قادمة",
             COLORS["primary"], "#EBF4FF",
             f"↑ {len(week_exams)} هذا الأسبوع", "#F0FFF4", "#276749", True),

            ("✅", str(stats["completed_exams"]), "منتهية هذا الشهر",
             COLORS["success"], "#F0FFF4",
             "هذا الشهر", "#F7FAFC", COLORS["text_gray"], False),

            ("🏛",  str(stats["total_halls"]),     "قاعات نشطة",
             "#D69E2E", "#FFFBEB",
             f"من أصل 8 قاعات", "#F7FAFC", COLORS["text_gray"], False),

            ("⏰", str(stats["today_exams"]),     "اختبارات اليوم",
             "#E53E3E", "#FFF5F5",
             f"{running} جارٍ الآن" if running else "لا يوجد الآن",
             "#FFF5F5" if running else "#F7FAFC",
             "#C53030" if running else COLORS["text_gray"], running > 0),

            ("👤", str(active_doctors),           "دكاترة نشطون",
             "#553C9A", "#FAF5FF",
             "لهم حجوزات", "#F7FAFC", COLORS["text_gray"], False),
        ]

        for icon, val, lbl, color, icon_bg, trend, trend_bg, trend_fg, is_up in kpis:
            c = tk.Frame(row, bg=COLORS["card"],
                         highlightthickness=1,
                         highlightbackground=COLORS["border"])
            c.pack(side="right", fill="both", expand=True, padx=(0,8))

            # خط ملوّن يمين
            tk.Frame(c, bg=color, width=3).pack(side="right", fill="y")

            inner = tk.Frame(c, bg=COLORS["card"])
            inner.pack(fill="both", expand=True, padx=(12,0), pady=12)

            # أيقونة
            ico = tk.Frame(inner, bg=icon_bg, width=34, height=34)
            ico.pack(anchor="w", pady=(0,6))
            ico.pack_propagate(False)
            tk.Label(ico, text=icon, font=("Segoe UI Emoji", 14),
                     bg=icon_bg).place(relx=.5, rely=.5, anchor="center")

            tk.Label(inner, text=val,
                     font=("Segoe UI", 24, "bold"),
                     bg=COLORS["card"], fg=color,
                     anchor="e").pack(fill="x")
            tk.Label(inner, text=lbl,
                     font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=COLORS["text_gray"],
                     anchor="e").pack(fill="x")
            tk.Label(inner, text=trend,
                     font=("Segoe UI", 8),
                     bg=trend_bg, fg=trend_fg,
                     padx=5, pady=1, anchor="e").pack(anchor="e", pady=(4,0))

    # ─────────────────────────────────────────
    def _build_middle_row(self, today_exams, all_exams, stats, now, pad):
        row = tk.Frame(self.body, bg=COLORS["bg"])
        row.pack(fill="x", padx=pad, pady=(0,10))

        # ── جدول اليوم (يمين، أكبر) ──────────
        left = tk.Frame(row, bg=COLORS["card"],
                        highlightthickness=1,
                        highlightbackground=COLORS["border"])
        left.pack(side="right", fill="both", expand=True, padx=(0,8))

        ar_days = {"Monday":"الاثنين","Tuesday":"الثلاثاء","Wednesday":"الأربعاء",
                   "Thursday":"الخميس","Friday":"الجمعة","Saturday":"السبت","Sunday":"الأحد"}
        ar_mon  = {"January":"يناير","February":"فبراير","March":"مارس",
                   "April":"أبريل","May":"مايو","June":"يونيو","July":"يوليو",
                   "August":"أغسطس","September":"سبتمبر","October":"أكتوبر",
                   "November":"نوفمبر","December":"ديسمبر"}
        badge_date = f"{ar_days.get(now.strftime('%A'),'')} {now.day} {ar_mon.get(now.strftime('%B'),'')}"
        self._card_hdr(left, "جدول اليوم المباشر", badge_date)

        nm = self._get_now_mins(now)
        sorted_today = sorted(today_exams, key=lambda x: x["start_time"])

        if not sorted_today:
            tk.Label(left, text="لا يوجد اختبارات اليوم",
                     font=("Segoe UI", 10),
                     bg=COLORS["card"], fg=COLORS["text_gray"],
                     anchor="center").pack(pady=24, fill="x")
        else:
            tl = tk.Frame(left, bg=COLORS["card"])
            tl.pack(fill="x", padx=12, pady=(0,12))

            for e in sorted_today[:8]:
                sh = self._exam_mins(e, "start_time")
                eh = self._exam_mins(e, "end_time")
                is_now  = sh <= nm < eh
                is_next = (sh > nm) and (sh <= nm + 90)

                if is_now:
                    row_bg, dot_c, time_c = "#F0FFF4","#38A169","#276749"
                    brd = "#9AE6B4"
                    status = "● جارٍ الآن"
                    status_c = "#276749"
                    status_bg = "#C6F6D5"
                elif is_next:
                    row_bg, dot_c, time_c = "#FFFBEB","#D69E2E","#744210"
                    brd = "#FAD68E"
                    rem = sh - nm
                    status = f"⏱ بعد {rem} دقيقة"
                    status_c = "#744210"
                    status_bg = "#FEFCBF"
                else:
                    row_bg, dot_c, time_c = "#F7FAFC","#CBD5E0",COLORS["text_gray"]
                    brd = COLORS["border"]
                    status = ""
                    status_c = status_bg = ""

                item = tk.Frame(tl, bg=row_bg,
                                highlightthickness=1,
                                highlightbackground=brd)
                item.pack(fill="x", pady=3, ipady=5)

                # نقطة + وقت
                left_f = tk.Frame(item, bg=row_bg)
                left_f.pack(side="left", padx=(8,0))
                tk.Frame(left_f, bg=dot_c, width=9, height=9,
                         ).pack(pady=2)
                tk.Label(left_f, text=f"{to12(e['start_time'])}",
                         font=("Segoe UI", 8, "bold"),
                         bg=row_bg, fg=time_c).pack()

                # اسم المادة + meta
                mid_f = tk.Frame(item, bg=row_bg)
                mid_f.pack(side="right", fill="x", expand=True, padx=8)
                tk.Label(mid_f, text=e["course_name"],
                         font=("Segoe UI", 10, "bold"),
                         bg=row_bg, fg=COLORS["text_dark"],
                         anchor="e").pack(fill="x")
                meta = f"{e.get('doctor_name','')}  ·  {e['hall_name']}"
                tk.Label(mid_f, text=meta,
                         font=("Segoe UI", 8),
                         bg=row_bg, fg=COLORS["text_gray"],
                         anchor="e").pack(fill="x")

                if status:
                    tk.Label(mid_f, text=status,
                             font=("Segoe UI", 8, "bold"),
                             bg=status_bg, fg=status_c,
                             padx=4, pady=1,
                             anchor="e").pack(anchor="e", pady=(2,0))

        # ── استخدام القاعات (يسار) ────────────
        right = tk.Frame(row, bg=COLORS["card"],
                         highlightthickness=1,
                         highlightbackground=COLORS["border"],
                         width=240)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        from collections import Counter
        hall_counts = Counter(
            e["hall_name"] for e in all_exams
            if e["status"] != "cancelled"
        )
        total_h = sum(hall_counts.values()) or 1
        top_halls = hall_counts.most_common(6)

        self._card_hdr(right, "استخدام القاعات",
                       f"إجمالي {stats['total_exams']} حجز")

        bar_f = tk.Frame(right, bg=COLORS["card"])
        bar_f.pack(fill="x", padx=14, pady=(0,14))

        bar_colors = [COLORS["primary"], "#3182CE", "#4299E1",
                      "#63B3ED", "#90CDF4", "#BEE3F8"]

        for i, (hall, cnt) in enumerate(top_halls):
            pct = int(cnt / total_h * 100)
            color = bar_colors[i % len(bar_colors)]

            brow = tk.Frame(bar_f, bg=COLORS["card"])
            brow.pack(fill="x", pady=5)

            # اسم + عدد
            top = tk.Frame(brow, bg=COLORS["card"])
            top.pack(fill="x")
            tk.Label(top, text=hall,
                     font=("Segoe UI", 10, "bold"),
                     bg=COLORS["card"], fg=COLORS["text_dark"],
                     anchor="e").pack(side="right")
            tk.Label(top, text=f"{cnt}",
                     font=("Segoe UI", 9, "bold"),
                     bg=COLORS["card"], fg=color,
                     anchor="w").pack(side="left")

            # شريط — نرسمه بعد رسم الواجهة
            track = tk.Frame(brow, bg=COLORS["bg"], height=7)
            track.pack(fill="x", pady=(3,0))

            # نحتفظ بمرجع لتحديث الشريط بعد الظهور
            fill_holder = {"frame": None, "pct": pct, "color": color}
            self._bar_refs.append((track, fill_holder))

            def make_updater(tf, fh):
                def upd(ev=None):
                    w = tf.winfo_width()
                    if w < 4:
                        tf.after(50, upd)
                        return
                    fw = max(int(w * fh["pct"] / 100), 3 if fh["pct"] > 0 else 0)
                    if fh["frame"] and fh["frame"].winfo_exists():
                        fh["frame"].place_forget()
                    if fw > 0:
                        fh["frame"] = tk.Frame(tf, bg=fh["color"], height=7)
                        fh["frame"].place(x=0, y=0, width=fw, height=7)
                tf.bind("<Configure>", lambda e, u=upd: u())
                tf.after(100, upd)
            make_updater(track, fill_holder)

            tk.Label(brow, text=f"{pct}%",
                     font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=COLORS["text_gray"],
                     anchor="w").pack(anchor="w")

    # ─────────────────────────────────────────
    def _build_bottom_row(self, all_exams, pad):
        row = tk.Frame(self.body, bg=COLORS["bg"])
        row.pack(fill="x", padx=pad, pady=(0,10))

        # ── الرسم البياني (أكبر) ─────────────
        self._build_week_chart(row, all_exams)

        # ── الأقسام ──────────────────────────
        self._build_dept_panel(row, all_exams)

        # ── سجل النشاط ───────────────────────
        self._build_activity_panel(row)

    # ─────────────────────────────────────────
    def _build_week_chart(self, parent, all_exams):
        panel = tk.Frame(parent, bg=COLORS["card"],
                         highlightthickness=1,
                         highlightbackground=COLORS["border"])
        panel.pack(side="right", fill="both", expand=True, padx=(0,8))

        self._card_hdr(panel, "توزيع الاختبارات — 7 أيام قادمة", "الأسبوع الحالي")

        now = datetime.now()

        # نحسب كل الأيام السبعة القادمة مع عدد اختباراتها
        days_data = []
        ar_days_short = {
            "Sunday":"أحد","Monday":"اثنين","Tuesday":"ثلاثاء",
            "Wednesday":"أربعاء","Thursday":"خميس","Friday":"جمعة","Saturday":"سبت"
        }
        for i in range(7):
            d     = now + timedelta(days=i)
            d_str = d.strftime("%Y-%m-%d")
            d_en  = d.strftime("%A")
            cnt   = sum(1 for e in all_exams
                        if e["exam_date"] == d_str and e["status"] == "scheduled")
            is_h  = d_en in ("Friday","Saturday")
            days_data.append({
                "date":    d_str,
                "day_ar":  ar_days_short.get(d_en, d_en),
                "count":   cnt,
                "holiday": is_h,
                "is_today": i == 0,
            })

        max_cnt = max((d["count"] for d in days_data), default=0) or 1
        BAR_MAX = 80   # ارتفاع الأعمدة بالـ pixels

        chart_outer = tk.Frame(panel, bg=COLORS["card"])
        chart_outer.pack(fill="x", padx=16, pady=(0,16))

        for d in days_data:
            col = tk.Frame(chart_outer, bg=COLORS["card"])
            col.pack(side="right", fill="y", expand=True, padx=3)

            # القيمة فوق العمود
            val_txt = "ع" if d["holiday"] else str(d["count"])
            val_fg = ("#C53030" if d["holiday"]
                      else (COLORS["primary"] if d["count"] > 0 else COLORS["text_gray"]))
            tk.Label(col, text=val_txt,
                     font=("Segoe UI", 9, "bold"),
                     bg=COLORS["card"], fg=val_fg).pack()

            # حساب ارتفاع العمود
            h_bar = max(int(BAR_MAX * d["count"] / max_cnt), 4) if d["count"] > 0 else 4

            # spacer فوق العمود
            tk.Frame(col, bg=COLORS["card"],
                     height=BAR_MAX - h_bar).pack(fill="x")

            # العمود نفسه
            bar_bg = ("#FED7D7" if d["holiday"]
                      else (COLORS["primary"] if d["count"] > 0
                            else COLORS["border"]))
            bar_frame = tk.Frame(col, bg=bar_bg, height=h_bar)
            bar_frame.pack(fill="x")

            # إطار خاص لليوم الحالي
            if d["is_today"] and not d["holiday"]:
                bar_frame.config(bg="#1A50B8")  # أغمق قليلاً

            # اسم اليوم
            day_fg = "#C53030" if d["holiday"] else COLORS["text_gray"]
            tk.Label(col, text=d["day_ar"][:3],
                     font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=day_fg).pack(pady=(3,0))

            # نقطة "اليوم"
            if d["is_today"]:
                tk.Label(col, text="●",
                         font=("Segoe UI", 7),
                         bg=COLORS["card"],
                         fg=COLORS["primary"]).pack()

    # ─────────────────────────────────────────
    def _build_dept_panel(self, parent, all_exams):
        panel = tk.Frame(parent, bg=COLORS["card"],
                         highlightthickness=1,
                         highlightbackground=COLORS["border"],
                         width=220)
        panel.pack(side="right", fill="y", padx=(0,8))
        panel.pack_propagate(False)

        self._card_hdr(panel, "الأقسام")

        from collections import Counter
        dept_counts = Counter(
            e.get("department","غير محدد") or "غير محدد"
            for e in all_exams if e["status"] != "cancelled"
        )
        total = sum(dept_counts.values()) or 1

        dept_styles = [
            ("#EBF4FF","#2B6CB0",COLORS["primary"]),
            ("#F0FFF4","#276749","#38A169"),
            ("#FAF5FF","#6B46C1","#805AD5"),
            ("#FFFBEB","#744210","#D69E2E"),
            ("#FFF5F5","#C53030","#E53E3E"),
        ]

        df = tk.Frame(panel, bg=COLORS["card"])
        df.pack(fill="x", padx=12, pady=(0,12))

        for i, (dept, cnt) in enumerate(dept_counts.most_common(5)):
            icon_bg, icon_fg, bar_c = dept_styles[i % len(dept_styles)]
            pct = int(cnt / total * 100)

            brow = tk.Frame(df, bg=COLORS["card"])
            brow.pack(fill="x", pady=5)

            # دائرة ملونة
            circle = tk.Label(brow, text=dept[:2],
                               font=("Segoe UI", 8, "bold"),
                               bg=icon_bg, fg=icon_fg,
                               width=3, pady=4)
            circle.pack(side="right", padx=(0,6))

            mid = tk.Frame(brow, bg=COLORS["card"])
            mid.pack(side="right", fill="x", expand=True)

            tk.Label(mid, text=dept,
                     font=("Segoe UI", 9, "bold"),
                     bg=COLORS["card"], fg=COLORS["text_dark"],
                     anchor="e").pack(fill="x")

            # شريط تقدم — نرسمه بعد الظهور
            track = tk.Frame(mid, bg=COLORS["bg"], height=4)
            track.pack(fill="x", pady=(2,0))

            fill_holder = {"frame": None, "pct": pct, "color": bar_c}

            def make_dept_bar(tf, fh):
                def upd(ev=None):
                    w = tf.winfo_width()
                    if w < 4:
                        tf.after(50, upd)
                        return
                    fw = max(int(w * fh["pct"] / 100), 3 if fh["pct"] > 0 else 0)
                    if fh["frame"] and fh["frame"].winfo_exists():
                        fh["frame"].place_forget()
                    if fw > 0:
                        fh["frame"] = tk.Frame(tf, bg=fh["color"], height=4)
                        fh["frame"].place(x=0, y=0, width=fw, height=4)
                tf.bind("<Configure>", lambda e, u=upd: u())
                tf.after(100, upd)
            make_dept_bar(track, fill_holder)

            tk.Label(brow, text=str(cnt),
                     font=("Segoe UI", 9),
                     bg=COLORS["card"], fg=COLORS["text_gray"],
                     anchor="w").pack(side="left")

    # ─────────────────────────────────────────
    def _build_activity_panel(self, parent):
        panel = tk.Frame(parent, bg=COLORS["card"],
                         highlightthickness=1,
                         highlightbackground=COLORS["border"],
                         width=210)
        panel.pack(side="right", fill="y")
        panel.pack_propagate(False)

        self._card_hdr(panel, "سجل النشاط", "آخر الأحداث")

        act_map = {
            "LOGIN_SUCCESS": ("🔑","#EBF4FF","دخل إلى النظام"),
            "LOGIN_FAIL":    ("⚠", "#FFF5F5","محاولة دخول فاشلة"),
            "EXAM_UPDATE":   ("✏", "#FFFBEB","تعديل حجز"),
            "EXAM_DELETE":   ("🗑","#FFF5F5","حذف حجز"),
            "EXAM_ADD":      ("➕","#F0FFF4","حجز جديد"),
        }

        try:
            conn = database.get_connection()
            rows = conn.execute("""
                SELECT a.action, a.details, a.created_at, u.full_name
                FROM   audit_log a
                LEFT JOIN users u ON a.user_id = u.id
                ORDER BY a.id DESC LIMIT 6
            """).fetchall()
            conn.close()
            logs = [dict(r) for r in rows]
        except Exception:
            logs = []

        af = tk.Frame(panel, bg=COLORS["card"])
        af.pack(fill="both", expand=True, padx=12, pady=(0,12))

        if not logs:
            tk.Label(af, text="لا يوجد سجل بعد",
                     font=("Segoe UI", 9),
                     bg=COLORS["card"], fg=COLORS["text_gray"]).pack(pady=20)
            return

        for log in logs:
            action = log.get("action","")
            icon_txt, icon_bg, label_txt = act_map.get(action, ("●","#F7FAFC", action))
            name = log.get("full_name","") or ""

            try:
                log_dt = datetime.strptime(log["created_at"], "%Y-%m-%d %H:%M:%S")
                diff   = datetime.now() - log_dt
                mins   = int(diff.total_seconds() // 60)
                if mins < 1:       time_txt = "الآن"
                elif mins < 60:    time_txt = f"منذ {mins} دقيقة"
                elif mins < 1440:  time_txt = f"منذ {mins//60} ساعة"
                else:              time_txt = f"منذ {mins//1440} يوم"
            except Exception:
                time_txt = ""

            row = tk.Frame(af, bg=COLORS["card"])
            row.pack(fill="x", pady=3)
            tk.Frame(row, bg=COLORS["border"], height=1).pack(fill="x", pady=(0,3))

            ic = tk.Label(row, text=icon_txt,
                          font=("Segoe UI Emoji", 11),
                          bg=icon_bg, width=2, pady=3)
            ic.pack(side="right", padx=(0,6))

            body = tk.Frame(row, bg=COLORS["card"])
            body.pack(side="right", fill="x", expand=True)

            txt = f"{name} — {label_txt}" if name else label_txt
            tk.Label(body, text=txt,
                     font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=COLORS["text_dark"],
                     anchor="e", wraplength=160,
                     justify="right").pack(fill="x")
            tk.Label(body, text=time_txt,
                     font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=COLORS["text_gray"],
                     anchor="e").pack(fill="x")


class BookingPage:
    """
    واجهة حجز قاعة اختبار الاحترافية:
    - يمين: Sidebar الخطوات + ملخص حي
    - وسط: النموذج (بطاقات القاعات + Grid الأوقات + Timeline)
    """

    # ── ألوان خاصة بالصفحة ──────────────────────
    C = {
        "sidebar_bg":   "#0F172A",
        "sidebar_brd":  "#1E293B",
        "step_done":    "#059669",
        "step_active":  "#3B82F6",
        "step_idle":    "#1E293B",
        "header_bg":    "#1E40AF",
        "header_text":  "#BFDBFE",
        "sec_num_bg":   "#EFF6FF",
        "sec_num_fg":   "#1D4ED8",
        "sec_num_brd":  "#BFDBFE",
        "inp_bg":       "#F8FAFC",
        "inp_brd":      "#E2E8F0",
        "inp_hover":    "#EFF6FF",
        "inp_filled":   "#EFF6FF",
        "inp_filled_fg":"#1D4ED8",
        "inp_filled_brd":"#3B82F6",
        "hall_sel_bg":  "#EFF6FF",
        "hall_sel_brd": "#1D4ED8",
        "hall_busy_bg": "#FEF2F2",
        "hall_busy_brd":"#FECACA",
        "pill_free":    "#D1FAE5",
        "pill_free_fg": "#065F46",
        "pill_busy_bg": "#FEE2E2",
        "pill_busy_fg": "#991B1B",
        "pill_sel_bg":  "#DBEAFE",
        "pill_sel_fg":  "#1D4ED8",
        "t_sel_bg":     "#1D4ED8",
        "t_sel_fg":     "#FFFFFF",
        "t_range_bg":   "#EFF6FF",
        "t_range_fg":   "#3B82F6",
        "t_range_brd":  "#BFDBFE",
        "t_busy_bg":    "#FEF2F2",
        "t_busy_fg":    "#FCA5A5",
        "t_busy_brd":   "#FECACA",
        "t_idle_bg":    "#F8FAFC",
        "t_idle_fg":    "#374151",
        "t_idle_brd":   "#E2E8F0",
        "dur_sel_bg":   "#1D4ED8",
        "dur_sel_fg":   "#FFFFFF",
        "dur_idle_bg":  "#F8FAFC",
        "dur_idle_fg":  "#374151",
        "dur_idle_brd": "#E2E8F0",
        "tl_free":      "#F1F5F9",
        "tl_busy":      "#FEE2E2",
        "tl_sel":       "#1D4ED8",
        "foot_ok_bg":   "#F0FFF4",
        "foot_ok_fg":   "#065F46",
        "foot_ok_brd":  "#6EE7B7",
        "foot_warn_bg": "#FFFBEB",
        "foot_warn_fg": "#92400E",
        "foot_warn_brd":"#FDE68A",
        "submit_bg":    "#1D4ED8",
        "submit_hover": "#1E40AF",
        "lock_bg":      "#F0FFF4",
        "lock_brd":     "#6EE7B7",
        "lock_fg":      "#065F46",
        "lock_pill_bg": "#D1FAE5",
        "lock_pill_fg": "#065F46",
        "day_box_bg":   "#1D4ED8",
        "summary_bg":   "#0D1829",
        "summary_brd":  "#1E3A5F",
    }

    def prefill(self, hall_name: str, start_time: str = None,
                date_str: str = None, end_time: str = None):
        """
        تعبئة متأخرة — أُبقيت للتوافق فقط.
        المسار المفضّل الآن هو تمرير preset إلى المُنشئ (انظر __init__)،
        فتُبنى الصفحة صحيحة من أول مرة بلا قفزة مرئية في التاريخ والقاعة.
        """
        try:
            if date_str:
                y, m, d = (int(x) for x in date_str.split("-"))
                import calendar as _cal
                self.combo_year.set(str(y))
                self.combo_month.set(MONTHS_REV.get(m, self.combo_month.get()))
                # نحسب الأيام المتاحة يدوياً ونضبط combo_day مباشرة
                # بدون استدعاء _on_date_change الذي كان يُعيد اليوم للأول
                days_count = _cal.monthrange(y, m)[1]
                from datetime import date as _date
                today = _date.today()
                available = [str(x) for x in range(1, days_count+1)
                             if _date(y, m, x) >= today]
                if not available:
                    available = [str(days_count)]
                self.combo_day["values"] = available
                self.combo_day.set(str(d))
                self._on_day_selected()

            if start_time:
                self._sel_start = to12(clean_to24(start_time))
                if end_time:
                    dur = (database._normalize_time(clean_to24(end_time))
                           - database._normalize_time(clean_to24(start_time))) // 60
                    if dur in (1, 2, 3):
                        self._duration = dur
                        self._update_dur_btns()

            hall_obj = next((h for h in database.get_all_halls(active_only=True)
                             if h["name"] == hall_name), None)
            cap = str(hall_obj.get("capacity", "")) if hall_obj else ""
            if cap not in ("أكثر من 100 طالب", "من 50 إلى 100 طالب", "أقل من 50 طالب"):
                cap = "أكثر من 100 طالب"
            self._prefill_hall = hall_name
            self._on_cap_select(cap)
            self._select_hall_in_combo(hall_name)
            self._prefill_hall = None

            self._update_sel_card()
            self._update_time_grid()
            self._update_timeline()
            self._refresh_summary()
        except Exception as ex:
            print(f"[prefill] خطأ: {ex}")
            self._prefill_hall = None

    def __init__(self, parent, user_data, dashboard=None, preset=None):
        """
        preset: dict اختياري {hall, start, end, date} قادم من صفحة استعلام
        القاعات. نستقبله هنا لتُبنى الصفحة بالقيم الصحيحة من أول مرة.
        (النسخة السابقة كانت تبني الصفحة بقيم افتراضية ثم تُعبّئها بعد 300ms،
         فيرى المستخدم التاريخ والقاعة يقفزان أمامه.)
        """
        self.parent      = parent
        self.user_data   = user_data
        self.dashboard   = dashboard
        self._preset     = preset or {}
        # حالة UI
        self._sel_hall     = None   # اسم القاعة المختارة
        self._sel_start    = None   # وقت البداية
        self._duration     = 2      # المدة بالساعات
        self._hall_btns    = {}     # {hall_name: frame}
        self._time_btns    = {}     # {time_str: frame}
        self._dur_btns     = {}     # {hours: frame}
        self._conflict_msg = ""
        # widgets للتحديث
        self._summary_vals = {}
        self._status_lbl   = None
        self._tl_frame     = None
        self._foot_msg_lbl = None
        self._build()

    # ════════════════════════════════════════════
    def _build(self):
        hdr = make_page_header(self.parent, "🏛  حجز قاعة اختبار")

        # outer: sidebar + main
        outer = tk.Frame(self.parent, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=20, pady=(8, 15))

        # sidebar على اليمين (في RTL يكون يمين = pack side=right)
        self._build_sidebar(outer)

        # النموذج الرئيسي
        self._build_main_form(outer)

    # ════════════════════════════════════════════
    def _build_sidebar(self, parent):
        sb = tk.Frame(parent, bg=self.C["sidebar_bg"], width=230)
        sb.pack(side="right", fill="y", padx=(10, 0))
        sb.pack_propagate(False)

        # ── شعار ──────────────────────────────
        logo_f = tk.Frame(sb, bg=self.C["sidebar_bg"])
        logo_f.pack(fill="x", padx=16, pady=(20, 0))
        tk.Frame(logo_f, bg="#1E3A5F", width=36, height=36,
                 ).pack(side="right")

        txt_f = tk.Frame(logo_f, bg=self.C["sidebar_bg"])
        txt_f.pack(side="right", padx=(0, 8))
        tk.Label(txt_f, text="جامعة الأمير سطام",
                 font=("Segoe UI", 9, "bold"),
                 bg=self.C["sidebar_bg"], fg="#F1F5F9",
                 anchor="e").pack(fill="x")
        tk.Label(txt_f, text="نظام جدولة الاختبارات",
                 font=("Segoe UI", 8),
                 bg=self.C["sidebar_bg"], fg="#475569",
                 anchor="e").pack(fill="x")

        tk.Frame(sb, bg="#1E293B", height=1).pack(fill="x", padx=16, pady=14)

        # ── خطوات ─────────────────────────────
        steps = [
            ("المادة والدكتور",  "step_done"),
            ("القاعة والتاريخ",  "step_active"),
            ("الوقت",            "step_active"),
            ("تأكيد الحجز",      "step_idle"),
        ]
        self._step_labels = []
        for i, (title, state) in enumerate(steps):
            sf = tk.Frame(sb, bg=self.C["sidebar_bg"])
            sf.pack(fill="x", padx=16, pady=4)

            # رقم
            num_c = {"step_done":   self.C["step_done"],
                     "step_active": self.C["step_active"],
                     "step_idle":   self.C["step_idle"]}[state]
            num_txt = "✓" if state == "step_done" else str(i + 1)
            num_lbl = tk.Label(sf, text=num_txt,
                               font=("Segoe UI", 10, "bold"),
                               bg=num_c, fg="#FFFFFF",
                               width=2, pady=4)
            num_lbl.pack(side="right", padx=(0, 8))

            # عنوان
            body = tk.Frame(sf, bg=self.C["sidebar_bg"])
            body.pack(side="right", fill="x", expand=True)
            title_fg = ("#F1F5F9" if state != "step_idle" else "#475569")
            tk.Label(body, text=title,
                     font=("Segoe UI", 9, "bold"),
                     bg=self.C["sidebar_bg"], fg=title_fg,
                     anchor="e").pack(fill="x")
            sub_lbl = tk.Label(body, text="",
                               font=("Segoe UI", 8),
                               bg=self.C["sidebar_bg"], fg="#93C5FD",
                               anchor="e")
            sub_lbl.pack(fill="x")
            self._step_labels.append(sub_lbl)

            # خط رابط
            if i < len(steps) - 1:
                tk.Frame(sb, bg="#1E293B", height=1,
                         width=1).pack(anchor="e", padx=(0, 28))

        # ── ملخص الحجز ────────────────────────
        tk.Frame(sb, bg="#1E293B", height=1).pack(fill="x", padx=16, pady=12)

        summ = tk.Frame(sb, bg=self.C["summary_bg"],
                        highlightthickness=1,
                        highlightbackground=self.C["summary_brd"])
        summ.pack(fill="x", padx=14, pady=(0, 16))

        tk.Label(summ, text="ملخص الحجز",
                 font=("Segoe UI", 8, "bold"),
                 bg=self.C["summary_bg"], fg="#3B82F6",
                 anchor="e").pack(fill="x", padx=10, pady=(8, 6))

        fields = [
            ("المادة",   "course",  "#60A5FA"),
            ("الدكتور",  "doctor",  "#F1F5F9"),
            ("القاعة",   "hall",    "#60A5FA"),
            ("التاريخ",  "date",    "#F1F5F9"),
            ("الوقت",    "time",    "#34D399"),
            ("الحالة",   "status",  "#34D399"),
        ]
        for key_ar, key, val_fg in fields:
            row = tk.Frame(summ, bg=self.C["summary_bg"])
            row.pack(fill="x", padx=10, pady=2)
            tk.Label(row, text=key_ar,
                     font=("Segoe UI", 8),
                     bg=self.C["summary_bg"], fg="#64748B",
                     anchor="e").pack(side="right")
            val = tk.Label(row, text="—",
                           font=("Segoe UI", 8, "bold"),
                           bg=self.C["summary_bg"], fg=val_fg,
                           anchor="w")
            val.pack(side="left")
            self._summary_vals[key] = val
            tk.Frame(summ, bg="#1E293B", height=1).pack(fill="x", padx=10)

        tk.Frame(summ, height=6, bg=self.C["summary_bg"]).pack()

        # تحديث الملخص بالبيانات الأولية
        self._refresh_summary()

    # ════════════════════════════════════════════
    def _build_main_form(self, parent):
        # Canvas scrollable
        cv  = tk.Canvas(parent, bg="#FFFFFF", highlightthickness=0)
        vsb = ttk.Scrollbar(parent, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="left", fill="y")
        cv.pack(side="right", fill="both", expand=True)

        card = tk.Frame(cv, bg="#FFFFFF")
        wid  = cv.create_window((0, 0), window=card, anchor="nw")

        def _cfg(e):
            cv.configure(scrollregion=cv.bbox("all"))
            cv.itemconfig(wid, width=cv.winfo_width())
        card.bind("<Configure>", _cfg)
        cv.bind("<Configure>", lambda e: cv.itemconfig(wid, width=e.width))
        cv.bind_all("<MouseWheel>",
                    lambda e: cv.yview_scroll(int(-1*(e.delta/120)), "units"))

        # ── ترويسة زرقاء داخل النموذج ──────────
        top = tk.Frame(card, bg=self.C["header_bg"])
        top.pack(fill="x")

        tk.Label(top, text="حجز قاعة اختبار",
                 font=("Segoe UI", 14, "bold"),
                 bg=self.C["header_bg"], fg="#FFFFFF",
                 anchor="e").pack(side="right", padx=22, pady=14)

        dot_f = tk.Frame(top, bg=self.C["header_bg"])
        dot_f.pack(side="left", padx=16, pady=14)
        dot = tk.Label(dot_f, width=8, height=1,
                       bg="#059669", text="")
        dot.pack(side="right", padx=(0, 4))
        tk.Label(dot_f, text="النظام متصل",
                 font=("Segoe UI", 8),
                 bg=self.C["header_bg"], fg=self.C["header_text"]).pack(side="right")

        body = tk.Frame(card, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=24, pady=20)

        # ─ ① الدكتور — أول حقل ────────────────
        self._sec_hdr(body, "١", "الدكتور والمادة", "ⓘ")

        is_admin  = self.user_data.get("role") == "admin"
        full_name = self.user_data.get("full_name", "")

        self._field_lbl(body, "اسم الدكتور *")

        if is_admin:
            # Admin: حقل قابل للتعديل مع قيمة افتراضية
            doctor_row = tk.Frame(body, bg="#FFFFFF")
            doctor_row.pack(fill="x", pady=(0, 4))

            self.entry_doctor = tk.Entry(doctor_row,
                                          font=("Segoe UI", 11, "bold"),
                                          bg=self.C["inp_filled"],
                                          fg=self.C["inp_filled_fg"],
                                          relief="flat", justify="right",
                                          highlightthickness=1,
                                          highlightbackground=self.C["inp_filled_brd"])
            self.entry_doctor.pack(side="right", fill="x", expand=True, ipady=8, padx=(6,0))
            self.entry_doctor.insert(0, full_name)

            edit_pill = tk.Label(doctor_row,
                                  text="✏ قابل للتعديل",
                                  font=("Segoe UI", 8, "bold"),
                                  bg="#DBEAFE", fg="#1D4ED8",
                                  padx=8, pady=2)
            edit_pill.pack(side="left")
            tk.Label(body, text="مدير النظام يقدر يغير اسم الدكتور",
                     font=("Segoe UI", 8),
                     bg="#FFFFFF", fg="#9CA3AF",
                     anchor="e").pack(fill="x", pady=(0, 12))
        else:
            # Staff: مقفل — يظهر اسمه فقط
            lock_f = tk.Frame(body,
                              bg=self.C["lock_bg"],
                              highlightthickness=1,
                              highlightbackground=self.C["lock_brd"])
            lock_f.pack(fill="x", pady=(0, 4))
            tk.Label(lock_f, text=full_name,
                     font=("Segoe UI", 11, "bold"),
                     bg=self.C["lock_bg"], fg=self.C["lock_fg"],
                     anchor="e").pack(side="right", padx=12, pady=8)
            tk.Label(lock_f, text="🔒 مرتبط بحسابك",
                     font=("Segoe UI", 8, "bold"),
                     bg=self.C["lock_pill_bg"], fg=self.C["lock_pill_fg"],
                     padx=6, pady=2).pack(side="left", padx=10)

            self.entry_doctor = tk.Entry(body)
            self.entry_doctor.insert(0, full_name)
            self.entry_doctor.config(state="readonly")
            self.entry_doctor.pack_forget()   # مخفي — للحفظ فقط

            tk.Label(body, text="يُعبأ تلقائياً من بيانات حسابك",
                     font=("Segoe UI", 8),
                     bg="#FFFFFF", fg="#9CA3AF",
                     anchor="e").pack(fill="x", pady=(0, 12))

        # صف: القسم + المادة (بعد الدكتور)
        row1 = tk.Frame(body, bg="#FFFFFF")
        row1.pack(fill="x", pady=(0, 8))

        dept_f = tk.Frame(row1, bg="#FFFFFF")
        dept_f.pack(side="right", fill="x", expand=True, padx=(8, 0))
        self._field_lbl(dept_f, "القسم *")
        self.combo_dept = self._mk_combo(dept_f, list(DEPARTMENTS.keys()))
        self.combo_dept.bind("<<ComboboxSelected>>", self._on_dept)

        course_f = tk.Frame(row1, bg="#FFFFFF")
        course_f.pack(side="right", fill="x", expand=True)
        self._field_lbl(course_f, "اسم المادة *")
        self.combo_course = self._mk_combo(course_f, [])

        # ─ ② القاعة ────────────────────────────
        self._sec_hdr(body, "٢", "اختر القاعة", "ⓘ")

        # ── الأزرار الثلاثة ────────────────────────
        self._cap_var = tk.StringVar(value="")
        cap_row = tk.Frame(body, bg="#FFFFFF")
        cap_row.pack(fill="x", pady=(0, 8))

        CAP_OPTIONS = [
            "أكثر من 100 طالب",
            "من 50 إلى 100 طالب",
            "أقل من 50 طالب",
        ]
        self._cap_btns = {}
        for opt in CAP_OPTIONS:
            btn = tk.Button(cap_row, text=opt,
                            font=("Segoe UI", 9, "bold"),
                            bg=self.C["inp_bg"], fg=COLORS["text_gray"],
                            relief="flat", bd=0, cursor="hand2",
                            padx=8, pady=7,
                            highlightthickness=1,
                            highlightbackground=self.C["inp_brd"],
                            command=lambda o=opt: self._on_cap_select(o))
            btn.pack(side="right", fill="x", expand=True, padx=2)
            self._cap_btns[opt] = btn

        # ── منطقة المحتوى (تتغير حسب الخيار) ─────
        self._hall_content = tk.Frame(body, bg="#FFFFFF")
        self._hall_content.pack(fill="x", pady=(0, 12))

        # هياكل مطلوبة للتوافق
        self._all_halls_cache   = None
        self._busy_halls_cache  = None
        self._hall_search_var   = tk.StringVar()
        self._halls_list_frame  = None
        self._sel_card_frame    = tk.Frame(body, bg="#FFFFFF")
        self._sel_card_frame.pack(fill="x", pady=(0, 4))
        self.halls_container    = tk.Frame(body, bg="#FFFFFF")
        self.entry_hall_custom  = None

        # ── عدد الطلاب ──
        # كان self.combo_students = None ثم يُستدعى .get() عليه في _save
        # عند إدخال قاعة جديدة، فينهار البرنامج بـ AttributeError.
        # الآن حقل حقيقي، وقيمته تُحفظ في student_count بجدول المواد.
        stu_f = tk.Frame(body, bg="#FFFFFF")
        stu_f.pack(fill="x", pady=(0, 10))
        self._field_lbl(stu_f, "عدد الطلاب المتوقّع")
        sf_in = tk.Frame(stu_f, bg=self.C["inp_bg"],
                         highlightthickness=1,
                         highlightbackground=self.C["inp_brd"])
        sf_in.pack(fill="x")
        self.entry_students = tk.Entry(sf_in, font=FONTS["input"],
                                       bg=self.C["inp_bg"], fg=COLORS["text_dark"],
                                       relief="flat", justify="right",
                                       insertbackground=COLORS["primary"])
        self.entry_students.pack(fill="x", ipady=8, padx=10)
        self._stu_hint = tk.Label(stu_f, text="اتركه فارغاً إن لم يكن معروفاً",
                                  font=("Segoe UI", 8), bg="#FFFFFF",
                                  fg="#94A3B8", anchor="e")
        self._stu_hint.pack(fill="x", pady=(3, 0))
        self.entry_students.bind("<KeyRelease>", self._on_students_change)
        try:
            self.entry_doctor.bind("<KeyRelease>",
                                   lambda e: self._refresh_summary())
        except Exception:
            pass
        # اسم متوافق مع الكود القديم
        self.combo_students = self.entry_students

        # ─ ③ التاريخ ────────────────────────────
        self._sec_hdr(body, "٣", "التاريخ", "ⓘ")

        date_row = tk.Frame(body, bg="#FFFFFF")
        date_row.pack(fill="x", pady=(0, 12))

        # بطاقة اليوم بالعربي
        self.day_box = tk.Frame(date_row,
                                bg=self.C["day_box_bg"],
                                width=80)
        self.day_box.pack(side="right", fill="y", padx=(8, 0))
        self.day_box.pack_propagate(False)
        self.lbl_day_ar = tk.Label(self.day_box, text="الأحد",
                                    font=("Segoe UI", 12, "bold"),
                                    bg=self.C["day_box_bg"], fg="#FFFFFF")
        self.lbl_day_ar.pack(expand=True)
        self.lbl_day_date = tk.Label(self.day_box, text="",
                                      font=("Segoe UI", 8),
                                      bg=self.C["day_box_bg"], fg="#BFDBFE")
        self.lbl_day_date.pack(pady=(0, 6))

        # الشهر
        mf = tk.Frame(date_row, bg="#FFFFFF")
        mf.pack(side="right", fill="x", expand=True, padx=(8, 0))
        self._field_lbl(mf, "الشهر")
        self.combo_month = self._mk_combo(mf, list(MONTHS.keys()))
        self.combo_month.bind("<<ComboboxSelected>>", self._on_date_change)

        # اليوم
        df = tk.Frame(date_row, bg="#FFFFFF")
        df.pack(side="right", fill="x", expand=True)
        self._field_lbl(df, "اليوم")
        self.combo_day = self._mk_combo(df, [], width=6)
        self.combo_day.bind("<<ComboboxSelected>>", self._on_day_selected)

        # السنة (مخفية لكن موجودة)
        self.combo_year = ttk.Combobox(body, values=YEARS,
                                        state="readonly", justify="right")
        self.combo_year.current(0)
        self.combo_year.bind("<<ComboboxSelected>>", self._on_date_change)

        # ─ ④ الوقت ──────────────────────────────
        self._sec_hdr(body, "٤", "وقت البداية والمدة", "ⓘ")
        tk.Label(body,
                 text="المشطوب = مشغول · الأزرق الداكن = بداية · الأزرق الفاتح = الفترة",
                 font=("Segoe UI", 8),
                 bg="#FFFFFF", fg="#94A3B8", anchor="e").pack(fill="x", pady=(0, 8))

        # Grid الأوقات
        time_grid = tk.Frame(body, bg="#FFFFFF")
        time_grid.pack(fill="x", pady=(0, 4))

        times_to_show = TIMES[:-1]   # بدون آخر وقت (لأنه نهاية فقط)
        for i, t in enumerate(times_to_show):
            col = i % 5
            row_n = i // 5
            btn_f = tk.Frame(time_grid,
                             bg=self.C["t_idle_bg"],
                             highlightthickness=1,
                             highlightbackground=self.C["t_idle_brd"],
                             cursor="hand2")
            btn_f.grid(row=row_n, column=col, padx=3, pady=3, sticky="ew")
            time_grid.columnconfigure(col, weight=1)

            lbl = tk.Label(btn_f, text=t,
                           font=("Segoe UI", 9, "bold"),
                           bg=self.C["t_idle_bg"], fg=self.C["t_idle_fg"],
                           pady=6, cursor="hand2")
            lbl.pack(fill="x")

            self._time_btns[t] = {"frame": btn_f, "label": lbl}

            def _on_time_click(time=t):
                if self._is_past_time(time):
                    self._set_status("⚠ هذا الوقت مضى — اختر وقتاً لاحقاً", error=True)
                    return
                self._sel_start = time
                self._update_time_grid()
                self._refresh_hall_availability()
                self._update_timeline()
                self._refresh_summary()
            btn_f.bind("<Button-1>", lambda e, f=_on_time_click: f())
            lbl.bind("<Button-1>",   lambda e, f=_on_time_click: f())

        # مدة الاختبار
        tk.Frame(body, height=10, bg="#FFFFFF").pack()
        tk.Label(body, text="مدة الاختبار",
                 font=("Segoe UI", 9, "bold"),
                 bg="#FFFFFF", fg="#374151", anchor="e").pack(fill="x", pady=(0, 6))

        dur_row = tk.Frame(body, bg="#FFFFFF")
        dur_row.pack(fill="x", pady=(0, 12))
        durations = [(1, "ساعة"), (2, "ساعتان"), (3, "3 ساعات"), (0, "مخصص")]
        for hrs, lbl_txt in durations:
            f = tk.Frame(dur_row,
                         bg=self.C["dur_sel_bg"] if hrs == 2 else self.C["dur_idle_bg"],
                         highlightthickness=1,
                         highlightbackground=self.C["t_idle_brd"],
                         cursor="hand2")
            f.pack(side="right", expand=True, fill="x", padx=3)
            l = tk.Label(f, text=lbl_txt,
                         font=("Segoe UI", 9, "bold"),
                         bg=self.C["dur_sel_bg"] if hrs == 2 else self.C["dur_idle_bg"],
                         fg=self.C["dur_sel_fg"] if hrs == 2 else self.C["dur_idle_fg"],
                         pady=7, cursor="hand2")
            l.pack(fill="x")
            self._dur_btns[hrs] = {"frame": f, "label": l}

            def _on_dur(h=hrs):
                if h == 0:
                    return   # TODO: مخصص
                # نمنع تجاوز نهاية الدوام (8:00 م) — النسخة السابقة كانت تسمح
                # ببداية 7م ومدة 3 ساعات فينتهي الاختبار 10م خارج الدوام.
                if self._sel_start:
                    st = database._normalize_time(clean_to24(self._sel_start))
                    if st is not None and st + h * 60 > WORK_END:
                        self._set_status(
                            f"⚠ المدة تتجاوز نهاية الدوام ({to12('20:00')})", error=True)
                        return
                self._duration = h
                self._update_dur_btns()
                self._update_time_grid()
                self._refresh_hall_availability()
                self._update_timeline()
                self._refresh_summary()
            f.bind("<Button-1>", lambda e, fn=_on_dur: fn())
            l.bind("<Button-1>", lambda e, fn=_on_dur: fn())

        # ─ Timeline ──────────────────────────────
        self._tl_frame = tk.Frame(body,
                                   bg="#F8FAFC",
                                   highlightthickness=1,
                                   highlightbackground=COLORS["border"])
        self._tl_frame.pack(fill="x", pady=(0, 12))
        tk.Label(self._tl_frame, text="جدول القاعة اليوم",
                 font=("Segoe UI", 8, "bold"),
                 bg="#F8FAFC", fg="#64748B",
                 anchor="e").pack(fill="x", padx=12, pady=(8, 4))
        self._tl_bars = tk.Frame(self._tl_frame, bg="#F8FAFC")
        self._tl_bars.pack(fill="x", padx=12, pady=(0, 8))
        self._tl_legend = tk.Frame(self._tl_frame, bg="#F8FAFC")
        self._tl_legend.pack(fill="x", padx=12, pady=(0, 8))
        self._update_timeline()

        # ─ ⑤ ملاحظات ─────────────────────────────
        self._sec_hdr(body, "٥", "ملاحظات", "(اختياري)")
        self.text_notes = tk.Text(body, font=FONTS["input"],
                                   bg=self.C["inp_bg"], fg=COLORS["text_dark"],
                                   relief="flat", height=3,
                                   highlightthickness=1,
                                   highlightbackground=self.C["inp_brd"])
        self.text_notes.pack(fill="x", pady=(0, 16))

        # ─ شريط الحالة والأزرار ──────────────────
        foot = tk.Frame(card,
                        bg="#FAFBFC",
                        highlightthickness=1,
                        highlightbackground=COLORS["border"])
        foot.pack(fill="x", side="bottom")

        # رسالة الحالة
        self._foot_lbl_frame = tk.Frame(foot, bg="#FAFBFC")
        self._foot_lbl_frame.pack(side="right", padx=16, pady=12)
        self._status_lbl = tk.Label(self._foot_lbl_frame, text="",
                                     font=("Segoe UI", 9),
                                     bg="#FAFBFC", fg=COLORS["success"],
                                     wraplength=300, justify="right",
                                     anchor="e")
        self._status_lbl.pack()

        # أزرار
        btn_f = tk.Frame(foot, bg="#FAFBFC")
        btn_f.pack(side="left", padx=16, pady=12)

        clear_btn = tk.Button(btn_f, text="مسح",
                              font=FONTS["button"],
                              bg="#FFFFFF", fg="#475569",
                              relief="flat", cursor="hand2",
                              highlightthickness=1,
                              highlightbackground=COLORS["border"],
                              padx=18, pady=9,
                              command=self._clear)
        clear_btn.pack(side="left", padx=(0, 8))

        self._submit_btn = tk.Button(btn_f, text="✔  تأكيد الحجز  ←",
                                      font=("Segoe UI", 10, "bold"),
                                      bg=self.C["submit_bg"], fg="#FFFFFF",
                                      relief="flat", cursor="hand2",
                                      padx=22, pady=10,
                                      command=self._save)
        self._submit_btn.pack(side="left")
        self._submit_btn.bind("<Enter>",
            lambda e: self._submit_btn.config(bg=self.C["submit_hover"]))
        self._submit_btn.bind("<Leave>",
            lambda e: self._submit_btn.config(bg=self.C["submit_bg"]))

        # ── تهيئة القيم الافتراضية ────────────────
        self.combo_dept.current(0)
        self._on_dept()

        ps = self._preset or {}

        # التاريخ أولاً — قبل بناء قائمة القاعات لأن حالتها تعتمد عليه
        self.combo_year.current(0)
        self.combo_month.current(datetime.now().month - 1)
        if ps.get("date"):
            try:
                y, m, d = (int(x) for x in ps["date"].split("-"))
                self.combo_year.set(str(y))
                self.combo_month.set(MONTHS_REV.get(m, self.combo_month.get()))
            except Exception:
                pass
        self._on_date_change()
        if ps.get("date"):
            try:
                import calendar as _cal2
                from datetime import date as _d2
                py,pm,pd = (int(x) for x in ps["date"].split("-"))
                dc = _cal2.monthrange(py,pm)[1]
                td = _d2.today()
                av = [str(x) for x in range(1,dc+1) if _d2(py,pm,x)>=td]
                if not av: av=[str(dc)]
                self.combo_day["values"] = av
                self.combo_day.set(str(pd))
                self._on_day_selected()
            except Exception:
                pass

        # الوقت والمدة قبل بناء القائمة — حتى تُحسب حالة القاعات بالوقت الصحيح
        self._sel_start = TIMES[0]
        self._duration  = 2
        if ps.get("start"):
            self._sel_start = to12(clean_to24(ps["start"]))
            if ps.get("end"):
                try:
                    dur = (database._normalize_time(clean_to24(ps["end"]))
                           - database._normalize_time(clean_to24(ps["start"]))) // 60
                    if dur in (1, 2, 3):
                        self._duration = dur
                except Exception:
                    pass

        # القاعة
        if ps.get("hall"):
            hall_obj = next((h for h in database.get_all_halls(active_only=True)
                             if h["name"] == ps["hall"]), None)
            cap = str(hall_obj.get("capacity", "")) if hall_obj else ""
            if cap not in ("أكثر من 100 طالب", "من 50 إلى 100 طالب", "أقل من 50 طالب"):
                cap = "أكثر من 100 طالب"
            self._prefill_hall = ps["hall"]
            self._on_cap_select(cap)
            self._select_hall_in_combo(ps["hall"])
            self._prefill_hall = None
        else:
            self._load_hall_list()

        self._update_time_grid()
        self._update_dur_btns()
        self._update_timeline()
        self._update_sel_card()
        self._refresh_summary()
        self._preset = {}

    def _select_hall_in_combo(self, hall_name):
        """يختار القاعة في الكومبوبوكس إن وُجدت."""
        self._sel_hall = hall_name
        cb = getattr(self, "_hall_combo", None)
        if cb is None:
            if self.entry_hall_custom is not None:
                self.entry_hall_custom.delete(0, "end")
                self.entry_hall_custom.insert(0, hall_name)
            return
        try:
            for idx, v in enumerate(cb["values"]):
                if str(v).startswith(hall_name):
                    cb.current(idx)
                    return
        except Exception:
            pass

    # ════════════════════════════════════════════
    # ── دوال مساعدة لبناء الـ UI ────────────────
    def _sec_hdr(self, parent, num, title, hint=""):
        f = tk.Frame(parent, bg="#FFFFFF")
        f.pack(fill="x", pady=(4, 10))
        # خط
        tk.Frame(f, bg="#F1F5F9", height=1).pack(fill="x", pady=(0, 8))
        inner = tk.Frame(f, bg="#FFFFFF")
        inner.pack(fill="x")
        # نمرة
        num_lbl = tk.Label(inner, text=num,
                           font=("Segoe UI", 9, "bold"),
                           bg=self.C["sec_num_bg"], fg=self.C["sec_num_fg"],
                           width=2, pady=3,
                           highlightthickness=1,
                           highlightbackground=self.C["sec_num_brd"])
        num_lbl.pack(side="right", padx=(0, 8))
        tk.Label(inner, text=title,
                 font=("Segoe UI", 11, "bold"),
                 bg="#FFFFFF", fg="#0F172A",
                 anchor="e").pack(side="right")
        if hint:
            tk.Label(inner, text=hint,
                     font=("Segoe UI", 8),
                     bg="#FFFFFF", fg="#94A3B8",
                     anchor="w").pack(side="left")

    def _field_lbl(self, parent, text):
        tk.Label(parent, text=text,
                 font=("Segoe UI", 9, "bold"),
                 bg="#FFFFFF", fg="#374151",
                 anchor="e").pack(fill="x", pady=(0, 4))

    def _mk_combo(self, parent, vals, width=None):
        kw = dict(values=vals, font=FONTS["input"],
                  state="readonly", justify="right")
        if width:
            kw["width"] = width
        c = ttk.Combobox(parent, **kw)
        c.pack(fill="x", ipady=7, pady=(0, 4))
        return c

    # ════════════════════════════════════════════
    # ── منطق الأحداث ─────────────────────────────
    def _on_dept(self, event=None):
        dept    = self.combo_dept.get()
        courses = DEPARTMENTS.get(dept, [])
        self.combo_course["values"] = courses
        if courses:
            self.combo_course.current(0)

    def _on_cap_select(self, opt: str):
        """عند اختيار فئة السعة."""
        self._cap_var.set(opt)
        # لو قادم من prefill، نحتفظ باسم القاعة
        prefill_hall = getattr(self, '_prefill_hall', None)
        self._sel_hall = prefill_hall  # None عادةً، أو اسم القاعة لو من prefill
        self.entry_hall_custom = None

        # تحديث ألوان الأزرار
        for o, b in self._cap_btns.items():
            active = (o == opt)
            b.config(bg=COLORS["primary"] if active else self.C["inp_bg"],
                     fg="white" if active else COLORS["text_gray"],
                     highlightbackground=COLORS["primary"] if active else self.C["inp_brd"])

        # مسح المحتوى القديم
        for w in self._hall_content.winfo_children():
            w.destroy()

        # نجيب القاعات من DB
        all_halls = database.get_all_halls(active_only=True)
        busy      = self._get_busy_halls()

        if opt == "أقل من 50 طالب":
            # حقل نص فقط
            tk.Label(self._hall_content,
                     text="أدخل اسم القاعة التي تريدها:",
                     font=("Segoe UI", 9, "bold"),
                     bg="#FFFFFF", fg=COLORS["text_dark"],
                     anchor="e").pack(fill="x", pady=(4, 6))
            f = tk.Frame(self._hall_content, bg=self.C["inp_bg"],
                         highlightthickness=1,
                         highlightbackground=self.C["inp_brd"])
            f.pack(fill="x")
            e = tk.Entry(f, font=FONTS["input"],
                         bg=self.C["inp_bg"], fg=COLORS["text_dark"],
                         relief="flat", justify="right",
                         insertbackground=COLORS["primary"])
            e.pack(fill="x", ipady=10, padx=10)
            e.bind("<KeyRelease>", lambda ev: setattr(self, "_sel_hall",
                                                       e.get().strip() or None))
            e.bind("<FocusIn>",  lambda ev: f.config(highlightbackground=COLORS["primary"]))
            e.bind("<FocusOut>", lambda ev: f.config(highlightbackground=self.C["inp_brd"]))
            self.entry_hall_custom = e

        else:
            # نفلتر القاعات بالسعة
            halls = [h for h in all_halls if str(h.get("capacity","")) == opt]

            if not halls:
                tk.Label(self._hall_content,
                         text="لا توجد قاعات في هذه الفئة",
                         font=FONTS["small"], bg="#FFFFFF",
                         fg=COLORS["text_gray"]).pack(pady=12)
            else:
                # Combobox بسيط يعمل 100%
                hall_names  = [h["name"] for h in halls]
                hall_status = {}
                for h in halls:
                    n = h["name"]
                    hall_status[n] = "مشغولة" if n in busy else "متاحة"

                # نبني display list بالحالة
                display = []
                for n in hall_names:
                    s = hall_status[n]
                    display.append(f"{n}  —  {s}")

                lbl = tk.Label(self._hall_content,
                               text="اختر القاعة:",
                               font=("Segoe UI", 9, "bold"),
                               bg="#FFFFFF", fg=COLORS["text_dark"],
                               anchor="e")
                lbl.pack(fill="x", pady=(0, 4))

                cb_var = tk.StringVar()
                cb = ttk.Combobox(self._hall_content,
                                  textvariable=cb_var,
                                  values=display,
                                  font=("Segoe UI", 11),
                                  state="readonly",
                                  justify="right")
                cb.pack(fill="x", ipady=6)

                # نحدد القاعة المختارة لو موجودة
                if self._sel_hall and self._sel_hall in hall_names:
                    idx = hall_names.index(self._sel_hall)
                    cb.current(idx)

                def on_select(e):
                    idx = cb.current()
                    if idx < 0:
                        return
                    name = hall_names[idx]
                    # القاعة تُختار دائماً. "مشغولة" تعني مشغولة في الوقت
                    # المعروض حالياً فقط، لا طوال اليوم — والنسخة السابقة
                    # كانت تُلغي الاختيار وتكتب رسالة مكان اسم القاعة،
                    # فيتعذّر على المستخدم الوصول لأوقاتها الفاضية أصلاً.
                    self._sel_hall = name
                    self._last_hall_choice = name
                    self.entry_hall_custom = None
                    self._update_time_grid()
                    self._update_timeline()

                    if hall_status.get(name) == "مشغولة":
                        free = self._first_free_time(name)
                        if free:
                            self._sel_start = free
                            self._update_time_grid()
                            self._update_timeline()
                            self._set_status(
                                f"ℹ {name} محجوزة في الوقت السابق — "
                                f"نقلناك لأول وقت متاح فيها: {free}",
                                error=False)
                        else:
                            self._set_status(
                                f"⚠ {name} لا يوجد فيها وقت متاح في هذا اليوم "
                                f"— جرّب تاريخاً آخر", error=True)
                    else:
                        self._set_status("")
                    self._refresh_summary()

                cb.bind("<<ComboboxSelected>>", on_select)
                self._hall_combo = cb

            # حقل يدوي اختياري لـ 50-100
            if opt == "من 50 إلى 100 طالب":
                tk.Label(self._hall_content,
                         text="— أو أدخل اسم القاعة يدوياً —",
                         font=("Segoe UI", 9),
                         bg="#FFFFFF", fg="#94A3B8",
                         anchor="center").pack(fill="x", pady=(8, 4))
                mf = tk.Frame(self._hall_content, bg=self.C["inp_bg"],
                              highlightthickness=1,
                              highlightbackground=self.C["inp_brd"])
                mf.pack(fill="x")
                me = tk.Entry(mf, font=FONTS["input"],
                              bg=self.C["inp_bg"], fg=COLORS["text_dark"],
                              relief="flat", justify="right",
                              insertbackground=COLORS["primary"])
                me.pack(fill="x", ipady=8, padx=10)
                me.bind("<KeyRelease>", lambda ev: setattr(self, "_sel_hall",
                                                            me.get().strip() or None))
                me.bind("<FocusIn>",  lambda ev: mf.config(highlightbackground=COLORS["primary"]))
                me.bind("<FocusOut>", lambda ev: mf.config(highlightbackground=self.C["inp_brd"]))
                self.entry_hall_custom = me

        self._refresh_summary()

    def _build_hall_list(self, parent, cap_opt, with_manual=False):
        """متوافق — يستدعي _on_cap_select."""
        pass

    def _build_manual_only(self, parent):
        """متوافق — يستدعي _on_cap_select."""
        pass

    def _load_hall_list(self):
        """يُشغّل خيار السعة الأول افتراضياً."""
        self._sel_hall = None
        self._hall_btns = {}
        # نختار أول خيار تلقائياً
        self._on_cap_select("أكثر من 100 طالب")

    def _filter_halls(self):
        """متوافق — يعيد بناء القائمة."""
        if hasattr(self, '_cap_var') and self._cap_var.get():
            self._on_cap_select(self._cap_var.get())
            return
        if not hasattr(self, '_halls_list_frame'):
            return

        # مسح القديم
        for w in self._halls_list_frame.winfo_children():
            w.destroy()

        halls = self._all_halls_cache or []
        busy  = self._busy_halls_cache or set()

        # فلتر السعة
        cap_filter = getattr(self, '_cap_filter', None)
        cat = cap_filter.get() if cap_filter else "الكل"
        if cat != "الكل":
            halls = [h for h in halls if str(h.get("capacity","")) == cat]

        # فلتر البحث
        q = self._hall_search_var.get().strip().lower() if hasattr(self,'_hall_search_var') else ""
        if q:
            halls = [h for h in halls if q in h["name"].lower()]

        if not halls:
            tk.Label(self._halls_list_frame, text="لا توجد قاعات",
                     font=FONTS["small"], bg="#FFFFFF",
                     fg=COLORS["text_gray"]).pack(pady=20)
            return

        self._hall_btns = {}
        for i, hall in enumerate(halls):
            name    = hall["name"]
            cap     = str(hall.get("capacity",""))
            is_busy = name in busy
            is_sel  = (name == self._sel_hall)

            bg = (self.C["hall_sel_bg"] if is_sel
                  else self.C["hall_busy_bg"] if is_busy
                  else "#FFFFFF")
            brd = (self.C["hall_sel_brd"] if is_sel
                   else self.C["hall_busy_brd"] if is_busy
                   else self.C["inp_brd"])
            brd_w = 2 if is_sel else 1

            row = tk.Frame(self._halls_list_frame, bg=bg,
                           highlightthickness=brd_w,
                           highlightbackground=brd,
                           cursor="arrow" if is_busy else "hand2")
            row.pack(fill="x", padx=2, pady=1)

            # خط فاصل
            if i > 0:
                tk.Frame(self._halls_list_frame.winfo_children()[max(0,i*2-1)],
                         bg="#F0F4F8", height=1).pack(fill="x") if False else None

            # الاسم + السعة
            info = tk.Frame(row, bg=bg)
            info.pack(side="right", padx=12, pady=8, fill="x", expand=True)
            tk.Label(info, text=name, font=("Segoe UI",11,"bold"),
                     bg=bg,
                     fg=self.C["hall_sel_brd"] if is_sel
                        else "#DC2626" if is_busy
                        else "#1E293B",
                     anchor="e").pack(anchor="e")
            if cap:
                tk.Label(info, text=cap, font=("Segoe UI",9),
                         bg=bg, fg="#64748B", anchor="e").pack(anchor="e")

            # badge الحالة
            if is_sel:
                pill_bg, pill_fg, pill_txt = self.C["hall_sel_bg"], self.C["hall_sel_brd"], "✓ مختارة"
            elif is_busy:
                pill_bg, pill_fg, pill_txt = self.C["pill_busy_bg"], self.C["pill_busy_fg"], "مشغولة"
            else:
                pill_bg, pill_fg, pill_txt = self.C["pill_free"], self.C["pill_free_fg"], "متاحة"

            badge = tk.Label(row, text=pill_txt,
                             font=("Segoe UI",9,"bold"),
                             bg=pill_bg, fg=pill_fg,
                             padx=10, pady=3)
            badge.pack(side="left", padx=12)

            if not is_busy:
                self._hall_btns[name] = row
                def _click(hn=name):
                    self._sel_hall = hn
                    self._filter_halls()
                    self._refresh_summary()
                    self._update_conflict_check()
                for w in [row, info, badge]:
                    w.bind("<Button-1>", lambda e, f=_click: f())

        # اختيار أول متاحة تلقائياً لو ما في مختار
        if not self._sel_hall:
            first = next((h["name"] for h in halls if h["name"] not in busy), None)
            if first:
                self._sel_hall = first
                self._filter_halls()
                return

        # تحديث بطاقة التأكيد
        self._update_sel_card()

    def _update_sel_card(self):
        """يحدث بطاقة القاعة المختارة."""
        if not hasattr(self, '_sel_card_frame'):
            return
        for w in self._sel_card_frame.winfo_children():
            w.destroy()
        if not self._sel_hall:
            return

        card = tk.Frame(self._sel_card_frame,
                        bg=self.C["hall_sel_bg"],
                        highlightthickness=1,
                        highlightbackground=self.C["hall_sel_brd"])
        card.pack(fill="x")

        tk.Label(card, text=self._sel_hall,
                 font=("Segoe UI",12,"bold"),
                 bg=self.C["hall_sel_bg"],
                 fg=self.C["hall_sel_brd"]).pack(side="right", padx=14, pady=8)
        tk.Label(card, text="✅ مختارة",
                 font=("Segoe UI",10,"bold"),
                 bg=self.C["hall_sel_bg"],
                 fg=self.C["hall_sel_brd"]).pack(side="left", padx=14)

    def _update_conflict_check(self):
        """يتحقق من التعارض بعد اختيار القاعة."""
        if hasattr(self, '_refresh_conflict'):
            self._refresh_conflict()

    def _select_hall(self, hall_name):
        self._sel_hall = hall_name
        self._filter_halls()
        self._update_timeline()
        self._refresh_summary()

    def _get_halls_by_category(self, cat: str) -> list:
        """يجلب القاعات من قاعدة البيانات مصنفة حسب السعة."""
        all_halls = database.get_all_halls(active_only=True)
        if cat == "أكثر من 100 طالب":
            return [h["name"] for h in all_halls
                    if str(h.get("capacity","")) == "أكثر من 100 طالب"
                    or (str(h.get("capacity","")).isdigit() and int(h["capacity"]) > 100)]
        elif cat == "من 50 إلى 100 طالب":
            return [h["name"] for h in all_halls
                    if str(h.get("capacity","")) == "من 50 إلى 100 طالب"
                    or (str(h.get("capacity","")).isdigit() and 50 <= int(h["capacity"]) <= 100)]
        elif cat == "أقل من 50 طالب":
            return [h["name"] for h in all_halls
                    if str(h.get("capacity","")) == "أقل من 50 طالب"
                    or (str(h.get("capacity","")).isdigit() and int(h["capacity"]) < 50)]
        else:
            return [h["name"] for h in all_halls]

    def _first_free_time(self, hall_name):
        """
        أول وقت بداية متاح في هذه القاعة (غير محجوز، غير ماضٍ،
        ولا تتجاوز مدته نهاية الدوام). يُعيد صيغة 12 ساعة أو None.
        """
        keep = self._sel_hall
        self._sel_hall = hall_name
        try:
            busy = self._get_busy_times()
        finally:
            self._sel_hall = keep
        for t24 in TIMES_24:
            t12 = to12(t24)
            if t12 in busy:
                continue
            if self._is_past_time(t12):
                continue
            tm = database._normalize_time(t24)
            if tm is None or tm + self._duration * 60 > WORK_END:
                continue
            # نتأكد أن كامل المدة فاضية لا وقت البداية فقط
            if any(to12(x) in busy for x in TIMES_24
                   if tm <= database._normalize_time(x) < tm + self._duration * 60):
                continue
            return t12
        return None

    def _students_count(self):
        """عدد الطلاب المُدخل أو 0."""
        try:
            v = int(str(self.entry_students.get()).strip())
            return v if v > 0 else 0
        except Exception:
            return 0

    def _on_students_change(self, event=None):
        """
        يقترح فئة السعة المناسبة ويحذّر إن كانت القاعة المختارة أصغر
        من عدد الطلاب.
        """
        n = self._students_count()
        if not n:
            self._stu_hint.config(text="اتركه فارغاً إن لم يكن معروفاً", fg="#94A3B8")
            return
        need = database._normalize_capacity(n)
        if self._sel_hall:
            hall = next((h for h in database.get_all_halls(active_only=True)
                         if h["name"] == self._sel_hall), None)
            cur = str(hall.get("capacity", "")) if hall else ""
            order = ["أقل من 50 طالب", "من 50 إلى 100 طالب", "أكثر من 100 طالب"]
            if cur in order and need in order and order.index(cur) < order.index(need):
                self._stu_hint.config(
                    text=f"⚠ {self._sel_hall} فئتها ({cur}) — تحتاج {need}",
                    fg=COLORS["error"])
                return
        self._stu_hint.config(text=f"الفئة المناسبة: {need}", fg=COLORS["success"])

    def _refresh_hall_availability(self):
        """
        يعيد حساب حالة (متاحة/مشغولة) لكل قاعة بعد تغيّر الوقت أو المدة
        أو التاريخ. بدون هذا تبقى التسميات معتمدة على الوقت الذي بُنيت
        عنده القائمة، فتظهر قاعة "متاحة" وهي مشغولة في الوقت الجديد.
        """
        cb = getattr(self, "_hall_combo", None)
        if cb is None or not self._cap_var.get():
            return
        # نتذكّر آخر قاعة اختارها المستخدم حتى نستعيدها تلقائياً
        # إذا عاد الوقت الجديد وأصبحت متاحة مرة أخرى.
        if self._sel_hall:
            self._last_hall_choice = self._sel_hall
        keep = self._sel_hall or getattr(self, "_last_hall_choice", None)
        try:
            busy  = self._get_busy_halls()
            halls = [h for h in database.get_all_halls(active_only=True)
                     if str(h.get("capacity", "")) == self._cap_var.get()]
            names = [h["name"] for h in halls]
            cb["values"] = [f"{n}  —  {'مشغولة' if n in busy else 'متاحة'}"
                            for n in names]
            self._hall_names_cache  = names
            self._hall_busy_cache   = busy
            if keep in names:
                cb.current(names.index(keep))
                # نُبقي القاعة مختارة في كل الأحوال ونكتفي بالتنبيه؛
                # الحفظ نفسه محميّ بفحص التعارض في طبقة قاعدة البيانات.
                self._sel_hall = keep
                if keep in busy:
                    self._set_status(
                        f"⚠ {keep} محجوزة في هذا الوقت — اختر وقتاً غير مشطوب",
                        error=True)
                else:
                    self._set_status("")
        except Exception:
            pass

    def _get_busy_halls(self) -> set:
        """يُعيد set بأسماء القاعات المشغولة في الوقت المختار."""
        try:
            if not self._sel_start:
                return set()

            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            date_str  = f"{y}-{m:02d}-{d:02d}"

            start24   = clean_to24(self._sel_start)
            start_min = database._to_minutes(start24)
            end_min   = start_min + self._duration * 60

            exams = database.get_exams_full(date_from=date_str, date_to=date_str)
            busy  = set()

            for e in exams:
                if e.get("status") == "cancelled":
                    continue
                # نظّف الوقت من unicode قبل الحساب
                raw_s = str(e.get("start_time","00:00")).replace("‪","").replace("‬","").strip()
                raw_e = str(e.get("end_time","00:00")).replace("‪","").replace("‬","").strip()
                es = database._to_minutes(clean_to24(raw_s) if ("AM" in raw_s or "PM" in raw_s) else raw_s)
                ee = database._to_minutes(clean_to24(raw_e) if ("AM" in raw_e or "PM" in raw_e) else raw_e)
                if ee == 0:
                    continue  # وقت نهاية غلط — تجاهل
                if start_min < ee and end_min > es:
                    hall_name = e.get("hall_name","")
                    if hall_name:
                        busy.add(hall_name)

            return busy
        except Exception:
            return set()

    def _on_date_change(self, event=None):
        try:
            y = int(self.combo_year.get())
        except Exception:
            y = datetime.now().year
        m     = MONTHS.get(self.combo_month.get(), 1)
        today = datetime.now().date()
        days_count = calendar.monthrange(y, m)[1]
        available  = [str(d) for d in range(1, days_count + 1)
                      if datetime(y, m, d).date() >= today]
        if not available:
            available = [str(days_count)]
        self.combo_day["values"] = available

        # نحتفظ بالقيمة الحالية لو كانت ضمن الأيام المتاحة
        # (النسخة السابقة كانت دائماً تُعيد للأول فيضيع اليوم
        # الذي عيّنه preset أو المستخدم)
        cur = self.combo_day.get()
        if cur in available:
            self.combo_day.set(cur)
        else:
            self.combo_day.current(0)
        self._on_day_selected()

    def _on_day_selected(self, event=None):
        try:
            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            day_name = ARABIC_DAYS.get(datetime(y, m, d).strftime("%A"), "")
            self.lbl_day_ar.config(text=day_name)
            self.lbl_day_date.config(text=f"{d:02d}/{m:02d}")
        except Exception:
            self.lbl_day_ar.config(text="---")
        self._refresh_hall_availability()
        self._refresh_summary()
        self._update_timeline()

    def _update_time_grid(self):
        """يلوّن أزرار الوقت حسب البداية والمدة."""
        if not self._sel_start:
            return
        try:
            start_mins = database._to_minutes(clean_to24(self._sel_start))
            end_mins   = start_mins + self._duration * 60
        except Exception:
            return

        busy_times = self._get_busy_times()

        for t, widgets in self._time_btns.items():
            try:
                t_mins = database._to_minutes(clean_to24(t))
            except Exception:
                continue

            is_sel   = (t == self._sel_start)
            in_range = (start_mins < t_mins < end_mins)
            is_busy  = t in busy_times
            is_past  = self._is_past_time(t)

            if is_past:
                # وقت مضى — رمادي باهت وغير قابل للاختيار
                widgets["frame"].config(bg="#F1F5F9", highlightbackground="#CBD5E1")
                widgets["label"].config(bg="#F1F5F9", fg="#94A3B8")
                continue

            if is_busy:
                bg, fg, brd = self.C["t_busy_bg"], self.C["t_busy_fg"], self.C["t_busy_brd"]
            elif is_sel:
                bg, fg, brd = self.C["t_sel_bg"], self.C["t_sel_fg"], self.C["t_sel_bg"]
            elif in_range:
                bg, fg, brd = self.C["t_range_bg"], self.C["t_range_fg"], self.C["t_range_brd"]
            else:
                bg, fg, brd = self.C["t_idle_bg"], self.C["t_idle_fg"], self.C["t_idle_brd"]

            widgets["frame"].config(bg=bg, highlightbackground=brd)
            widgets["label"].config(bg=bg, fg=fg)

    def _is_past_time(self, t):
        """هل هذا الوقت مضى بالنسبة للتاريخ المختار؟"""
        try:
            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            return database.is_past_slot(f"{y}-{m:02d}-{d:02d}", clean_to24(t))
        except Exception:
            return False

    def _get_busy_times(self):
        """أوقات مشغولة للقاعة في التاريخ المحدد."""
        try:
            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            date_str = f"{y}-{m:02d}-{d:02d}"
            if not self._sel_hall:
                return set()
            halls  = database.get_all_halls()
            hall_id = next((h["id"] for h in halls
                            if h["name"] == self._sel_hall), None)
            if not hall_id:
                return set()
            exams = database.get_exams_full(date_from=date_str, date_to=date_str)
            busy  = set()
            for e in exams:
                if e["hall_name"] != self._sel_hall or e["status"] == "cancelled":
                    continue
                sh = database._to_minutes(e["start_time"])
                eh = database._to_minutes(e["end_time"])
                for t in TIMES_24:
                    tm = database._to_minutes(t)
                    if sh <= tm < eh:
                        busy.add(to12(t))  # نضيف نسخة 12 ساعة
            return busy
        except Exception:
            return set()

    def _update_dur_btns(self):
        for hrs, w in self._dur_btns.items():
            is_sel = (hrs == self._duration)
            w["frame"].config(bg=self.C["dur_sel_bg"] if is_sel else self.C["dur_idle_bg"])
            w["label"].config(bg=self.C["dur_sel_bg"] if is_sel else self.C["dur_idle_bg"],
                              fg=self.C["dur_sel_fg"] if is_sel else self.C["dur_idle_fg"])

    def _update_timeline(self):
        """رسم Timeline حالة القاعة المختارة لليوم."""
        for w in self._tl_bars.winfo_children():
            w.destroy()
        for w in self._tl_legend.winfo_children():
            w.destroy()

        if not self._sel_hall:
            tk.Label(self._tl_bars, text="اختر قاعة لعرض جدولها",
                     font=("Segoe UI", 9),
                     bg="#F8FAFC", fg="#94A3B8").pack()
            return

        try:
            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            date_str = f"{y}-{m:02d}-{d:02d}"
        except Exception:
            return

        exams = database.get_exams_full(date_from=date_str, date_to=date_str)
        hall_exams = [e for e in exams
                      if e["hall_name"] == self._sel_hall
                      and e["status"] != "cancelled"]

        # بناء قطع الـ timeline من 8 إلى 17
        start_day = 8 * 60
        end_day   = 17 * 60
        total     = end_day - start_day

        # الفترة المحددة الحالية
        sel_start_mins, sel_end_mins = None, None
        if self._sel_start:
            try:
                sel_s = to24(self._sel_start) if self._sel_start and ' ' in self._sel_start else (self._sel_start or "08:00")
                sel_start_mins = database._to_minutes(sel_s)
                sel_end_mins   = sel_start_mins + self._duration * 60
            except Exception:
                pass

        # أنشئ شرائح
        segments = []
        cursor = start_day
        events = sorted([(database._to_minutes(e.get("start_time","00:00")),
                          database._to_minutes(e.get("end_time","00:00")),
                          e.get("doctor_name","")) for e in hall_exams])

        for sh, eh, doc in events:
            sh = max(sh, start_day)
            eh = min(eh, end_day)
            if cursor < sh:
                segments.append(("free", cursor, sh, ""))
            segments.append(("busy", sh, eh, doc))
            cursor = max(cursor, eh)
        if cursor < end_day:
            segments.append(("free", cursor, end_day, ""))

        track = tk.Frame(self._tl_bars, bg="#E2E8F0", height=24)
        track.pack(fill="x")
        track.pack_propagate(False)

        for seg_type, s, e, doc in segments:
            pct = max((e - s) / total, 0.02)
            if seg_type == "busy":
                bg = self.C["tl_busy"]
                fg = "#DC2626"
                txt = f"{s//60:02d}–{e//60:02d}" if e - s > 30 else ""
            else:
                # فحص هل تتداخل مع الفترة المحددة
                if sel_start_mins is not None and sel_end_mins is not None:
                    overlap = (s < sel_end_mins and e > sel_start_mins)
                else:
                    overlap = False
                if overlap:
                    bg = self.C["tl_sel"]
                    fg = "#FFFFFF"
                    txt = "حجزك"
                else:
                    bg = self.C["tl_free"]
                    fg = "#94A3B8"
                    txt = "متاح" if e - s > 45 else ""

            seg_f = tk.Frame(track, bg=bg)
            seg_f.place(relx=(s - start_day)/total, rely=0,
                        relwidth=pct, relheight=1)
            if txt:
                tk.Label(seg_f, text=txt,
                         font=("Segoe UI", 7, "bold"),
                         bg=bg, fg=fg, anchor="center").place(
                             relx=0.5, rely=0.5, anchor="center")

        # legend
        for color, lbl in [
            (self.C["tl_busy"], "مشغول"),
            (self.C["tl_sel"],  "حجزك"),
            (self.C["tl_free"], "متاح"),
        ]:
            row = tk.Frame(self._tl_legend, bg="#F8FAFC")
            row.pack(side="right", padx=(0, 10))
            tk.Frame(row, bg=color, width=10, height=10,
                     highlightthickness=1,
                     highlightbackground="#E2E8F0").pack(side="right", padx=(0, 3))
            tk.Label(row, text=lbl, font=("Segoe UI", 8),
                     bg="#F8FAFC", fg="#64748B").pack(side="right")

    # ════════════════════════════════════════════
    def _refresh_summary(self):
        """تحديث ملخص الحجز في الـ sidebar."""
        try:
            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            date_str = f"{y}-{m:02d}-{d:02d}"
            day_ar   = ARABIC_DAYS.get(datetime(y, m, d).strftime("%A"), "")
            ar_months = list(MONTHS.keys())
            mon_ar    = ar_months[m-1] if 1 <= m <= 12 else ""
            date_disp = f"{day_ar}، {d} {mon_ar} {y}"
        except Exception:
            date_disp = "—"

        course = getattr(self, "combo_course", None)
        course_val = course.get() if course else "—"
        doctor_val = self.user_data.get("full_name", "—")

        if self._sel_start and self._duration:
            try:
                start24  = clean_to24(self._sel_start)
                sm       = database._to_minutes(start24)
                em       = sm + self._duration * 60
                end24    = f"{em//60:02d}:{em%60:02d}"
                dur_txt  = {1:"ساعة",2:"ساعتان",3:"3 ساعات"}.get(
                    self._duration, f"{self._duration}س")
                time_val = f"{to12(start24)} — {to12(end24)}  ({dur_txt})"
            except Exception:
                time_val = "—"
        else:
            time_val = "—"

        # فحص تعارض
        status_val = "—"
        if self._sel_hall and self._sel_start and self._sel_start != "—":
            try:
                y2 = int(self.combo_year.get())
                m2 = MONTHS.get(self.combo_month.get(), 1)
                d2 = int(self.combo_day.get())
                date2 = f"{y2}-{m2:02d}-{d2:02d}"
                halls = database.get_all_halls()
                hid   = next((h["id"] for h in halls
                              if h["name"] == self._sel_hall), None)
                start24b = clean_to24(self._sel_start)
                sm2      = database._to_minutes(start24b)
                em2      = sm2 + self._duration * 60
                end_s    = f"{em2//60:02d}:{em2%60:02d}"
                if database.is_past_slot(date2, start24b):
                    status_val, fg_status = "⛔ وقت مضى", "#F87171"
                elif database.check_conflict(hid, date2, start24b, end_s):
                    status_val, fg_status = "⚠ القاعة محجوزة!", "#F87171"
                else:
                    doc = self.entry_doctor.get().strip()
                    doc_full = (doc if doc.startswith("د.")
                                else (f"د. {doc}" if doc else ""))
                    busy_h = database.check_doctor_conflict(
                        doc_full, date2, start24b, end_s)
                    if busy_h:
                        status_val = f"⚠ الدكتور مشغول ({busy_h})"
                        fg_status  = "#FBBF24"
                    else:
                        status_val, fg_status = "✓ لا تعارض", "#34D399"
                if "status" in self._summary_vals:
                    self._summary_vals["status"].config(fg=fg_status)
            except Exception:
                status_val = "—"

        vals = {
            "course": course_val or "—",
            "doctor": doctor_val,
            "hall":   self._sel_hall or "—",
            "date":   date_disp,
            "time":   time_val,
            "status": status_val,
        }
        for key, val in vals.items():
            if key in self._summary_vals:
                self._summary_vals[key].config(text=val)

        # تحديث labels الخطوات
        if len(self._step_labels) >= 3:
            self._step_labels[0].config(
                text=f"{course_val} — {doctor_val}" if course_val else "")
            self._step_labels[1].config(
                text=f"{self._sel_hall or '—'} — {date_disp}")
            self._step_labels[2].config(text=time_val)

    # ════════════════════════════════════════════
    def _save(self):
        doctor = self.entry_doctor.get().strip()
        dept   = self.combo_dept.get()
        course = self.combo_course.get()
        notes  = self.text_notes.get("1.0", tk.END).strip()

        # التاريخ
        try:
            y     = int(self.combo_year.get())
            m_num = MONTHS.get(self.combo_month.get(), 1)
            d     = int(self.combo_day.get())
            exam_date = f"{y}-{m_num:02d}-{d:02d}"
        except Exception:
            self._set_status("⚠ تاريخ غير صحيح", error=True)
            return

        # الوقت — نحوّل من 12h إلى 24h أولاً ثم نحسب النهاية
        if not self._sel_start:
            self._set_status("⚠ يرجى اختيار وقت البداية", error=True)
            return
        start_str = clean_to24(self._sel_start)   # '8:00 AM' → '08:00'
        end_mins  = database._to_minutes(start_str) + self._duration * 60
        if end_mins > WORK_END:
            self._set_status(
                f"⚠ الاختبار ينتهي بعد نهاية الدوام ({to12('20:00')}) — قلّل المدة",
                error=True)
            return
        end_str   = f"{end_mins//60:02d}:{end_mins%60:02d}"

        # القاعة
        hall_name = self._sel_hall
        if not hall_name:
            # فحص الإدخال المخصص
            if hasattr(self, "entry_hall_custom"):
                hall_name = self.entry_hall_custom.get().strip()
            if not hall_name:
                self._set_status("⚠ يرجى اختيار قاعة", error=True)
                return

        if not all([dept, course]):
            self._set_status("⚠ يرجى تعبئة القسم والمادة", error=True)
            return

        # فحص العطل
        is_h, hname = database.is_any_holiday(exam_date)
        if is_h:
            self._set_status(f"⚠ لا يمكن الحجز: {hname}", error=True)
            return

        # القاعة والمادة — عبر دوال آمنة لا ترمي StopIteration عند تصادم الكود
        n_students = self._students_count()
        cap_cat = (database._normalize_capacity(n_students) if n_students
                   else (self._cap_var.get() or "أقل من 50 طالب"))

        hall_id = database.get_or_create_hall(hall_name, cap_cat)
        if not hall_id:
            self._set_status("✖ تعذّر تسجيل القاعة — جرّب اسماً آخر", error=True)
            return

        course_id = database.get_or_create_course(course, dept, n_students)
        if not course_id:
            self._set_status("✖ تعذّر تسجيل المادة — جرّب اسماً آخر", error=True)
            return

        if not doctor:
            doctor = self.user_data.get("full_name", "").replace("د.", "").strip()
        doctor_full = doctor if doctor.startswith("د.") else (f"د. {doctor}" if doctor else "")

        result = database.add_exam(
            course_id=course_id, hall_id=hall_id,
            exam_date=exam_date,
            start_time=start_str, end_time=end_str,
            doctor_name=doctor_full, notes=notes,
            created_by_user_id=self.user_data.get("id"))

        # تعارض الدكتور ليس استحالة مادية مثل تعارض القاعة — قد يكون مقصوداً
        # (إشراف على قاعتين، أو الاسم حساب إداري). نسأل بدل أن نمنع.
        if not result["success"] and result.get("code") == "doctor_conflict":
            other = database.doctor_conflict_details(
                doctor_full, exam_date, start_str, end_str)
            det = ""
            if other:
                det = (f"\n\nالاختبار الآخر:\n"
                       f"   المادة : {other.get('course_name','—')}\n"
                       f"   القاعة : {other.get('hall_name','—')}\n"
                       f"   الوقت  : {to12(other.get('start_time',''))}"
                       f" — {to12(other.get('end_time',''))}")
            go = messagebox.askyesno(
                "تنبيه — ازدواج الدكتور",
                f"قاعة {hall_name} متاحة ولا يوجد عليها أي تعارض.\n\n"
                f"لكن «{doctor_full}» مسجَّل على اختبار آخر في نفس الوقت."
                f"{det}\n\n"
                "هل تريد المتابعة وتسجيل الحجز؟",
                icon="warning", parent=self.parent.winfo_toplevel())
            if go:
                result = database.add_exam(
                    course_id=course_id, hall_id=hall_id,
                    exam_date=exam_date,
                    start_time=start_str, end_time=end_str,
                    doctor_name=doctor_full, notes=notes,
                    created_by_user_id=self.user_data.get("id"),
                    allow_doctor_conflict=True)
            else:
                self._set_status(
                    "تم إلغاء الحفظ — غيّر اسم الدكتور أو الوقت", error=True)
                return

        if not result["success"] and result.get("code") == "hall_conflict":
            dur = end_mins - database._to_minutes(start_str)
            slots = database.suggest_free_slots(hall_id, exam_date, dur)
            if slots:
                slots_txt = "  |  ".join(f"{s[0]}–{s[1]}" for s in slots[:3])
                result["error"] += f"\n💡 أوقات متاحة: {slots_txt}"

        if result["success"]:
            self._set_status(
                f"✔ تم الحجز! {course} | {hall_name} | {exam_date}", error=False)
            if self.dashboard:
                self.dashboard.toast(f"تم حجز {course} بنجاح", "success")
                # تحديث صفحة الاستعلام لو كانت مفتوحة في خلفية
                self.parent.after(100, self.dashboard.notify_new_booking)
            exams = database.get_exams_full()
            new_exam = next(
                (e for e in reversed(exams)
                 if e["course_name"] == course and e["exam_date"] == exam_date),
                None)
            if new_exam:
                root = self.parent.winfo_toplevel()
                BookingSlipWindow(root, new_exam)
        else:
            self._set_status(f"✖ {result['error']}", error=True)
            if self.dashboard:
                self.dashboard.toast(result["error"], "error")

    def _set_status(self, msg, error=True):
        if self._status_lbl:
            self._status_lbl.config(
                text=msg,
                fg=COLORS["error"] if error else COLORS["success"])

    def _clear(self):
        self.combo_dept.current(0)
        self._on_dept()
        self._load_hall_list()
        self.combo_month.current(datetime.now().month - 1)
        self._on_date_change()
        self._sel_start = TIMES[0]
        self._duration  = 2
        self._update_time_grid()
        self._update_dur_btns()
        self.text_notes.delete("1.0", tk.END)
        try:
            self.entry_students.delete(0, "end")
            self._on_students_change()
        except Exception:
            pass
        self._set_status("", error=False)
        self._refresh_summary()


class MyExamsPage:
    """
    صفحة حجوزاتي الاحترافية:
    - بطاقة الدكتور + KPI strip في الأعلى
    - فلاتر سريعة + منتقي شهر Dropdown
    - بطاقات بدل جدول — كل حجز بطاقة مستقلة
    - Countdown ذكي + شريط تقدم + الملاحظات مرئية
    - أزرار الإجراءات على كل بطاقة مباشرة
    """

    # ── ألوان ──────────────────────────────────────
    C = {
        "page_bg":      "#F0F4F8",
        "card_bg":      "#FFFFFF",
        "card_brd":     "#E2E8F0",
        "hdr_bg":       "#1E293B",
        "acc_upcoming": "#1D4ED8",
        "acc_today":    "#059669",
        "acc_soon":     "#F59E0B",
        "acc_done":     "#CBD5E1",
        "acc_cancel":   "#EF4444",
        "pill_up_bg":   "#DBEAFE",
        "pill_up_fg":   "#1E40AF",
        "pill_today_bg":"#D1FAE5",
        "pill_today_fg":"#065F46",
        "pill_soon_bg": "#FEF3C7",
        "pill_soon_fg": "#92400E",
        "pill_done_bg": "#F1F5F9",
        "pill_done_fg": "#475569",
        "pill_cancel_bg":"#FEE2E2",
        "pill_cancel_fg":"#991B1B",
        "dept_bg":      "#EFF6FF",
        "dept_fg":      "#1D4ED8",
        "notes_bg":     "#FFFBEB",
        "notes_brd":    "#FEF3C7",
        "notes_fg":     "#78350F",
        "btn_slip_bg":  "#1D4ED8",
        "btn_edit_bg":  "#D97706",
        "btn_del_bg":   "#DC2626",
        "btn_print_bg": "#059669",
        "countdown_bg": "#FEF3C7",
        "countdown_fg": "#92400E",
        "filter_act":   "#1D4ED8",
        "filter_idle":  "#F8FAFC",
        "filter_idle_fg":"#475569",
        "week_bg":      "#FEF3C7",
        "week_fg":      "#92400E",
    }

    AR_MONTHS = {
        "01":"يناير","02":"فبراير","03":"مارس","04":"أبريل",
        "05":"مايو","06":"يونيو","07":"يوليو","08":"أغسطس",
        "09":"سبتمبر","10":"أكتوبر","11":"نوفمبر","12":"ديسمبر",
    }

    def __init__(self, parent, user_data, dashboard=None):
        self.parent      = parent
        self.user_data   = user_data
        self.dashboard   = dashboard
        self.active_filter  = "all"
        self.active_month   = None   # "YYYY-MM" أو None
        self._month_popup   = None   # نافذة منتقي الشهر
        self._card_frames   = []     # مراجع البطاقات للتحديث
        self._build()
        self._load()

    # ════════════════════════════════════════════
    def _build(self):
        # ── هيدر الصفحة ──────────────────────────
        hdr = make_page_header(self.parent, "⭐  حجوزاتي")
        tk.Button(hdr, text="🔄  تحديث", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white", relief="flat",
                  cursor="hand2", padx=12, pady=6,
                  command=self._load).pack(side="left", padx=20, pady=15)

        # ── Scrollable body ───────────────────────
        outer = tk.Frame(self.parent, bg=self.C["page_bg"])
        outer.pack(fill="both", expand=True)

        cv  = tk.Canvas(outer, bg=self.C["page_bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)

        self.body = tk.Frame(cv, bg=self.C["page_bg"])
        wid = cv.create_window((0,0), window=self.body, anchor="nw")

        def _cfg(e):
            cv.configure(scrollregion=cv.bbox("all"))
            cv.itemconfig(wid, width=cv.winfo_width())
        self.body.bind("<Configure>", _cfg)
        cv.bind("<Configure>", lambda e: cv.itemconfig(wid, width=e.width))
        cv.bind_all("<MouseWheel>",
                    lambda e: cv.yview_scroll(int(-1*(e.delta/120)), "units"))

    # ════════════════════════════════════════════
    def _load(self):
        for w in self.body.winfo_children():
            w.destroy()
        self._card_frames = []

        uid   = self.user_data.get("id")
        now   = datetime.now()
        today = now.date()
        all_exams = database.get_my_exams(uid)

        # ─ إحصاءات ───────────────────────────────
        today_str = today.strftime("%Y-%m-%d")
        week_end  = (today + timedelta(days=7)).strftime("%Y-%m-%d")

        total    = len(all_exams)
        upcoming = sum(1 for e in all_exams
                       if e["status"]=="scheduled"
                       and e["exam_date"] >= today_str)
        this_week = sum(1 for e in all_exams
                        if e["status"]=="scheduled"
                        and today_str <= e["exam_date"] <= week_end)
        done     = sum(1 for e in all_exams
                       if e["status"]=="completed"
                       or (e["exam_date"] < today_str
                           and e["status"]!="cancelled"))

        PAD = 16

        # ─ ① بطاقة الدكتور ───────────────────────
        self._build_doctor_card(PAD, total, upcoming, this_week, done)

        # ─ ② شريط الفلاتر + منتقي الشهر ──────────
        self._build_filter_bar(PAD, all_exams, total, upcoming, this_week, done)

        # ─ ③ تطبيق الفلتر ────────────────────────
        exams = self._apply_filters(all_exams, today_str, week_end)

        # ─ ④ بطاقات الحجوزات ─────────────────────
        self._build_cards(exams, now, today, today_str, week_end, PAD)

    # ════════════════════════════════════════════
    def _build_doctor_card(self, pad, total, upcoming, this_week, done):
        card = tk.Frame(self.body, bg=self.C["card_bg"],
                        highlightthickness=1,
                        highlightbackground=self.C["card_brd"])
        card.pack(fill="x", padx=pad, pady=(14, 8))

        inner = tk.Frame(card, bg=self.C["card_bg"])
        inner.pack(fill="x", padx=18, pady=14)

        # يمين: avatar + اسم
        right_f = tk.Frame(inner, bg=self.C["card_bg"])
        right_f.pack(side="right", anchor="center")

        full_name = self.user_data.get("full_name", "م")
        initials  = full_name[:1]
        role_txt  = "مدير النظام" if self.user_data.get("role")=="admin" else "عضو هيئة تدريس"

        av = tk.Label(right_f, text=initials,
                      font=("Segoe UI", 18, "bold"),
                      bg="#1E40AF", fg="#FFFFFF",
                      width=2, height=1)
        av.pack(side="right")
        # نجعله دائري بـ borderwidth
        av.config(relief="flat", pady=8)

        name_f = tk.Frame(right_f, bg=self.C["card_bg"])
        name_f.pack(side="right", padx=(0, 12), anchor="center")
        tk.Label(name_f, text=full_name,
                 font=("Segoe UI", 14, "bold"),
                 bg=self.C["card_bg"], fg="#0F172A",
                 anchor="e").pack(fill="x")
        tk.Label(name_f, text=role_txt,
                 font=("Segoe UI", 9),
                 bg=self.C["card_bg"], fg="#64748B",
                 anchor="e").pack(fill="x")

        # يسار: KPIs
        kpi_f = tk.Frame(inner, bg=self.C["card_bg"])
        kpi_f.pack(side="left", fill="x", expand=True)

        kpis = [
            (str(total),     "إجمالي الحجوزات", "#1D4ED8", "#EFF6FF"),
            (str(upcoming),  "قادمة",            "#059669", "#F0FFF4"),
            (str(this_week), "هذا الأسبوع",      "#D97706", "#FFFBEB"),
            (str(done),      "منتهية",           "#64748B", "#F1F5F9"),
        ]
        for val, lbl, fg, bg in kpis:
            kf = tk.Frame(kpi_f, bg=bg,
                          highlightthickness=1,
                          highlightbackground=self.C["card_brd"])
            kf.pack(side="left", expand=True, fill="x",
                    padx=(0, 8), ipadx=12, ipady=8)
            tk.Label(kf, text=val,
                     font=("Segoe UI", 20, "bold"),
                     bg=bg, fg=fg).pack()
            tk.Label(kf, text=lbl,
                     font=("Segoe UI", 9),
                     bg=bg, fg="#64748B").pack(pady=(0,2))

    # ════════════════════════════════════════════
    def _build_filter_bar(self, pad, all_exams, total, upcoming, this_week, done):
        bar = tk.Frame(self.body, bg=self.C["card_bg"],
                       highlightthickness=1,
                       highlightbackground=self.C["card_brd"])
        bar.pack(fill="x", padx=pad, pady=(0, 8))

        inner = tk.Frame(bar, bg=self.C["card_bg"])
        inner.pack(fill="x", padx=14, pady=10)

        # يمين: فلاتر
        tk.Label(inner, text="عرض:",
                 font=("Segoe UI", 9, "bold"),
                 bg=self.C["card_bg"], fg="#374151").pack(side="right", padx=(0, 8))

        self.filter_btns = {}
        filters = [
            ("all",      f"الكل ({total})"),
            ("upcoming", f"القادمة ({upcoming})"),
            ("week",     f"هذا الأسبوع ({this_week})"),
            ("done",     f"المنتهية ({done})"),
        ]
        for fid, lbl in filters:
            is_act = (fid == self.active_filter)
            is_week = (fid == "week")
            bg = (self.C["filter_act"] if is_act
                  else (self.C["week_bg"] if is_week and not is_act
                        else self.C["filter_idle"]))
            fg = ("white" if is_act
                  else (self.C["week_fg"] if is_week and not is_act
                        else self.C["filter_idle_fg"]))
            btn = tk.Button(inner, text=lbl,
                            font=("Segoe UI", 9, "bold"),
                            bg=bg, fg=fg,
                            relief="flat", cursor="hand2",
                            padx=12, pady=5,
                            command=lambda f=fid: self._apply_filter(f))
            btn.pack(side="right", padx=(0, 6))
            self.filter_btns[fid] = btn

        # فاصل رأسي
        tk.Frame(inner, bg=self.C["card_brd"],
                 width=1).pack(side="right", fill="y", padx=10)

        # يسار: زر منتقي الشهر
        month_lbl = "📅 الشهر"
        if self.active_month:
            num = self.active_month.split("-")[1]
            month_lbl = f"📅 {self.AR_MONTHS.get(num, '')}"

        self._month_btn = tk.Button(inner, text=month_lbl,
                                     font=("Segoe UI", 9, "bold"),
                                     bg=(self.C["dept_bg"] if self.active_month
                                         else self.C["filter_idle"]),
                                     fg=(self.C["dept_fg"] if self.active_month
                                         else self.C["filter_idle_fg"]),
                                     relief="flat", cursor="hand2",
                                     padx=14, pady=5,
                                     command=self._toggle_month_picker)
        self._month_btn.pack(side="left")

        # لو في شهر محدد: زر إلغاء
        if self.active_month:
            tk.Button(inner, text="✕",
                      font=("Segoe UI", 9, "bold"),
                      bg="#FEE2E2", fg="#DC2626",
                      relief="flat", cursor="hand2",
                      padx=8, pady=5,
                      command=self._clear_month).pack(side="left", padx=(4,0))

    # ════════════════════════════════════════════
    def _toggle_month_picker(self):
        """فتح/إغلاق Dropdown منتقي الشهر."""
        if self._month_popup and self._month_popup.winfo_exists():
            self._month_popup.destroy()
            self._month_popup = None
            return

        # نحسب موضع الزر
        btn = self._month_btn
        btn.update_idletasks()
        x = btn.winfo_rootx()
        y = btn.winfo_rooty() + btn.winfo_height() + 2

        popup = tk.Toplevel(self.body)
        popup.overrideredirect(True)
        popup.geometry(f"+{x}+{y}")
        popup.configure(bg=self.C["card_bg"])
        popup.attributes("-topmost", True)
        self._month_popup = popup

        # إطار مع حدود
        frame = tk.Frame(popup, bg=self.C["card_bg"],
                         highlightthickness=1,
                         highlightbackground="#CBD5E1")
        frame.pack()

        tk.Label(frame, text="اختر الشهر",
                 font=("Segoe UI", 9, "bold"),
                 bg=self.C["dept_bg"], fg=self.C["dept_fg"],
                 padx=12, pady=6).pack(fill="x")

        months_grid = tk.Frame(frame, bg=self.C["card_bg"])
        months_grid.pack(padx=6, pady=6)

        now = datetime.now()
        cur_month = now.strftime("%m")

        months = [
            ("01","يناير"),("02","فبراير"),("03","مارس"),
            ("04","أبريل"),("05","مايو"),  ("06","يونيو"),
            ("07","يوليو"),("08","أغسطس"),("09","سبتمبر"),
            ("10","أكتوبر"),("11","نوفمبر"),("12","ديسمبر"),
        ]

        for i, (num, name) in enumerate(months):
            row_n = i // 3
            col_n = i % 3
            sel_month = f"{now.year}-{num}"
            is_sel = (self.active_month == sel_month)
            is_cur = (num == cur_month and not self.active_month)

            bg = (self.C["filter_act"] if is_sel
                  else (self.C["dept_bg"] if is_cur else "#F8FAFC"))
            fg = ("white" if is_sel
                  else (self.C["dept_fg"] if is_cur else "#374151"))

            btn = tk.Button(months_grid, text=name,
                            font=("Segoe UI", 9, "bold"),
                            bg=bg, fg=fg,
                            relief="flat", cursor="hand2",
                            padx=14, pady=7, width=7,
                            command=lambda n=num, nm=name: self._select_month(n, nm))
            btn.grid(row=row_n, column=col_n, padx=3, pady=3)

        # إغلاق عند النقر خارجه
        popup.bind("<FocusOut>", lambda e: popup.destroy())
        popup.focus_set()

    def _select_month(self, month_num, month_name):
        if self._month_popup and self._month_popup.winfo_exists():
            self._month_popup.destroy()
            self._month_popup = None
        year = datetime.now().year
        self.active_month  = f"{year}-{month_num}"
        self.active_filter = "all"
        self._load()

    def _clear_month(self):
        self.active_month = None
        self._load()

    def _apply_filter(self, fid):
        self.active_filter = fid
        self._load()

    # ════════════════════════════════════════════
    def _apply_filters(self, all_exams, today_str, week_end):
        exams = all_exams

        # فلتر الشهر أولاً
        if self.active_month:
            exams = [e for e in exams
                     if e["exam_date"].startswith(self.active_month)]

        # ثم فلتر الحالة
        if self.active_filter == "upcoming":
            exams = [e for e in exams
                     if e["status"]=="scheduled"
                     and e["exam_date"] >= today_str]
        elif self.active_filter == "week":
            exams = [e for e in exams
                     if e["status"]=="scheduled"
                     and today_str <= e["exam_date"] <= week_end]
        elif self.active_filter == "done":
            exams = [e for e in exams
                     if e["status"]=="completed"
                     or (e["exam_date"] < today_str
                         and e["status"]!="cancelled")]

        return exams

    # ════════════════════════════════════════════
    def _build_cards(self, exams, now, today, today_str, week_end, pad):
        if not exams:
            empty = tk.Frame(self.body, bg=self.C["card_bg"],
                             highlightthickness=1,
                             highlightbackground=self.C["card_brd"])
            empty.pack(fill="x", padx=pad, pady=8, ipady=40)
            tk.Label(empty, text="📭",
                     font=("Segoe UI Emoji", 36),
                     bg=self.C["card_bg"], fg="#CBD5E1").pack()
            tk.Label(empty, text="لا يوجد حجوزات في هذا الفلتر",
                     font=("Segoe UI", 12, "bold"),
                     bg=self.C["card_bg"], fg="#94A3B8").pack(pady=(6,2))
            tk.Label(empty, text="جرّب فلتراً مختلفاً أو أضف حجزاً جديداً",
                     font=("Segoe UI", 9),
                     bg=self.C["card_bg"], fg="#CBD5E1").pack()
            return

        nm = now.hour * 60 + now.minute

        for exam in exams:
            self._build_exam_card(exam, now, today, today_str,
                                  week_end, nm, pad)

        # padding سفلي
        tk.Frame(self.body, bg=self.C["page_bg"], height=16).pack()

    # ════════════════════════════════════════════
    def _build_exam_card(self, exam, now, today, today_str, week_end, nm, pad):
        status    = exam["status"]
        exam_date = exam["exam_date"]

        # تحديد نوع البطاقة
        try:
            exam_d = datetime.strptime(exam_date, "%Y-%m-%d").date()
            is_today  = (exam_d == today)
            sh = int(exam["start_time"].split(":")[0])*60 + int(exam["start_time"].split(":")[1])
            eh = int(exam["end_time"].split(":")[0])  *60 + int(exam["end_time"].split(":")[1])
            is_running = (is_today and sh <= nm < eh and status=="scheduled")
            is_past    = (exam_d < today)
        except Exception:
            is_today = is_running = is_past = False
            sh = eh = 0

        is_week = (today_str <= exam_date <= week_end
                   and not is_today and status=="scheduled")

        if status == "cancelled":
            accent, card_type = self.C["acc_cancel"], "cancelled"
        elif is_running:
            accent, card_type = self.C["acc_today"],    "today"
        elif is_past or status == "completed":
            accent, card_type = self.C["acc_done"],     "done"
        elif is_week:
            accent, card_type = self.C["acc_soon"],     "soon"
        else:
            accent, card_type = self.C["acc_upcoming"], "upcoming"

        # ── الإطار الخارجي ─────────────────────────
        outer = tk.Frame(self.body, bg=self.C["page_bg"])
        outer.pack(fill="x", padx=pad, pady=(0, 8))

        card = tk.Frame(outer, bg=self.C["card_bg"],
                        highlightthickness=1,
                        highlightbackground=self.C["card_brd"])
        card.pack(fill="x")

        # ── خط لوني يمين ────────────────────────────
        tk.Frame(card, bg=accent, width=6).pack(side="right", fill="y")

        # ── محتوى البطاقة ───────────────────────────
        content = tk.Frame(card, bg=self.C["card_bg"])
        content.pack(side="right", fill="both", expand=True)

        # الصف الرئيسي
        main_row = tk.Frame(content, bg=self.C["card_bg"])
        main_row.pack(fill="x", padx=16, pady=(12, 0))

        # ── يمين: اسم المادة + القسم + الحالة ─────
        info_f = tk.Frame(main_row, bg=self.C["card_bg"])
        info_f.pack(side="right", fill="x", expand=True)

        tk.Label(info_f, text=exam["course_name"],
                 font=("Segoe UI", 12, "bold"),
                 bg=self.C["card_bg"], fg="#0F172A",
                 anchor="e").pack(fill="x")

        dept = exam.get("department","")
        if dept:
            tk.Label(info_f, text=dept,
                     font=("Segoe UI", 8, "bold"),
                     bg=self.C["dept_bg"], fg=self.C["dept_fg"],
                     padx=6, pady=2, anchor="e").pack(anchor="e", pady=(2,0))

        # pill الحالة
        pill_cfg = {
            "today":    ("● جارٍ الآن",   self.C["pill_today_bg"], self.C["pill_today_fg"]),
            "upcoming": ("◉ قادم",        self.C["pill_up_bg"],    self.C["pill_up_fg"]),
            "soon":     ("⚡ هذا الأسبوع", self.C["pill_soon_bg"],  self.C["pill_soon_fg"]),
            "done":     ("✔ منتهي",       self.C["pill_done_bg"],  self.C["pill_done_fg"]),
            "cancelled":("✖ ملغي",        self.C["pill_cancel_bg"],self.C["pill_cancel_fg"]),
        }
        p_txt, p_bg, p_fg = pill_cfg.get(card_type,
                                          ("—", "#F1F5F9", "#475569"))
        tk.Label(info_f, text=p_txt,
                 font=("Segoe UI", 8, "bold"),
                 bg=p_bg, fg=p_fg,
                 padx=6, pady=2).pack(anchor="e", pady=(4,0))

        # ── وسط: وقت + مدة ─────────────────────────
        time_f = tk.Frame(main_row, bg=self.C["card_bg"])
        time_f.pack(side="right", padx=(0, 24))

        time_str = f"{exam['start_time']} — {exam['end_time']}"
        try:
            dur_mins = eh - sh
            dur_txt  = (f"{dur_mins//60} س {dur_mins%60} د"
                        if dur_mins%60 else f"{dur_mins//60} ساعة"
                        if dur_mins//60 == 1 else f"{dur_mins//60} ساعات")
        except Exception:
            dur_txt = ""

        time_color = "#1D4ED8" if card_type not in ("done","cancelled") else "#94A3B8"
        tk.Label(time_f, text=time_str,
                 font=("Segoe UI", 12, "bold"),
                 bg=self.C["card_bg"], fg=time_color).pack(anchor="center")
        tk.Label(time_f, text=dur_txt,
                 font=("Segoe UI", 8),
                 bg=self.C["card_bg"], fg="#94A3B8").pack(anchor="center")

        # شريط تقدم للجاري الآن
        if is_running:
            pct = max(0, min(100, int((nm - sh) / max(eh-sh,1) * 100)))
            prog_f = tk.Frame(time_f, bg="#E2E8F0",
                              height=4, width=120)
            prog_f.pack(pady=(4,0))
            prog_f.pack_propagate(False)
            tk.Frame(prog_f, bg="#059669",
                     width=int(120*pct/100),
                     height=4).place(x=0, y=0)

        # ── يسار: قاعة + تاريخ + countdown ─────────
        date_f = tk.Frame(main_row, bg=self.C["card_bg"])
        date_f.pack(side="right", padx=(0, 20))

        hall_color = "#1D4ED8" if card_type not in ("done","cancelled") else "#94A3B8"
        tk.Label(date_f, text=exam["hall_name"],
                 font=("Segoe UI", 14, "bold"),
                 bg=self.C["card_bg"], fg=hall_color).pack()

        try:
            day_ar = ARABIC_DAYS.get(
                datetime.strptime(exam_date,"%Y-%m-%d").strftime("%A"),"")
            m_num  = exam_date[5:7]
            d_num  = exam_date[8:10].lstrip("0")
            date_disp = f"{day_ar} {d_num} {self.AR_MONTHS.get(m_num,'')}"
        except Exception:
            date_disp = exam_date

        tk.Label(date_f, text=date_disp,
                 font=("Segoe UI", 9),
                 bg=self.C["card_bg"], fg="#64748B").pack(pady=(2,0))

        # Countdown
        try:
            if card_type == "today" and is_running:
                rem = eh - nm
                cd_txt = f"⏱ ينتهي خلال {rem} دقيقة"
            elif card_type == "today" and not is_running:
                mins_to = sh - nm
                cd_txt = (f"⏰ يبدأ بعد {mins_to} دقيقة"
                          if mins_to > 0 else "")
            elif card_type in ("upcoming","soon"):
                delta = (datetime.strptime(exam_date,"%Y-%m-%d").date() - today).days
                cd_txt = (f"بعد {delta} يوم" if delta > 1
                          else "غداً" if delta==1 else "اليوم")
            else:
                cd_txt = ""
        except Exception:
            cd_txt = ""

        if cd_txt:
            tk.Label(date_f, text=cd_txt,
                     font=("Segoe UI", 8, "bold"),
                     bg=self.C["countdown_bg"],
                     fg=self.C["countdown_fg"],
                     padx=6, pady=2).pack(pady=(4,0))

        # ── أزرار الإجراءات ──────────────────────────
        self._build_card_actions(main_row, exam, card_type)

        # ── الملاحظات (لو موجودة) ────────────────────
        notes = str(exam.get("notes","") or "").strip()
        if notes:
            notes_bar = tk.Frame(content,
                                  bg=self.C["notes_bg"],
                                  highlightthickness=1,
                                  highlightbackground=self.C["notes_brd"])
            notes_bar.pack(fill="x", pady=(8,0))
            notes_inner = tk.Frame(notes_bar, bg=self.C["notes_bg"])
            notes_inner.pack(fill="x", padx=14, pady=6)
            tk.Label(notes_inner, text="📝",
                     font=("Segoe UI Emoji", 11),
                     bg=self.C["notes_bg"]).pack(side="right", padx=(0,6))
            tk.Label(notes_inner, text=notes,
                     font=("Segoe UI", 9),
                     bg=self.C["notes_bg"], fg=self.C["notes_fg"],
                     anchor="e", justify="right").pack(side="right", fill="x", expand=True)

        tk.Frame(content, bg=self.C["page_bg"], height=1).pack(fill="x")

    # ════════════════════════════════════════════
    def _build_card_actions(self, parent, exam, card_type):
        af = tk.Frame(parent, bg=self.C["card_bg"])
        af.pack(side="left", padx=(0,8))

        eid = exam["id"]

        # زر الإشعار — دائماً
        self._action_btn(af, "🖨 إشعار", "#1D4ED8", "#DBEAFE",
                         lambda e=exam: self._open_slip(e))

        # تعديل وحذف — فقط لو مو منتهي وملغي
        if card_type not in ("done","cancelled"):
            self._action_btn(af, "✏ تعديل", "#D97706", "#FFFBEB",
                             lambda e=exam: self._edit_exam(e))
            self._action_btn(af, "🗑 حذف", "#DC2626", "#FEE2E2",
                             lambda e=exam: self._delete_exam(e))

    def _action_btn(self, parent, text, fg, bg, cmd):
        btn = tk.Button(parent, text=text,
                        font=("Segoe UI", 8, "bold"),
                        bg=bg, fg=fg,
                        relief="flat", cursor="hand2",
                        padx=10, pady=5,
                        command=cmd)
        btn.pack(pady=3)
        btn.bind("<Enter>", lambda e, b=btn, c=fg: b.config(bg=c, fg="white"))
        btn.bind("<Leave>", lambda e, b=btn, c=bg, fc=fg: b.config(bg=c, fg=fc))

    # ════════════════════════════════════════════
    def _open_slip(self, exam):
        root = self.parent.winfo_toplevel()
        BookingSlipWindow(root, exam)

    def _edit_exam(self, exam):
        EditWindow(self.parent, dict(exam), self._load,
                   self.dashboard, self.user_data)

    def _delete_exam(self, exam):
        eid = exam["id"]
        if not messagebox.askyesno("تأكيد الحذف",
                                    f"حذف الحجز رقم {eid} نهائياً؟"):
            return
        result = database.delete_exam(
            eid,
            requesting_user_id=self.user_data.get("id"),
            requesting_role=self.user_data.get("role","staff"))
        if result["success"]:
            self._load()
            if self.dashboard:
                self.dashboard.toast("تم حذف الحجز","info")
        else:
            messagebox.showerror("غير مسموح 🔒", result["error"])



# ─────────────────────────────────────────
#  صفحة عرض الحجوزات
# ─────────────────────────────────────────

class ViewPage:
    """
    صفحة عرض جميع الحجوزات الاحترافية:
    - Command bar داكن في الأعلى مع KPI mini strip
    - Smart filter bar: بحث + فلاتر سريعة + منتقي أشهر
    - جدول مع فاصلات تواريخ تجمّع الأيام
    - شريط تقدم للاختبار الجاري الآن
    - Legend + أزرار إجراءات أنيقة
    """

    # ألوان النظام اللوني
    C = {
        "cmd_bg":      "#0F172A",
        "cmd_brd":     "#1E293B",
        "kpi_bg":      "#1E293B",
        "cmd_sub":     "#475569",
        "cmd_text":    "#F1F5F9",
        "badge_bg":    "#1E3A5F",
        "badge_fg":    "#60A5FA",
        "badge_brd":   "#2D5A8E",
        "sep_bg":      "#F8FAFC",
        "sep_brd":     "#E2E8F0",
        "sep_pill":    "#F1F5F9",
        "sep_pill_fg": "#475569",
        "sep_today":   "#DBEAFE",
        "sep_today_fg":"#1E40AF",
        "row_normal":  "#FFFFFF",
        "row_mine":    "#FFFBEB",
        "row_running": "#F0FFF4",
        "row_done":    "#FAFAFA",
        "row_cancel":  "#FFF5F5",
        "col_normal":  "#0F172A",
        "col_done":    "#94A3B8",
        "col_running": "#065F46",
        "hall_up":     "#1D4ED8",
        "hall_run":    "#059669",
        "hall_done":   "#94A3B8",
        "sp_up_bg":    "#DBEAFE",
        "sp_up_fg":    "#1E40AF",
        "sp_now_bg":   "#D1FAE5",
        "sp_now_fg":   "#065F46",
        "sp_done_bg":  "#F1F5F9",
        "sp_done_fg":  "#475569",
        "sp_can_bg":   "#FEE2E2",
        "sp_can_fg":   "#991B1B",
        "note_bg":     "#FFFBEB",
        "note_fg":     "#92400E",
        "note_brd":    "#FDE68A",
        "tbl_hdr":     "#0F172A",
        "tbl_hdr_fg":  "#94A3B8",
        "tbl_hdr_brd": "rgba(255,255,255,.06)",
        "prog_bg":     "#DCFCE7",
        "prog_fill":   "#059669",
        "fb_edit_bg":  "#FEF3C7",
        "fb_edit_fg":  "#92400E",
        "fb_del_bg":   "#FEE2E2",
        "fb_del_fg":   "#991B1B",
    }

    DEPT_COLORS = {
        "المواد المشتركة":        ("#EFF6FF","#1D4ED8"),
        "نظم المعلومات الإدارية": ("#F5F3FF","#4C1D95"),
        "المحاسبة":               ("#FEF3C7","#92400E"),
        "المالية والاستثمار":     ("#FEF9C3","#713F12"),
        "إدارة الأعمال":          ("#F0FDF4","#065F46"),
    }

    AR_MONTHS_MAP = {
        "01":"يناير","02":"فبراير","03":"مارس","04":"أبريل",
        "05":"مايو","06":"يونيو","07":"يوليو","08":"أغسطس",
        "09":"سبتمبر","10":"أكتوبر","11":"نوفمبر","12":"ديسمبر",
    }

    def __init__(self, parent, user_data, dashboard=None):
        self.parent        = parent
        self.user_data     = user_data
        self.dashboard     = dashboard
        self.active_filter = "all"
        self.active_month  = f"{datetime.now().year}-{datetime.now().strftime('%m')}"
        self._build()
        self._load()

    # ════════════════════════════════════════════
    def _build(self):
        # ── هيدر الصفحة العادي مع الشعار ───────
        hdr = make_page_header(self.parent, "📋  جميع الحجوزات")

        # ── Command Bar داكن ─────────────────────
        cmd = tk.Frame(self.parent, bg=self.C["cmd_bg"],
                       highlightthickness=0)
        cmd.pack(fill="x", padx=20, pady=(0,8))

        cmd_inner = tk.Frame(cmd, bg=self.C["cmd_bg"])
        cmd_inner.pack(fill="x", padx=18, pady=12)

        # يمين: أيقونة + عنوان
        right_f = tk.Frame(cmd_inner, bg=self.C["cmd_bg"])
        right_f.pack(side="right")

        icon_f = tk.Frame(right_f, bg="#1E3A5F", width=38, height=38)
        icon_f.pack(side="right", padx=(0,10))
        icon_f.pack_propagate(False)
        tk.Label(icon_f, text="📋",
                 font=("Segoe UI Emoji",16),
                 bg="#1E3A5F").place(relx=.5,rely=.5,anchor="center")

        txt_f = tk.Frame(right_f, bg=self.C["cmd_bg"])
        txt_f.pack(side="right")
        tk.Label(txt_f, text="جميع الحجوزات",
                 font=("Segoe UI",13,"bold"),
                 bg=self.C["cmd_bg"], fg=self.C["cmd_text"],
                 anchor="e").pack(fill="x")
        tk.Label(txt_f, text="كلية إدارة الأعمال — جامعة الأمير سطام",
                 font=("Segoe UI",8),
                 bg=self.C["cmd_bg"], fg=self.C["cmd_sub"],
                 anchor="e").pack(fill="x")

        # يسار: badge + أزرار
        left_f = tk.Frame(cmd_inner, bg=self.C["cmd_bg"])
        left_f.pack(side="left")

        self.cmd_badge = tk.Label(left_f, text="— حجوزات",
                                   font=("Segoe UI",9,"bold"),
                                   bg=self.C["badge_bg"],
                                   fg=self.C["badge_fg"],
                                   padx=10, pady=4)
        self.cmd_badge.pack(side="left", padx=(0,10))

        for txt, bg, fg, cmd_fn in [
            ("↺ تحديث", "#1E293B", "#94A3B8", self._load),
            ("⬇ Excel",  "#064E3B", "#6EE7B7", self._export_excel),
            ("⬇ PDF",    "#450A0A", "#FCA5A5", self._export_pdf),
        ]:
            btn = tk.Button(left_f, text=txt,
                            font=("Segoe UI",9,"bold"),
                            bg=bg, fg=fg, relief="flat",
                            cursor="hand2", padx=12, pady=6,
                            command=cmd_fn)
            btn.pack(side="left", padx=(0,6))

        # ── KPI mini strip ─────────────────────
        self.kpi_frame = tk.Frame(self.parent, bg=COLORS["bg"])
        self.kpi_frame.pack(fill="x", padx=20, pady=(0,8))

        # ── Smart Filter Bar ─────────────────────
        fbar = tk.Frame(self.parent, bg=COLORS["card"],
                        highlightthickness=1,
                        highlightbackground=COLORS["border"])
        fbar.pack(fill="x", padx=20, pady=(0,6))

        # الصف العلوي: بحث + فلاتر سريعة
        top_row = tk.Frame(fbar, bg=COLORS["card"])
        top_row.pack(fill="x", padx=16, pady=(10,6))

        # بحث — يمين
        search_f = tk.Frame(top_row, bg="#F8FAFC",
                             highlightthickness=1,
                             highlightbackground=COLORS["border"])
        search_f.pack(side="right")
        tk.Label(search_f, text="⌕",
                 font=("Segoe UI",13), bg="#F8FAFC",
                 fg="#94A3B8").pack(side="right", padx=(4,2))
        self.entry_search = tk.Entry(search_f,
                                      font=("Segoe UI",10),
                                      bg="#F8FAFC", fg="#374151",
                                      relief="flat", justify="right", width=24)
        self.entry_search.pack(side="right", ipady=6, padx=(0,8))
        self.entry_search.bind("<KeyRelease>", lambda e: self._load())

        # فاصل
        tk.Frame(top_row, bg=COLORS["border"],
                 width=1, height=28).pack(side="right", padx=10, pady=2)

        # فلاتر سريعة
        tk.Label(top_row, text="عرض:",
                 font=("Segoe UI",9,"bold"),
                 bg=COLORS["card"], fg="#64748B").pack(side="right", padx=(0,6))
        self.filter_btns = {}
        for lbl, fid in [("الكل","all"),("هذا الأسبوع","week"),("اليوم","today")]:
            is_a = (fid=="all")
            is_w = (fid=="week")
            bg = (COLORS["primary"] if is_a
                  else ("#FEF3C7" if is_w else "#F8FAFC"))
            fg = ("white" if is_a
                  else ("#92400E" if is_w else "#475569"))
            btn = tk.Button(top_row, text=lbl,
                            font=("Segoe UI",9,"bold"),
                            bg=bg, fg=fg,
                            relief="flat", cursor="hand2",
                            padx=12, pady=5,
                            command=lambda f=fid: self._apply_filter(f))
            btn.pack(side="right", padx=(0,5))
            self.filter_btns[fid] = btn

        # الصف السفلي: الأشهر
        bot_row = tk.Frame(fbar, bg=COLORS["card"])
        bot_row.pack(fill="x", padx=16, pady=(0,10))

        tk.Label(bot_row, text="الشهر:",
                 font=("Segoe UI",9,"bold"),
                 bg=COLORS["card"], fg="#64748B").pack(side="right", padx=(0,8))

        self.month_btns = {}
        months_list = [
            ("يناير","01"),("فبراير","02"),("مارس","03"),
            ("أبريل","04"),("مايو","05"),("يونيو","06"),
            ("يوليو","07"),("أغسطس","08"),("سبتمبر","09"),
            ("أكتوبر","10"),("نوفمبر","11"),("ديسمبر","12"),
        ]
        cur_m = datetime.now().strftime("%m")
        for ar, num in months_list:
            is_cur = (num == cur_m)
            btn = tk.Button(bot_row, text=ar,
                            font=("Segoe UI",8,"bold"),
                            bg=(COLORS["primary"] if is_cur else "#F8FAFC"),
                            fg=("white" if is_cur else "#475569"),
                            relief="flat", cursor="hand2",
                            padx=8, pady=4,
                            command=lambda n=num: self._apply_month(n))
            btn.pack(side="right", padx=(0,4))
            self.month_btns[num] = btn

        # ── Treeview الجدول ──────────────────────
        tf = tk.Frame(self.parent, bg=COLORS["card"],
                      highlightthickness=1,
                      highlightbackground=COLORS["border"])
        tf.pack(fill="both", expand=True, padx=20, pady=(0,6))

        style = ttk.Style()
        style.configure("U.Treeview",
                        background="#FFFFFF",
                        foreground="#0F172A",
                        fieldbackground="#FFFFFF",
                        font=("Segoe UI",10), rowheight=46)
        style.configure("U.Treeview.Heading",
                        background="#0F172A", foreground="#94A3B8",
                        font=("Segoe UI",9,"bold"), relief="flat",
                        padding=(8,13))
        style.map("U.Treeview",
                  background=[("selected","!disabled","#1D4ED8"),
                               ("selected","#1D4ED8")],
                  foreground=[("selected","!disabled","white"),
                               ("selected","white")])

        cols = ("notes","status","time","date","hall","doctor","course","dept","id","mine")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings",
                                  style="U.Treeview", selectmode="browse")
        for cid, heading, width, anchor in [
            ("notes","ملاحظات",112,"w"),
            ("status","الحالة",76,"center"),
            ("time","الوقت",108,"center"),
            ("date","التاريخ",112,"center"),
            ("hall","القاعة",62,"center"),
            ("doctor","الدكتور",100,"center"),
            ("course","المادة",132,"center"),
            ("dept","القسم",88,"center"),
            ("id","#",34,"center"),
            ("mine","★",26,"center")]:
            self.tree.heading(cid, text=heading)
            self.tree.column(cid, width=width, anchor=anchor, minwidth=24)

        # tags الألوان
        self.tree.tag_configure("sep",       background="#F8FAFC", foreground="#475569")
        self.tree.tag_configure("upcoming",  background="#FFFFFF",  foreground="#0F172A")
        self.tree.tag_configure("done",      background="#FAFAFA",  foreground="#94A3B8")
        self.tree.tag_configure("cancelled", background="#FFF5F5",  foreground="#991B1B")
        self.tree.tag_configure("running",   background="#F0FFF4",  foreground="#065F46")
        self.tree.tag_configure("upcoming_mine",  background="#FFFBEB", foreground="#92400E")
        self.tree.tag_configure("done_mine",      background="#FEFCE8", foreground="#78716C")
        self.tree.tag_configure("cancelled_mine", background="#FFF5F5", foreground="#991B1B")
        self.tree.tag_configure("running_mine",   background="#F0FFF4", foreground="#065F46")

        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        # ── Footer: legend + أزرار ───────────────
        foot = tk.Frame(self.parent, bg=COLORS["bg"])
        foot.pack(fill="x", padx=20, pady=(0,12))

        # أزرار يمين
        tk.Button(foot, text="🗑  حذف المحدد",
                  font=("Segoe UI",10,"bold"),
                  bg=self.C["fb_del_bg"], fg=self.C["fb_del_fg"],
                  relief="flat", cursor="hand2", padx=14, pady=8,
                  command=self._delete).pack(side="right")
        tk.Button(foot, text="✏  تعديل المحدد",
                  font=("Segoe UI",10,"bold"),
                  bg=self.C["fb_edit_bg"], fg=self.C["fb_edit_fg"],
                  relief="flat", cursor="hand2", padx=14, pady=8,
                  command=self._edit).pack(side="right", padx=(0,8))

        # legend يسار
        leg_f = tk.Frame(foot, bg=COLORS["bg"])
        leg_f.pack(side="left")
        tk.Label(leg_f, text="دليل الألوان:",
                 font=("Segoe UI",8,"bold"),
                 bg=COLORS["bg"], fg="#94A3B8").pack(side="right", padx=(0,8))
        for bg_c, lbl in [
            ("#FFFFFF","قادم"),
            ("#F0FFF4","جارٍ الآن"),
            ("#FFFBEB","حجوزاتي ★"),
            ("#FAFAFA","منتهي"),
            ("#FFF5F5","ملغي"),
        ]:
            li = tk.Frame(leg_f, bg=COLORS["bg"])
            li.pack(side="right", padx=(0,10))
            tk.Frame(li, bg=bg_c, width=11, height=11,
                     highlightthickness=1,
                     highlightbackground="#E2E8F0").pack(side="right", padx=(0,4))
            tk.Label(li, text=lbl,
                     font=("Segoe UI",8),
                     bg=COLORS["bg"], fg="#64748B").pack(side="right")

        self.lbl_count = tk.Label(foot, text="",
                                   font=("Segoe UI",9,"bold"),
                                   bg=COLORS["bg"], fg="#64748B")
        self.lbl_count.pack(side="left", padx=(16,0))

    # ════════════════════════════════════════════
    def _load(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for w in self.kpi_frame.winfo_children():
            w.destroy()

        try:
            exams = database.get_exams_full()
        except Exception as ex:
            print(f"خطأ: {ex}"); return

        now   = datetime.now()
        today = now.date()
        nm    = now.hour*60 + now.minute

        # بحث
        ft = self.entry_search.get().strip()
        if ft:
            exams = [e for e in exams
                     if ft in str(e.get("course_name",""))
                     or ft in str(e.get("hall_name",""))
                     or ft in str(e.get("exam_date",""))
                     or ft in str(e.get("doctor_name",""))
                     or ft in str(e.get("notes",""))]

        # فلاتر
        today_str = today.strftime("%Y-%m-%d")
        if self.active_filter == "today":
            exams = [e for e in exams if e["exam_date"]==today_str]
        elif self.active_filter == "week":
            week_end = (today+timedelta(days=7)).strftime("%Y-%m-%d")
            exams = [e for e in exams
                     if e["exam_date"] and today_str<=e["exam_date"]<=week_end]

        if self.active_filter == "all" and self.active_month:
            exams = [e for e in exams
                     if e["exam_date"] and e["exam_date"].startswith(self.active_month)]

        # ── KPI mini strip ─────────────────────
        total   = len(exams)
        running = 0
        upcoming_n = 0
        done_n  = 0
        for e in exams:
            s = e["status"]
            try:
                ed = datetime.strptime(e["exam_date"],"%Y-%m-%d").date()
                sh = int(e["start_time"].split(":")[0])*60+int(e["start_time"].split(":")[1])
                eh = int(e["end_time"].split(":")[0])  *60+int(e["end_time"].split(":")[1])
                if ed==today and sh<=nm<eh and s=="scheduled": running+=1
                elif ed>=today and s=="scheduled":             upcoming_n+=1
                elif ed<today  or s=="completed":              done_n+=1
            except Exception:
                pass

        for val, lbl, val_fg, dot_c in [
            (str(total),     "إجمالي",    "#1D4ED8", "#1D4ED8"),
            (str(running),   "جارٍ الآن", "#059669", "#059669"),
            (str(upcoming_n),"قادمة",     "#D97706", "#D97706"),
            (str(done_n),    "منتهية",    "#64748B", "#64748B"),
        ]:
            kf = tk.Frame(self.kpi_frame, bg=COLORS["card"],
                          highlightthickness=1,
                          highlightbackground=COLORS["border"])
            kf.pack(side="right", expand=True, fill="x", padx=(0,8), ipadx=14, ipady=8)
            row = tk.Frame(kf, bg=COLORS["card"])
            row.pack()
            tk.Frame(row, bg=dot_c, width=8, height=8).pack(side="right", padx=(0,6), pady=4)
            tk.Label(row, text=val,
                     font=("Segoe UI",18,"bold"),
                     bg=COLORS["card"], fg=val_fg).pack(side="right")
            tk.Label(kf, text=lbl,
                     font=("Segoe UI",8),
                     bg=COLORS["card"], fg="#64748B").pack(pady=(0,2))

        # تحديث badge
        self.cmd_badge.config(text=f"{total} حجوزات")

        # ── بناء الجدول مع فاصلات التواريخ ─────
        status_map = {"scheduled":"مجدول","completed":"منتهي","cancelled":"ملغي"}
        my_uid = self.user_data.get("id")

        # نجمّع حسب التاريخ
        from collections import OrderedDict
        by_date = OrderedDict()
        for e in exams:
            d = e["exam_date"]
            by_date.setdefault(d, []).append(e)

        for date_str, day_exams in by_date.items():
            # ── فاصل التاريخ ──────────────────────
            try:
                d_obj   = datetime.strptime(date_str,"%Y-%m-%d").date()
                day_ar  = ARABIC_DAYS.get(d_obj.strftime("%A"),"")
                m_num   = date_str[5:7]
                mon_ar  = self.AR_MONTHS_MAP.get(m_num,"")
                d_num   = str(int(date_str[8:10]))
                is_today_sep = (d_obj == today)
                is_past_sep  = (d_obj < today)
                label_txt = f"  {day_ar} — {d_num} {mon_ar} {date_str[:4]}  "
                if is_today_sep:   label_txt += "— اليوم"
                elif is_past_sep:  label_txt += "— منتهية"
            except Exception:
                label_txt = date_str
                is_today_sep = is_past_sep = False

            # نستخدم iid مميز للفاصل
            sep_iid = f"sep_{date_str}"
            self.tree.insert("","end", iid=sep_iid,
                             values=(
                                 "","","","",
                                 label_txt,
                                 "","","","",""),
                             tags=("sep",))
            # نجعل الفاصل غير قابل للتحديد
            self.tree.tag_configure("sep", background="#F8FAFC",
                                    foreground="#475569",
                                    font=("Segoe UI",9,"bold"))

            # ── صفوف اليوم ────────────────────────
            for exam in day_exams:
                status   = exam["status"]
                is_mine  = (exam.get("created_by_user_id")==my_uid)
                mine_m   = "★" if is_mine else ""

                try:
                    ed  = datetime.strptime(date_str,"%Y-%m-%d").date()
                    sh  = int(exam["start_time"].split(":")[0])*60 + \
                          int(exam["start_time"].split(":")[1])
                    eh  = int(exam["end_time"].split(":")[0])  *60 + \
                          int(exam["end_time"].split(":")[1])
                    is_past   = (ed < today)
                    is_run    = (ed==today and sh<=nm<eh and status=="scheduled")
                except Exception:
                    is_past=is_run=False; sh=eh=0

                tag = ("cancelled" if status=="cancelled"
                       else "done"     if (status=="completed" or is_past)
                       else "running"  if is_run
                       else "upcoming")
                final_tag = tag + ("_mine" if is_mine else "")

                try:
                    day_ar = ARABIC_DAYS.get(
                        datetime.strptime(date_str,"%Y-%m-%d").strftime("%A"),"")
                    m_num  = date_str[5:7]
                    mon_ar = self.AR_MONTHS_MAP.get(m_num,"")
                    d_disp = f"{int(date_str[8:10])} {mon_ar}"
                    date_cell = f"{d_disp}  {day_ar}"
                except Exception:
                    date_cell = date_str

                time_range = f"{exam['start_time']} — {exam['end_time']}"
                try:
                    dur_m = eh - sh
                    dur_s = ("ساعة" if dur_m==60 else
                             "ساعتان" if dur_m==120 else
                             f"{dur_m//60} ساعات" if dur_m>0 else "")
                    time_cell = f"{time_range}  ({dur_s})"
                except Exception:
                    time_cell = time_range

                if is_run:
                    time_cell = f"● {time_range}"

                notes_s = str(exam.get("notes","") or "").strip()
                if len(notes_s)>20: notes_s = notes_s[:20]+"..."

                self.tree.insert("","end", iid=str(exam["id"]),
                                 values=(
                                     notes_s,
                                     status_map.get(status,status),
                                     time_cell,
                                     date_cell,
                                     exam["hall_name"],
                                     exam.get("doctor_name",""),
                                     exam["course_name"],
                                     exam.get("department",""),
                                     exam["id"],
                                     mine_m,
                                 ),
                                 tags=(final_tag,))

        self.lbl_count.config(text=f"إجمالي: {total} حجوزات")

    # ════════════════════════════════════════════
    def _apply_filter(self, fid):
        self.active_filter = fid
        for f, btn in self.filter_btns.items():
            is_a = (f==fid)
            is_w = (f=="week")
            btn.config(
                bg=(COLORS["primary"] if is_a
                    else ("#FEF3C7" if is_w and not is_a else "#F8FAFC")),
                fg=("white" if is_a
                    else ("#92400E" if is_w and not is_a else "#475569")))
        if fid != "all":
            self.active_month = None
            for btn in self.month_btns.values():
                btn.config(bg="#F8FAFC", fg="#475569")
        self._load()

    def _apply_month(self, month_num):
        year = datetime.now().year
        self.active_month  = f"{year}-{month_num}"
        self.active_filter = "all"
        for f, btn in self.filter_btns.items():
            is_a = (f=="all")
            btn.config(bg=(COLORS["primary"] if is_a else "#F8FAFC"),
                       fg=("white" if is_a else "#475569"))
        for num, btn in self.month_btns.items():
            btn.config(
                bg=(COLORS["primary"] if num==month_num else "#F8FAFC"),
                fg=("white" if num==month_num else "#475569"))
        self._load()

    # ════════════════════════════════════════════
    def _export_excel(self):
        try:
            exams = database.get_exams_full()
            if not exams:
                messagebox.showwarning("تنبيه","لا يوجد حجوزات للتصدير"); return
            filepath = filedialog.asksaveasfilename(
                title="حفظ Excel", defaultextension=".xlsx",
                filetypes=[("Excel","*.xlsx")],
                initialfile=f"جدول_الاختبارات_{datetime.now().strftime('%Y%m%d')}.xlsx")
            if not filepath: return
            ok = export.export_to_excel(exams, filepath)
            if ok:
                if self.dashboard: self.dashboard.toast("تم تصدير Excel","success")
                os.startfile(os.path.dirname(filepath))
            else: messagebox.showerror("خطأ","فشل التصدير.")
        except Exception as ex:
            messagebox.showerror("خطأ",f"حدث خطأ:\n{ex}")

    def _export_pdf(self):
        try:
            exams = database.get_exams_full()
            if not exams:
                messagebox.showwarning("تنبيه","لا يوجد حجوزات للتصدير"); return
            filepath = filedialog.asksaveasfilename(
                title="حفظ PDF", defaultextension=".pdf",
                filetypes=[("PDF","*.pdf")],
                initialfile=f"جدول_الاختبارات_{datetime.now().strftime('%Y%m%d')}.pdf")
            if not filepath: return
            ok = export.export_to_pdf(exams, filepath)
            if ok:
                if self.dashboard: self.dashboard.toast("تم تصدير PDF","success")
                os.startfile(filepath)
            else: messagebox.showerror("خطأ","فشل التصدير.")
        except Exception as ex:
            messagebox.showerror("خطأ",f"حدث خطأ:\n{ex}")

    def _get_sel(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("تنبيه","يرجى تحديد حجز من الجدول أولاً")
            return None
        iid = sel[0]
        if iid.startswith("sep_"):
            messagebox.showwarning("تنبيه","يرجى تحديد صف حجز وليس فاصل التاريخ")
            return None
        return int(iid)

    def _delete(self):
        eid = self._get_sel()
        if eid is None: return
        if messagebox.askyesno("تأكيد الحذف",
                               f"هل تريد حذف الحجز رقم {eid} نهائياً؟"):
            result = database.delete_exam(
                eid,
                requesting_user_id=self.user_data.get("id"),
                requesting_role=self.user_data.get("role","staff"))
            if result["success"]:
                self._load()
                if self.dashboard: self.dashboard.toast("تم حذف الحجز","info")
            else:
                messagebox.showerror("غير مسموح 🔒", result["error"])

    def _edit(self):
        eid = self._get_sel()
        if eid is None: return
        ok, msg = database.can_modify_exam(
            eid, self.user_data.get("id"), self.user_data.get("role","staff"))
        if not ok:
            messagebox.showerror("غير مسموح 🔒", msg); return
        exams = database.get_exams_full()
        exam  = next((e for e in exams if e["id"]==eid), None)
        if exam:
            EditWindow(self.parent, dict(exam), self._load,
                       self.dashboard, self.user_data)



class EditWindow:
    def __init__(self, parent, exam, on_save, dashboard=None, user_data=None):
        self.exam      = exam
        self.on_save   = on_save
        self.dashboard = dashboard
        self.user_data = user_data or {}

        self.win = tk.Toplevel(parent)
        self.win.title(f"تعديل الحجز #{exam['id']}")
        self.win.configure(bg=COLORS["bg"])
        self.win.resizable(True, True)
        self.win.grab_set()

        # حجم يناسب الشاشة
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        w  = min(520, sw - 60)
        h  = min(620, sh - 80)
        self.win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.win.minsize(460, 500)
        self._build()

    def _lbl(self, t, required=False):
        row = tk.Frame(self.inn, bg=COLORS["card"])
        row.pack(fill="x", pady=(0, 3))
        tk.Label(row, text=t,
                 font=FONTS["label"],
                 bg=COLORS["card"], fg=COLORS["text_dark"],
                 anchor="e").pack(side="right")
        if required:
            tk.Label(row, text=" *",
                     font=FONTS["label"],
                     bg=COLORS["card"], fg=COLORS["error"]).pack(side="right")

    def _combo(self, vals, cur=None):
        c = ttk.Combobox(self.inn, values=vals, font=FONTS["input"],
                         state="readonly", justify="right")
        if cur:
            c.set(cur)
        c.pack(fill="x", ipady=7, pady=(0, 10))
        return c

    def _build(self):
        # ── ترويسة زرقاء ──────────────────────────
        hdr = tk.Frame(self.win, bg=COLORS["primary"], height=64)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text=f"✏  تعديل الحجز  #{self.exam['id']}",
                 font=("Segoe UI", 13, "bold"),
                 bg=COLORS["primary"], fg="white").pack(expand=True)
        tk.Frame(self.win, bg="#D69E2E", height=3).pack(fill="x")

        # ── Scrollable area ────────────────────────
        outer = tk.Frame(self.win, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True)

        cv  = tk.Canvas(outer, bg=COLORS["card"], highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)

        scroll_frame = tk.Frame(cv, bg=COLORS["card"])
        wid = cv.create_window((0,0), window=scroll_frame, anchor="nw")

        def _cfg(e):
            cv.configure(scrollregion=cv.bbox("all"))
            cv.itemconfig(wid, width=cv.winfo_width())
        scroll_frame.bind("<Configure>", _cfg)
        cv.bind("<Configure>", lambda e: cv.itemconfig(wid, width=e.width))
        cv.bind_all("<MouseWheel>",
                    lambda e: cv.yview_scroll(int(-1*(e.delta/120)), "units"))

        self.inn = tk.Frame(scroll_frame, bg=COLORS["card"])
        self.inn.pack(fill="both", expand=True, padx=28, pady=20)

        # ── معلومات الحجز (readonly) ───────────────
        info_f = tk.Frame(self.inn, bg="#F0FFF4",
                          highlightthickness=1,
                          highlightbackground="#9AE6B4")
        info_f.pack(fill="x", pady=(0, 16))
        course = self.exam.get("course_name","")
        hall   = self.exam.get("hall_name","")
        tk.Label(info_f,
                 text=f"📚 {course}  ·  🏛 {hall}",
                 font=("Segoe UI", 10, "bold"),
                 bg="#F0FFF4", fg="#276749",
                 anchor="e").pack(fill="x", padx=12, pady=8)

        # ── اسم الدكتور ────────────────────────────
        is_admin   = self.user_data.get("role") == "admin"
        doctor_val = self.exam.get("doctor_name","")
        if doctor_val.startswith("د. "):
            doctor_val = doctor_val[3:]

        self._lbl("اسم الدكتور", required=True)
        self.entry_doctor = tk.Entry(self.inn, font=FONTS["input"],
                                      bg="#EFF6FF" if is_admin else COLORS["input_bg"],
                                      fg=COLORS["text_dark"],
                                      relief="flat", justify="right",
                                      highlightthickness=1,
                                      highlightbackground=COLORS["border"])
        self.entry_doctor.insert(0, doctor_val)
        if not is_admin:
            self.entry_doctor.config(state="readonly", bg=COLORS["input_bg"])
        self.entry_doctor.pack(fill="x", ipady=8, pady=(0, 14))

        # ── التاريخ (3 في صف) ──────────────────────
        self._lbl("التاريخ", required=True)
        date_row = tk.Frame(self.inn, bg=COLORS["card"])
        date_row.pack(fill="x", pady=(0, 14))

        # السنة
        try:
            exam_year = int(self.exam["exam_date"].split("-")[0])
        except Exception:
            exam_year = datetime.now().year
        years = sorted({str(exam_year),
                        str(datetime.now().year),
                        str(datetime.now().year+1)})

        yf = tk.Frame(date_row, bg=COLORS["card"])
        yf.pack(side="right", fill="x", expand=True, padx=(0,6))
        tk.Label(yf, text="السنة", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"], anchor="e").pack(fill="x")
        self.combo_year = ttk.Combobox(yf, values=years,
                                        font=FONTS["input"], state="readonly",
                                        justify="right")
        self.combo_year.set(str(exam_year))
        self.combo_year.pack(fill="x", ipady=7)
        self.combo_year.bind("<<ComboboxSelected>>", self._on_date_change)

        # الشهر
        try:
            m_num    = int(self.exam["exam_date"].split("-")[1])
            month_ar = MONTHS_REV.get(m_num, list(MONTHS.keys())[0])
        except Exception:
            month_ar = list(MONTHS.keys())[0]

        mf = tk.Frame(date_row, bg=COLORS["card"])
        mf.pack(side="right", fill="x", expand=True, padx=(0,6))
        tk.Label(mf, text="الشهر", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"], anchor="e").pack(fill="x")
        self.combo_month = ttk.Combobox(mf, values=list(MONTHS.keys()),
                                         font=FONTS["input"], state="readonly",
                                         justify="right")
        self.combo_month.set(month_ar)
        self.combo_month.pack(fill="x", ipady=7)
        self.combo_month.bind("<<ComboboxSelected>>", self._on_date_change)

        # اليوم
        df = tk.Frame(date_row, bg=COLORS["card"])
        df.pack(side="right", fill="x", expand=True)
        tk.Label(df, text="اليوم", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"], anchor="e").pack(fill="x")
        self.combo_day = ttk.Combobox(df, values=[],
                                       font=FONTS["input"], state="readonly",
                                       justify="right")
        self.combo_day.pack(fill="x", ipady=7)
        self._on_date_change()
        try:
            self.combo_day.set(str(int(self.exam["exam_date"].split("-")[2])))
        except Exception:
            pass

        # اليوم بالعربي
        self.lbl_day_ar = tk.Label(self.inn, text="",
                                    font=("Segoe UI", 13, "bold"),
                                    bg="#EFF6FF", fg=COLORS["primary"],
                                    anchor="center")
        self.lbl_day_ar.pack(fill="x", ipady=6, pady=(0,14))
        self.combo_day.bind("<<ComboboxSelected>>", self._on_day_sel)
        self._on_day_sel()

        # ── الوقت (2 في صف) ───────────────────────
        self._lbl("الوقت", required=True)
        time_row = tk.Frame(self.inn, bg=COLORS["card"])
        time_row.pack(fill="x", pady=(0,14))

        ef = tk.Frame(time_row, bg=COLORS["card"])
        ef.pack(side="right", fill="x", expand=True, padx=(0,6))
        tk.Label(ef, text="وقت البداية", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"], anchor="e").pack(fill="x")
        self.combo_start = ttk.Combobox(ef, values=TIMES,
                                         font=FONTS["input"], state="readonly",
                                         justify="right")
        self.combo_start.set(self.exam.get("start_time",""))
        self.combo_start.pack(fill="x", ipady=7)
        self.combo_start.bind("<<ComboboxSelected>>", self._on_start)

        nf = tk.Frame(time_row, bg=COLORS["card"])
        nf.pack(side="right", fill="x", expand=True)
        tk.Label(nf, text="وقت النهاية", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"], anchor="e").pack(fill="x")
        self.combo_end = ttk.Combobox(nf, values=TIMES,
                                       font=FONTS["input"], state="readonly",
                                       justify="right")
        self.combo_end.set(self.exam.get("end_time",""))
        self.combo_end.pack(fill="x", ipady=7)

        # ── الحالة ─────────────────────────────────
        self._lbl("الحالة")
        status_labels = {"scheduled":"✅ مجدول","completed":"✔ منتهي","cancelled":"✖ ملغي"}
        self.combo_status = ttk.Combobox(self.inn,
                                          values=list(status_labels.values()),
                                          font=FONTS["input"], state="readonly",
                                          justify="right")
        self.combo_status.set(status_labels.get(
            self.exam.get("status","scheduled"), "✅ مجدول"))
        self.combo_status.pack(fill="x", ipady=7, pady=(0,14))

        # padding سفلي في الـ scroll
        tk.Frame(self.inn, bg=COLORS["card"], height=10).pack()

        # ── شريط الأزرار — خارج الـ scroll دائماً ──
        tk.Frame(self.win, bg=COLORS["border"], height=1).pack(fill="x")
        foot = tk.Frame(self.win, bg=COLORS["bg"])
        foot.pack(fill="x", padx=20, pady=12, side="bottom")

        self.lbl_msg = tk.Label(foot, text="",
                                 font=FONTS["small"],
                                 bg=COLORS["bg"], fg=COLORS["error"],
                                 anchor="e", wraplength=280)
        self.lbl_msg.pack(side="right", padx=(0,10))

        save_btn = tk.Button(foot, text="✔  حفظ التعديلات",
                             font=("Segoe UI", 11, "bold"),
                             bg=COLORS["success"], fg="white",
                             relief="flat", cursor="hand2",
                             padx=22, pady=10, command=self._save)
        save_btn.pack(side="left")
        save_btn.bind("<Enter>", lambda e: save_btn.config(bg="#276749"))
        save_btn.bind("<Leave>", lambda e: save_btn.config(bg=COLORS["success"]))

        tk.Button(foot, text="✖  إلغاء",
                  font=FONTS["button"],
                  bg=COLORS["border"], fg=COLORS["text_gray"],
                  relief="flat", cursor="hand2",
                  padx=18, pady=10,
                  command=self.win.destroy).pack(side="left", padx=(8,0))

    def _on_date_change(self, event=None):
        try:
            y = int(self.combo_year.get())
        except Exception:
            y = datetime.now().year
        m    = MONTHS.get(self.combo_month.get(), 1)
        days = calendar.monthrange(y, m)[1]
        avail = [str(d) for d in range(1, days + 1)]
        self.combo_day["values"] = avail
        if not self.combo_day.get() or self.combo_day.get() not in avail:
            self.combo_day.current(0)
        self._on_day_sel()

    def _on_day_sel(self, event=None):
        try:
            y = int(self.combo_year.get())
            m = MONTHS.get(self.combo_month.get(), 1)
            d = int(self.combo_day.get())
            day_name = ARABIC_DAYS.get(datetime(y, m, d).strftime("%A"), "")
            self.lbl_day_ar.config(text=day_name)
        except Exception:
            pass

    def _on_start(self, event=None):
        s = self.combo_start.get()
        if s in TIMES:
            rest = TIMES[TIMES.index(s) + 1:]
            self.combo_end["values"] = rest
            if rest and self.combo_end.get() not in rest:
                self.combo_end.current(0)

    def _save(self):
        doctor = self.entry_doctor.get().strip()
        month  = self.combo_month.get()
        day    = self.combo_day.get()
        start  = self.combo_start.get()
        end    = self.combo_end.get()

        status_labels = {"✅ مجدول": "scheduled", "✔ منتهي": "completed", "✖ ملغي": "cancelled"}
        status = status_labels.get(self.combo_status.get(), "scheduled")

        if not all([month, day, start, end]):
            self.lbl_msg.config(text="⚠ يرجى تعبئة جميع الحقول")
            return

        try:
            year = int(self.combo_year.get())
        except Exception:
            year = datetime.now().year

        m_num    = MONTHS.get(month, 1)
        date_str = f"{year}-{m_num:02d}-{int(day):02d}"
        doctor_full = f"د. {doctor}" if doctor else self.exam.get("doctor_name", "")

        result = database.update_exam(
            exam_id=self.exam["id"],
            exam_date=date_str,
            start_time=clean_to24(start),   # '1:00 PM' → '13:00'
            end_time=clean_to24(end),
            status=status,
            doctor_name=doctor_full,
            notes=self.exam.get("notes", ""),
            requesting_user_id=self.user_data.get("id"),
            requesting_role=self.user_data.get("role", "staff")
        )

        # نفس منطق صفحة الحجز: ازدواج الدكتور تحذير يحتاج تأكيد لا منعاً
        if not result["success"] and result.get("code") == "doctor_conflict":
            other = database.doctor_conflict_details(
                doctor_full, date_str, clean_to24(start), clean_to24(end),
                exclude_exam_id=self.exam["id"])
            det = ""
            if other:
                det = (f"\n\nالاختبار الآخر:\n"
                       f"   المادة : {other.get('course_name','—')}\n"
                       f"   القاعة : {other.get('hall_name','—')}\n"
                       f"   الوقت  : {to12(other.get('start_time',''))}"
                       f" — {to12(other.get('end_time',''))}")
            if messagebox.askyesno(
                    "تنبيه — ازدواج الدكتور",
                    f"القاعة متاحة ولا يوجد عليها تعارض.\n\n"
                    f"لكن «{doctor_full}» مسجَّل على اختبار آخر في نفس الوقت."
                    f"{det}\n\nهل تريد المتابعة وحفظ التعديل؟",
                    icon="warning", parent=self.win):
                result = database.update_exam(
                    exam_id=self.exam["id"], exam_date=date_str,
                    start_time=clean_to24(start), end_time=clean_to24(end),
                    status=status, doctor_name=doctor_full,
                    notes=self.exam.get("notes", ""),
                    requesting_user_id=self.user_data.get("id"),
                    requesting_role=self.user_data.get("role", "staff"),
                    allow_doctor_conflict=True)
            else:
                self.lbl_msg.config(text="تم إلغاء الحفظ", fg=COLORS["error"])
                return

        if result["success"]:
            self.win.destroy()
            self.on_save()
            if self.dashboard:
                self.dashboard.toast("تم حفظ التعديلات", "success")
        else:
            self.lbl_msg.config(text=f"🔒 {result['error']}", fg=COLORS["error"])


# ─────────────────────────────────────────
#  صفحة التقويم الشهري
# ─────────────────────────────────────────

class CalendarPage:
    """
    تقويم شهري احترافي:
    - KPI strip: إحصاءات الشهر
    - خلايا الأيام مع Chips ملونة للاختبارات
    - رؤوس أيام داكنة، اليوم الحالي دائري، الجمعة/السبت محمرّة
    - Detail Panel داكن عند النقر على يوم
    """

    DEPT_COLORS = {
        "المواد المشتركة":        ("#DBEAFE","#1E40AF","#1D4ED8"),
        "نظم المعلومات الإدارية": ("#EDE9FE","#4C1D95","#7C3AED"),
        "المحاسبة":               ("#FEF3C7","#92400E","#D97706"),
        "إدارة الأعمال":          ("#D1FAE5","#065F46","#059669"),
        "المالية والاستثمار":     ("#FCE7F3","#831843","#DB2777"),
    }
    DEFAULT_COLOR = ("#E0F2FE","#0C4A6E","#0284C7")

    AR_MONTHS = {
        1:"يناير",2:"فبراير",3:"مارس",4:"أبريل",
        5:"مايو",6:"يونيو",7:"يوليو",8:"أغسطس",
        9:"سبتمبر",10:"أكتوبر",11:"نوفمبر",12:"ديسمبر"
    }

    def __init__(self, parent, user_data):
        self.parent    = parent
        self.user_data = user_data
        now            = datetime.now()
        self.cur_year  = now.year
        self.cur_month = now.month
        self._sel_day  = None
        self._all_exams= []
        self._build()
        self._load()

    # ════════════════════════════════════════════
    def _build(self):
        make_page_header(self.parent, "📅  التقويم الشهري")

        # ── Scrollable container ─────────────────
        outer = tk.Frame(self.parent, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True)
        cv  = tk.Canvas(outer, bg=COLORS["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(cv, bg=COLORS["bg"])
        wid = cv.create_window((0,0), window=self.body, anchor="nw")
        def _cfg(e):
            cv.configure(scrollregion=cv.bbox("all"))
            cv.itemconfig(wid, width=cv.winfo_width())
        self.body.bind("<Configure>", _cfg)
        cv.bind("<Configure>", lambda e: cv.itemconfig(wid, width=e.width))
        cv.bind_all("<MouseWheel>",
                    lambda e: cv.yview_scroll(int(-1*(e.delta/120)),"units"))

    # ════════════════════════════════════════════
    def _load(self):
        for w in self.body.winfo_children():
            w.destroy()
        self._sel_day = None

        # جلب البيانات
        date_from = f"{self.cur_year}-{self.cur_month:02d}-01"
        last_day  = calendar.monthrange(self.cur_year, self.cur_month)[1]
        date_to   = f"{self.cur_year}-{self.cur_month:02d}-{last_day:02d}"
        self._all_exams = database.get_exams_full(date_from=date_from, date_to=date_to)

        exam_days = {}
        for e in self._all_exams:
            d = int(e["exam_date"].split("-")[2])
            exam_days.setdefault(d, []).append(e)

        today   = datetime.now().date()
        now_day = today.day if (today.year==self.cur_year and today.month==self.cur_month) else None

        # إحصاءات
        total_ex = len(self._all_exams)
        now_run  = sum(1 for e in self._all_exams if self._is_running(e))
        upcoming = sum(1 for e in self._all_exams
                       if e["status"]=="scheduled"
                       and e["exam_date"] >= today.strftime("%Y-%m-%d"))
        busy_days = sum(1 for d, ex in exam_days.items() if len(ex) >= 2)

        PAD = 16

        # ── ① Nav Header ──────────────────────────
        self._build_nav(PAD)

        # ── ② KPI strip ───────────────────────────
        self._build_kpi(total_ex, now_run, upcoming, busy_days, PAD)

        # ── ③ Calendar grid ───────────────────────
        self._build_grid(exam_days, last_day, today, now_day, PAD)

        # ── ④ Detail panel (placeholder) ──────────
        self.detail_outer = tk.Frame(self.body, bg=COLORS["bg"])
        self.detail_outer.pack(fill="x", padx=PAD, pady=(8,16))
        self._build_detail_empty()

    # ════════════════════════════════════════════
    def _build_nav(self, pad):
        nav = tk.Frame(self.body, bg="#FFFFFF",
                       highlightthickness=1,
                       highlightbackground=COLORS["border"])
        nav.pack(fill="x", padx=pad, pady=(12,8))

        inner = tk.Frame(nav, bg="#FFFFFF")
        inner.pack(fill="x", padx=16, pady=12)

        # أزرار التنقل يمين
        right_f = tk.Frame(inner, bg="#FFFFFF")
        right_f.pack(side="right", fill="x")

        def nav_btn(parent, text, cmd):
            b = tk.Button(parent, text=text,
                          font=("Segoe UI",12),
                          bg="#F8FAFC", fg="#475569",
                          relief="flat", cursor="hand2",
                          width=2, pady=4,
                          highlightthickness=1,
                          highlightbackground=COLORS["border"],
                          command=cmd)
            b.bind("<Enter>", lambda e: b.config(bg="#EFF6FF", fg="#1D4ED8"))
            b.bind("<Leave>", lambda e: b.config(bg="#F8FAFC", fg="#475569"))
            return b

        nav_btn(right_f, "›", self._prev).pack(side="right", padx=(0,6))

        month_f = tk.Frame(right_f, bg="#FFFFFF")
        month_f.pack(side="right", padx=(0,6))
        self.lbl_month = tk.Label(month_f,
                                   text=f"{self.AR_MONTHS[self.cur_month]} {self.cur_year}",
                                   font=("Segoe UI",16,"bold"),
                                   bg="#FFFFFF", fg="#0F172A")
        self.lbl_month.pack()
        tk.Label(month_f, text="الفصل الدراسي الثاني — 1447هـ",
                 font=("Segoe UI",8),
                 bg="#FFFFFF", fg="#94A3B8").pack()

        nav_btn(right_f, "‹", self._next).pack(side="right")

        # أزرار العرض يسار
        left_f = tk.Frame(inner, bg="#FFFFFF")
        left_f.pack(side="left")
        for lbl, is_act in [("شهري",True),("أسبوعي",False)]:
            bg = COLORS["primary"] if is_act else "#F8FAFC"
            fg = "white" if is_act else "#475569"
            tk.Button(left_f, text=lbl,
                      font=("Segoe UI",9,"bold"),
                      bg=bg, fg=fg, relief="flat",
                      cursor="hand2", padx=12, pady=5).pack(side="left", padx=(0,5))

    # ════════════════════════════════════════════
    def _build_kpi(self, total, running, upcoming, busy, pad):
        kpi_f = tk.Frame(self.body, bg=COLORS["bg"])
        kpi_f.pack(fill="x", padx=pad, pady=(0,8))

        for val, lbl, fg, dot in [
            (str(total),   "اختبارات الشهر", "#1D4ED8","#1D4ED8"),
            (str(running), "جارٍ الآن",      "#059669","#059669"),
            (str(upcoming),"قادمة",           "#D97706","#D97706"),
            (str(busy),    "أيام مزدحمة",    "#7C3AED","#7C3AED"),
        ]:
            kf = tk.Frame(kpi_f, bg="#FFFFFF",
                          highlightthickness=1,
                          highlightbackground=COLORS["border"])
            kf.pack(side="right", expand=True, fill="x", padx=(0,8), ipadx=14, ipady=8)

            row = tk.Frame(kf, bg="#FFFFFF")
            row.pack()
            tk.Frame(row, bg=dot, width=8, height=8).pack(side="right",padx=(0,6),pady=3)
            tk.Label(row, text=val,
                     font=("Segoe UI",18,"bold"),
                     bg="#FFFFFF", fg=fg).pack(side="right")
            tk.Label(kf, text=lbl,
                     font=("Segoe UI",8),
                     bg="#FFFFFF", fg="#64748B").pack(pady=(0,2))

    # ════════════════════════════════════════════
    def _build_grid(self, exam_days, last_day, today, now_day, pad):
        grid_outer = tk.Frame(self.body, bg="#FFFFFF",
                              highlightthickness=1,
                              highlightbackground=COLORS["border"])
        grid_outer.pack(fill="x", padx=pad, pady=(0,0))

        # رؤوس الأيام
        dow_f = tk.Frame(grid_outer, bg="#0F172A")
        dow_f.pack(fill="x")
        # في tkinter RTL: pack side=left → col0 = يمين بصرياً
        # الأحد (يمين) = col0 ... السبت (يسار) = col6
        day_names = ["الأحد","الاثنين","الثلاثاء","الأربعاء","الخميس","الجمعة","السبت"]
        weekend_idx_names = {"الجمعة","السبت"}
        for name in day_names:
            is_we = (name in weekend_idx_names)
            tk.Label(dow_f, text=name,
                     font=("Segoe UI",9,"bold"),
                     bg="#0F172A",
                     fg=("#EF4444" if is_we else "#64748B"),
                     pady=10).pack(side="right", expand=True, fill="x")

        # خلايا التقويم
        # في RTL: col0=الأحد (يمين), col6=السبت (يسار)
        # weekday(): Mon=0 ... Sun=6
        # first_wd = (weekday + 1) % 7
        # الأحد(6)→0, الاثنين(0)→1, ... السبت(5)→6
        raw_wd   = datetime(self.cur_year, self.cur_month, 1).weekday()
        first_wd = (raw_wd + 1) % 7
        self.cal_cells = tk.Frame(grid_outer, bg="#E2E8F0")
        self.cal_cells.pack(fill="x")

        # نحسب الأسابيع
        all_days = []
        # أيام الشهر السابق (فارغة)
        for i in range(first_wd):
            all_days.append(("prev", 0))
        # أيام الشهر الحالي
        for d in range(1, last_day+1):
            all_days.append(("cur", d))
        # أيام لإكمال الأسبوع الأخير
        rem = (7 - len(all_days) % 7) % 7
        for i in range(rem):
            all_days.append(("next", 0))

        # نبني الصفوف
        for week_start in range(0, len(all_days), 7):
            week = all_days[week_start:week_start+7]
            row_f = tk.Frame(self.cal_cells, bg="#E2E8F0")
            row_f.pack(fill="x", pady=(0,1))

            for col_i, (kind, day_n) in enumerate(week):
                # pack right: col0=الأحد(يمين), col5=الجمعة, col6=السبت(يسار)
                is_we    = (col_i in {5, 6})
                is_today = (kind=="cur" and day_n==now_day)
                has_ex   = (kind=="cur" and day_n in exam_days)
                n_ex     = len(exam_days.get(day_n, [])) if has_ex else 0

                # لون الخلية
                if kind != "cur":
                    cell_bg = "#F8FAFC"
                elif is_today:
                    cell_bg = "#EFF6FF"
                elif is_we:
                    cell_bg = "#FEF2F2"
                else:
                    cell_bg = "#FFFFFF"

                cell = tk.Frame(row_f, bg=cell_bg,
                                width=1, height=96)
                cell.pack(side="right", expand=True, fill="both",
                          padx=(0,1))
                cell.pack_propagate(False)

                if kind != "cur":
                    # يوم شهر آخر
                    row_f2 = tk.Frame(cell, bg=cell_bg)
                    row_f2.pack(fill="x", padx=6, pady=4)
                    row_f2.pack_propagate(False)
                    continue

                # رقم اليوم
                num_row = tk.Frame(cell, bg=cell_bg)
                num_row.pack(fill="x", padx=6, pady=(4,2))

                if is_today:
                    # دائرة زرقاء
                    circ = tk.Label(num_row, text=str(day_n),
                                    font=("Segoe UI",10,"bold"),
                                    bg="#1D4ED8", fg="white",
                                    width=2, pady=1)
                    circ.pack(side="right")
                else:
                    num_fg = "#EF4444" if is_we else (
                             "#94A3B8" if kind!="cur" else "#334155")
                    tk.Label(num_row, text=str(day_n),
                             font=("Segoe UI",10,"bold"),
                             bg=cell_bg, fg=num_fg).pack(side="right")

                # Chips الاختبارات
                if has_ex:
                    chip_f = tk.Frame(cell, bg=cell_bg)
                    chip_f.pack(fill="x", padx=4, pady=(0,2))

                    max_chips = 2
                    shown     = 0
                    for exam in exam_days[day_n]:
                        if shown >= max_chips:
                            rem_count = n_ex - max_chips
                            tk.Label(chip_f,
                                     text=f"  + {rem_count} أكثر",
                                     font=("Segoe UI",8),
                                     bg=cell_bg, fg="#94A3B8",
                                     anchor="e").pack(fill="x")
                            break

                        dept = exam.get("department","")
                        bg_c, fg_c, brd_c = self.DEPT_COLORS.get(
                            dept, self.DEFAULT_COLOR)

                        chip = tk.Frame(chip_f, bg=bg_c)
                        chip.pack(fill="x", pady=(0,2))

                        # شريط لوني يمين
                        tk.Frame(chip, bg=brd_c, width=2).pack(side="right", fill="y")

                        course_short = exam["course_name"][:12] + \
                                       ("…" if len(exam["course_name"])>12 else "")
                        tk.Label(chip, text=course_short,
                                 font=("Segoe UI",8,"bold"),
                                 bg=bg_c, fg=fg_c,
                                 anchor="e").pack(side="right", padx=(0,3), pady=1,
                                                   fill="x", expand=True)
                        shown += 1

                # bind النقر
                day_ex = exam_days.get(day_n, [])
                def _click(e, d=day_n, ex=day_ex):
                    self._show_day(d, ex)
                cell.bind("<Button-1>", _click)
                cell.config(cursor="hand2")
                for child in cell.winfo_children():
                    child.bind("<Button-1>", _click)
                    for gc in child.winfo_children():
                        gc.bind("<Button-1>", _click)

    # ════════════════════════════════════════════
    def _build_detail_empty(self):
        for w in self.detail_outer.winfo_children():
            w.destroy()
        empty = tk.Frame(self.detail_outer, bg="#F8FAFC",
                         highlightthickness=1,
                         highlightbackground=COLORS["border"])
        empty.pack(fill="x", ipady=12)
        tk.Label(empty,
                 text="اضغط على أي يوم لعرض اختباراته",
                 font=("Segoe UI",10),
                 bg="#F8FAFC", fg="#94A3B8",
                 anchor="center").pack(fill="x")

    # ════════════════════════════════════════════
    def _show_day(self, day, exams):
        for w in self.detail_outer.winfo_children():
            w.destroy()

        if not exams:
            empty = tk.Frame(self.detail_outer, bg="#F8FAFC",
                             highlightthickness=1,
                             highlightbackground=COLORS["border"])
            empty.pack(fill="x", ipady=10)
            tk.Label(empty,
                     text=f"  {day} {self.AR_MONTHS[self.cur_month]} {self.cur_year} — لا يوجد اختبارات",
                     font=("Segoe UI",10),
                     bg="#F8FAFC", fg="#94A3B8",
                     anchor="e").pack(fill="x", padx=16)
            return

        # بانل داكن
        panel = tk.Frame(self.detail_outer, bg="#0F172A")
        panel.pack(fill="x")

        # Header
        hdr_f = tk.Frame(panel, bg="#0F172A")
        hdr_f.pack(fill="x", padx=16, pady=(12,8))

        try:
            d_obj  = datetime(self.cur_year, self.cur_month, day)
            day_ar = ARABIC_DAYS.get(d_obj.strftime("%A"),"")
        except Exception:
            day_ar = ""

        tk.Label(hdr_f,
                 text=f"اختبارات {day_ar} {day} {self.AR_MONTHS[self.cur_month]} {self.cur_year}",
                 font=("Segoe UI",11,"bold"),
                 bg="#0F172A", fg="#F1F5F9",
                 anchor="e").pack(side="right")

        count_lbl = f"{len(exams)} اختبار"
        if len(exams) >= 2:
            count_lbl += " · يوم مزدحم"
        tk.Label(hdr_f, text=count_lbl,
                 font=("Segoe UI",9),
                 bg="#0F172A", fg="#475569",
                 anchor="w").pack(side="left")

        # فاصل
        tk.Frame(panel, bg="#1E293B", height=1).pack(fill="x")

        # صفوف الاختبارات
        for exam in sorted(exams, key=lambda x: x["start_time"]):
            dept   = exam.get("department","")
            _, _, brd_c = self.DEPT_COLORS.get(dept, self.DEFAULT_COLOR)

            row = tk.Frame(panel, bg="#1E293B")
            row.pack(fill="x", padx=12, pady=3,
                     ipadx=0, ipady=6)

            # ترتيب pack الصحيح لـ tkinter RTL:
            # نحزم side=right أولاً، ثم side=left، ثم expand=True

            # 1. شريط لوني — أقصى يمين
            tk.Frame(row, bg=brd_c, width=4).pack(
                side="right", fill="y")

            # 2. معلومات المادة — يمين (expand يملأ الباقي)
            info_f = tk.Frame(row, bg="#1E293B")
            info_f.pack(side="right", fill="both",
                        expand=True, padx=(0,8))

            tk.Label(info_f, text=exam["course_name"],
                     font=("Segoe UI",11,"bold"),
                     bg="#1E293B", fg="#F1F5F9",
                     anchor="e").pack(fill="x", pady=(6,1))
            meta = exam.get("doctor_name","")
            if dept:
                meta += f"  ·  {dept}"
            tk.Label(info_f, text=meta,
                     font=("Segoe UI",9),
                     bg="#1E293B", fg="#475569",
                     anchor="e").pack(fill="x")
            notes = str(exam.get("notes","") or "").strip()
            if notes:
                tk.Label(info_f, text=f"📝 {notes[:40]}",
                         font=("Segoe UI",8),
                         bg="#1E293B", fg="#F59E0B",
                         anchor="e").pack(fill="x", pady=(2,0))
            tk.Frame(info_f, height=6, bg="#1E293B").pack()

            # 3. وقت الاختبار — يسار
            try:
                sh = int(exam["start_time"].split(":")[0])*60 +                      int(exam["start_time"].split(":")[1])
                eh = int(exam["end_time"].split(":")[0])  *60 +                      int(exam["end_time"].split(":")[1])
                dur   = eh - sh
                dur_s = ("ساعة" if dur==60 else
                         "ساعتان" if dur==120 else
                         f"{dur//60} ساعات")
            except Exception:
                dur_s = ""

            time_f = tk.Frame(row, bg="#1E293B", width=110)
            time_f.pack(side="left", fill="y")
            time_f.pack_propagate(False)
            tk.Label(time_f,
                     text=f"{exam['start_time']}",
                     font=("Segoe UI",13,"bold"),
                     bg="#1E293B", fg="#60A5FA",
                     anchor="center").pack(fill="x", pady=(10,0))
            tk.Label(time_f,
                     text=f"– {exam['end_time']}",
                     font=("Segoe UI",11),
                     bg="#1E293B", fg="#3B82F6",
                     anchor="center").pack(fill="x")
            tk.Label(time_f, text=dur_s,
                     font=("Segoe UI",8),
                     bg="#1E293B", fg="#334155",
                     anchor="center").pack(fill="x")

            # 4. القاعة — أقصى يسار
            hall_f = tk.Frame(row, bg="#0F172A", width=70)
            hall_f.pack(side="left", fill="y")
            hall_f.pack_propagate(False)
            tk.Label(hall_f, text=exam["hall_name"],
                     font=("Segoe UI",14,"bold"),
                     bg="#0F172A", fg="#34D399",
                     anchor="center").pack(expand=True, fill="both")

        tk.Frame(panel, height=4, bg="#0F172A").pack()

    # ════════════════════════════════════════════
    def _is_running(self, exam):
        try:
            today = datetime.now()
            if exam["exam_date"] != today.strftime("%Y-%m-%d"):
                return False
            nm = today.hour*60 + today.minute
            sh = int(exam["start_time"].split(":")[0])*60 + int(exam["start_time"].split(":")[1])
            eh = int(exam["end_time"].split(":")[0])  *60 + int(exam["end_time"].split(":")[1])
            return sh <= nm < eh
        except Exception:
            return False

    def _prev(self):
        self.cur_month -= 1
        if self.cur_month < 1:
            self.cur_month = 12
            self.cur_year -= 1
        self._load()

    def _next(self):
        self.cur_month += 1
        if self.cur_month > 12:
            self.cur_month = 1
            self.cur_year += 1
        self._load()



# ─────────────────────────────────────────
#  صفحة إدارة المستخدمين (Admin فقط)
# ─────────────────────────────────────────

class UsersPage:
    def __init__(self, parent, user_data, dashboard=None):
        self.parent    = parent
        self.user_data = user_data
        self.dashboard = dashboard
        self._build()
        self._load()

    def _build(self):
        hdr = make_page_header(self.parent, "👤  إدارة المستخدمين")
        tk.Button(hdr, text="🔄  تحديث", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white", relief="flat",
                  cursor="hand2", padx=12, pady=6,
                  command=self._load).pack(side="left", padx=20, pady=15)

        # نموذج إضافة مستخدم
        form_f = tk.Frame(self.parent, bg=COLORS["card"],
                          highlightthickness=1, highlightbackground=COLORS["border"])
        form_f.pack(fill="x", padx=20, pady=12, ipady=8)
        tk.Label(form_f, text="➕  إضافة مستخدم جديد",
                 font=FONTS["label"], bg=COLORS["card"],
                 fg=COLORS["text_dark"]).pack(anchor="e", padx=16, pady=(8, 4))

        row = tk.Frame(form_f, bg=COLORS["card"])
        row.pack(fill="x", padx=16, pady=(0, 8))

        def _entry(placeholder, w=18, show=""):
            e = tk.Entry(row, font=FONTS["input"], bg=COLORS["input_bg"],
                         relief="flat", justify="right", width=w,
                         highlightthickness=1,
                         highlightbackground=COLORS["border"],
                         show=show)
            e.insert(0, placeholder)
            e.config(fg=COLORS["text_gray"])

            def fi(ev, ent=e, ph=placeholder):
                if ent.get() == ph:
                    ent.delete(0, tk.END)
                    ent.config(fg=COLORS["text_dark"], show=show)

            def fo(ev, ent=e, ph=placeholder):
                if not ent.get():
                    ent.insert(0, ph)
                    ent.config(fg=COLORS["text_gray"], show="")

            e.bind("<FocusIn>",  fi)
            e.bind("<FocusOut>", fo)
            e.pack(side="right", padx=(0, 8), ipady=7)
            return e

        self.e_name  = _entry("الاسم الكامل",     22)
        self.e_user  = _entry("اسم المستخدم",     16)
        self.e_pass  = _entry("كلمة المرور",      16, show="●")

        self.combo_role = ttk.Combobox(row, values=["موظف", "مدير"],
                                        font=FONTS["input"], state="readonly",
                                        justify="right", width=10)
        self.combo_role.current(0)
        self.combo_role.pack(side="right", padx=(0, 8), ipady=7)

        tk.Button(row, text="✔  إضافة", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white", relief="flat",
                  cursor="hand2", padx=12, pady=8,
                  command=self._add_user).pack(side="right")

        # جدول المستخدمين
        tf = tk.Frame(self.parent, bg=COLORS["card"],
                      highlightthickness=1, highlightbackground=COLORS["border"])
        tf.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        style = ttk.Style()
        style.configure("U.Treeview",
                        background=COLORS["card"],
                        foreground=COLORS["text_dark"],
                        fieldbackground=COLORS["card"],
                        font=FONTS["table"], rowheight=36)
        style.configure("U.Treeview.Heading",
                        background=COLORS["primary"], foreground="white",
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("U.Treeview",
                  background=[("selected", COLORS["primary"])],
                  foreground=[("selected", "white")])

        cols = ("id", "username", "full_name", "role", "created_at")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings",
                                  style="U.Treeview", selectmode="browse")
        for cid, heading, width in [
            ("id","#",40),("username","اسم المستخدم",140),
            ("full_name","الاسم الكامل",180),
            ("role","الدور",90),("created_at","تاريخ الإنشاء",130)]:
            self.tree.heading(cid, text=heading)
            self.tree.column(cid, width=width, anchor="center")

        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        af = tk.Frame(self.parent, bg=COLORS["bg"])
        af.pack(fill="x", padx=20, pady=(0, 15))
        tk.Button(af, text="🗑  حذف المحدد", font=FONTS["button"],
                  bg=COLORS["error"], fg="white", relief="flat",
                  cursor="hand2", padx=15, pady=8,
                  command=self._delete_user).pack(side="right")

    def _load(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        role_map = {"admin": "مدير", "staff": "موظف"}
        for u in database.get_all_users():
            self.tree.insert("", "end", iid=str(u["id"]),
                             values=(u["id"], u["username"], u["full_name"],
                                     role_map.get(u["role"], u["role"]),
                                     u["created_at"]))

    def _add_user(self):
        ph_name = "الاسم الكامل"
        ph_user = "اسم المستخدم"
        ph_pass = "كلمة المرور"

        name     = self.e_name.get().strip()
        username = self.e_user.get().strip()
        password = self.e_pass.get().strip()
        role_ar  = self.combo_role.get()
        role     = "admin" if role_ar == "مدير" else "staff"

        # تجاهل placeholder
        if name == ph_name:     name = ""
        if username == ph_user: username = ""
        if password == ph_pass: password = ""

        if not all([name, username, password]):
            messagebox.showwarning("تنبيه", "يرجى تعبئة جميع الحقول")
            return

        ok = database.add_user(username, password, name, role)
        if ok:
            self._load()
            # تنظيف الحقول
            for e, ph in [(self.e_name,ph_name),(self.e_user,ph_user),(self.e_pass,ph_pass)]:
                e.delete(0, tk.END)
                e.insert(0, ph)
                e.config(fg=COLORS["text_gray"])
            if self.dashboard:
                self.dashboard.toast(f"تم إضافة المستخدم {name}", "success")
        else:
            messagebox.showerror("خطأ", "اسم المستخدم موجود مسبقاً")

    def _delete_user(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("تنبيه", "يرجى تحديد مستخدم")
            return
        uid = int(sel[0])
        if uid == self.user_data.get("id"):
            messagebox.showwarning("تنبيه", "لا يمكنك حذف حسابك الحالي")
            return
        if messagebox.askyesno("تأكيد", "هل تريد حذف هذا المستخدم نهائياً؟"):
            database.delete_user(uid)
            self._load()
            if self.dashboard:
                self.dashboard.toast("تم حذف المستخدم", "info")




# ─────────────────────────────────────────
#  نافذة التنبيهات
# ─────────────────────────────────────────

class AlertsWindow:
    """نافذة تُعرض عند الفتح إذا كان هناك اختبارات خلال 24 ساعة."""
    def __init__(self, root, alerts: list):
        self.win = tk.Toplevel(root)
        self.win.title("تنبيه — اختبارات قادمة")
        self.win.configure(bg=COLORS["card"])
        self.win.grab_set()
        self.win.resizable(False, False)
        w, h = 540, 420
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        self.win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self._build(alerts)

    def _build(self, alerts):
        # شريط تحذيري
        hdr = tk.Frame(self.win, bg="#D69E2E", height=60)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="⚠  اختبارات خلال الـ 24 ساعة القادمة",
                 font=("Segoe UI", 13, "bold"),
                 bg="#D69E2E", fg="white").pack(expand=True)

        # قائمة التنبيهات
        outer = tk.Frame(self.win, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=16, pady=12)

        for a in alerts:
            h, m = a["diff_h"], a["diff_m"]
            if h == 0:
                when_text = f"بعد {m} دقيقة"
                bg_card   = "#FFF5F5"
                fg_when   = COLORS["error"]
            elif h < 3:
                when_text = f"بعد {h} ساعة و{m} دقيقة"
                bg_card   = "#FFFBEB"
                fg_when   = COLORS["warning"]
            else:
                when_text = f"بعد {h} ساعة"
                bg_card   = "#F0FFF4"
                fg_when   = COLORS["success"]

            card = tk.Frame(outer, bg=bg_card,
                            highlightthickness=1,
                            highlightbackground=COLORS["border"])
            card.pack(fill="x", pady=4, ipady=8)

            tk.Label(card, text=a["course_name"],
                     font=("Segoe UI", 11, "bold"),
                     bg=bg_card, fg=COLORS["text_dark"],
                     anchor="e").pack(fill="x", padx=14, pady=(8,2))

            info_row = tk.Frame(card, bg=bg_card)
            info_row.pack(fill="x", padx=14, pady=(0,4))
            tk.Label(info_row, text=f"🏛 {a['hall_name']}",
                     font=FONTS["small"], bg=bg_card,
                     fg=COLORS["text_gray"]).pack(side="right")
            tk.Label(info_row, text=f"🕐 {a['start_time']} – {a['end_time']}",
                     font=FONTS["small"], bg=bg_card,
                     fg=COLORS["text_gray"]).pack(side="right", padx=(0,12))
            tk.Label(info_row, text=a.get("doctor_name",""),
                     font=FONTS["small"], bg=bg_card,
                     fg=COLORS["text_gray"]).pack(side="right", padx=(0,12))
            tk.Label(info_row, text=when_text,
                     font=("Segoe UI", 10, "bold"),
                     bg=bg_card, fg=fg_when).pack(side="left")

        # زر الإغلاق
        tk.Button(self.win, text="حسناً  ✔",
                  font=FONTS["button"], bg=COLORS["primary"],
                  fg="white", relief="flat", cursor="hand2",
                  padx=30, pady=10,
                  command=self.win.destroy).pack(pady=(0,16))


# ─────────────────────────────────────────
#  البحث العالمي Ctrl+K
# ─────────────────────────────────────────

class GlobalSearchWindow:
    """نافذة بحث سريع تفتح بـ Ctrl+K."""
    def __init__(self, root):
        self.win = tk.Toplevel(root)
        self.win.title("بحث سريع")
        self.win.configure(bg=COLORS["card"])
        self.win.grab_set()
        self.win.resizable(False, False)
        w, h = 560, 480
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        self.win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self._build()
        self.entry_q.focus_set()

    def _build(self):
        # حقل البحث
        sf = tk.Frame(self.win, bg=COLORS["primary"], padx=2, pady=2)
        sf.pack(fill="x")
        inner = tk.Frame(sf, bg=COLORS["card"])
        inner.pack(fill="x")
        tk.Label(inner, text="🔍", font=("Segoe UI Emoji", 14),
                 bg=COLORS["card"]).pack(side="right", padx=(12,4), pady=10)
        self.entry_q = tk.Entry(inner, font=("Segoe UI", 13),
                                bg=COLORS["card"], fg=COLORS["text_dark"],
                                relief="flat", justify="right",
                                insertbackground=COLORS["primary"])
        self.entry_q.pack(fill="x", side="right", expand=True, ipady=12, padx=(0,4))
        tk.Label(inner, text="Ctrl+K", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="left", padx=10)
        self.entry_q.bind("<KeyRelease>", lambda e: self._search())
        self.entry_q.bind("<Escape>",     lambda e: self.win.destroy())

        # نتائج
        tf = tk.Frame(self.win, bg=COLORS["card"])
        tf.pack(fill="both", expand=True, padx=1, pady=(0,1))

        style = ttk.Style()
        style.configure("GS.Treeview",
                        background=COLORS["card"],
                        foreground=COLORS["text_dark"],
                        fieldbackground=COLORS["card"],
                        font=FONTS["table"], rowheight=36)
        style.configure("GS.Treeview.Heading",
                        background="#F7FAFC",
                        foreground=COLORS["text_dark"],
                        font=("Segoe UI", 9, "bold"), relief="flat")

        cols = ("course","doctor","hall","date","time","status")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings",
                                  style="GS.Treeview", selectmode="browse")
        for cid, heading, width in [
            ("course","المادة",180),("doctor","الدكتور",120),
            ("hall","القاعة",90),("date","التاريخ",95),
            ("time","الوقت",100),("status","الحالة",80)]:
            self.tree.heading(cid, text=heading)
            self.tree.column(cid, width=width, anchor="center")

        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        self.lbl_hint = tk.Label(self.win, text="ابدأ الكتابة للبحث...",
                                  font=FONTS["small"],
                                  bg=COLORS["card"], fg=COLORS["text_gray"])
        self.lbl_hint.pack(pady=8)

    def _search(self):
        q = self.entry_q.get().strip()
        for item in self.tree.get_children():
            self.tree.delete(item)

        if len(q) < 2:
            self.lbl_hint.config(text="ابدأ الكتابة للبحث (حرفان على الأقل)...")
            return

        try:
            exams = database.get_exams_full()
        except Exception:
            return

        status_map = {"scheduled": "✅ مجدول", "completed": "✔ منتهي", "cancelled": "✖ ملغي"}
        results = [
            e for e in exams
            if q in str(e.get("course_name",""))
            or q in str(e.get("doctor_name",""))
            or q in str(e.get("hall_name",""))
            or q in str(e.get("exam_date",""))
            or q in str(e.get("department",""))
        ]

        for e in results[:50]:
            self.tree.insert("", "end", values=(
                e["course_name"],
                e.get("doctor_name",""),
                e["hall_name"],
                e["exam_date"],
                f'{e["start_time"]}–{e["end_time"]}',
                status_map.get(e["status"], e["status"]),
            ))

        count = len(results)
        self.lbl_hint.config(
            text=f"تم العثور على {count} نتيجة" if count else "لا توجد نتائج",
            fg=COLORS["text_dark"] if count else COLORS["error"]
        )


# ─────────────────────────────────────────
#  صفحة استيراد Excel
# ─────────────────────────────────────────

class ImportExcelPage:
    """استيراد قائمة اختبارات من ملف Excel."""
    def __init__(self, parent, user_data, dashboard=None):
        self.parent    = parent
        self.dashboard = dashboard
        self._build()

    def _build(self):
        hdr = make_page_header(self.parent, "📥  استيراد من Excel")

        # بطاقة الإرشادات
        guide = tk.Frame(self.parent, bg=COLORS["stat_bg"],
                         highlightthickness=1, highlightbackground=COLORS["border"])
        guide.pack(fill="x", padx=20, pady=12, ipady=10)

        tk.Label(guide, text="📋  تنسيق الملف المطلوب",
                 font=FONTS["label"], bg=COLORS["stat_bg"],
                 fg=COLORS["stat_fg"]).pack(anchor="e", padx=16, pady=(10,4))

        cols_info = "القسم  |  المادة  |  الدكتور  |  القاعة  |  التاريخ (YYYY-MM-DD)  |  من (HH:MM)  |  إلى (HH:MM)"
        tk.Label(guide, text=cols_info,
                 font=("Segoe UI", 9), bg=COLORS["stat_bg"],
                 fg=COLORS["text_dark"]).pack(anchor="e", padx=16)
        tk.Label(guide,
                 text="• الصف الأول يجب أن يحتوي على رؤوس الأعمدة بالأسماء أعلاه\n• يتم فحص التعارضات وأيام العطل تلقائياً\n• القاعات والمواد غير الموجودة تُضاف تلقائياً",
                 font=("Segoe UI", 9), bg=COLORS["stat_bg"],
                 fg=COLORS["text_gray"], justify="right").pack(anchor="e", padx=16, pady=(4,10))

        # زر التحميل
        btn_frame = tk.Frame(self.parent, bg=COLORS["bg"])
        btn_frame.pack(fill="x", padx=20, pady=8)

        browse_btn = tk.Button(btn_frame, text="📂  اختر ملف Excel",
                               font=FONTS["button"], bg=COLORS["primary"],
                               fg="white", relief="flat", cursor="hand2",
                               padx=25, pady=12, command=self._browse)
        browse_btn.pack(side="right")
        browse_btn.bind("<Enter>", lambda e: browse_btn.config(bg=COLORS["primary_dark"]))
        browse_btn.bind("<Leave>", lambda e: browse_btn.config(bg=COLORS["primary"]))

        self.lbl_file = tk.Label(btn_frame, text="لم يُختر ملف بعد",
                                  font=FONTS["small"], bg=COLORS["bg"],
                                  fg=COLORS["text_gray"])
        self.lbl_file.pack(side="right", padx=12)

        # نتائج الاستيراد
        res_frame = tk.Frame(self.parent, bg=COLORS["card"],
                             highlightthickness=1, highlightbackground=COLORS["border"])
        res_frame.pack(fill="both", expand=True, padx=20, pady=(0,15))

        tk.Label(res_frame, text="نتائج الاستيراد",
                 font=FONTS["label"], bg=COLORS["card"],
                 fg=COLORS["text_dark"]).pack(anchor="e", padx=16, pady=(12,6))

        # كروت الإحصاء
        cards_row = tk.Frame(res_frame, bg=COLORS["card"])
        cards_row.pack(fill="x", padx=16, pady=(0,10))

        self.lbl_imported = self._stat_card(cards_row, "0", "تم استيرادها", COLORS["success"])
        self.lbl_skipped  = self._stat_card(cards_row, "0", "تم تجاوزها",   COLORS["warning"])
        self.lbl_errors_n = self._stat_card(cards_row, "0", "أخطاء",        COLORS["error"])

        # صندوق الأخطاء
        tk.Label(res_frame, text="تفاصيل التجاوزات والأخطاء:",
                 font=FONTS["small"], bg=COLORS["card"],
                 fg=COLORS["text_gray"]).pack(anchor="e", padx=16)

        self.txt_errors = tk.Text(res_frame, font=("Segoe UI", 9),
                                   bg=COLORS["input_bg"], fg=COLORS["text_dark"],
                                   relief="flat", height=10,
                                   highlightthickness=1,
                                   highlightbackground=COLORS["border"])
        self.txt_errors.pack(fill="both", expand=True, padx=16, pady=(4,16))

    def _stat_card(self, parent, val, lbl, color):
        f = tk.Frame(parent, bg=COLORS["bg"],
                     highlightthickness=1, highlightbackground=COLORS["border"])
        f.pack(side="right", expand=True, fill="x", padx=(0,8), ipady=6)
        n = tk.Label(f, text=val, font=FONTS["stat_n"],
                     bg=COLORS["bg"], fg=color)
        n.pack()
        tk.Label(f, text=lbl, font=FONTS["stat_l"],
                 bg=COLORS["bg"], fg=COLORS["text_gray"]).pack(pady=(0,4))
        return n

    def _browse(self):
        filepath = filedialog.askopenfilename(
            title="اختر ملف Excel",
            filetypes=[("Excel Files","*.xlsx *.xls"),("All Files","*.*")]
        )
        if not filepath:
            return

        self.lbl_file.config(text=os.path.basename(filepath),
                              fg=COLORS["text_dark"])
        self.txt_errors.delete("1.0", tk.END)
        self.txt_errors.insert("1.0", "جاري الاستيراد...")
        self.parent.update()

        result = database.import_from_excel(
            filepath, created_by_user_id=self.user_data.get("id"))

        self.lbl_imported.config(text=str(result["imported"]))
        self.lbl_skipped.config(text=str(result["skipped"]))
        self.lbl_errors_n.config(text=str(len(result["errors"])))

        self.txt_errors.delete("1.0", tk.END)
        if result["errors"]:
            self.txt_errors.insert("1.0", "\n".join(result["errors"]))
        else:
            self.txt_errors.insert("1.0", "✔ لا يوجد أخطاء")

        if result["imported"] > 0 and self.dashboard:
            self.dashboard.toast(
                f"تم استيراد {result['imported']} اختبار بنجاح", "success")
        elif result["imported"] == 0:
            if self.dashboard:
                self.dashboard.toast("لم يُستورد شيء — تحقق من الأخطاء", "warning")


# ─────────────────────────────────────────
#  صفحة إدارة العطل
# ─────────────────────────────────────────

class HolidaysPage:
    """إدارة العطل الرسمية والمخصصة."""
    def __init__(self, parent, user_data, dashboard=None):
        self.parent    = parent
        self.dashboard = dashboard
        self._build()

    def _build(self):
        hdr = make_page_header(self.parent, "🗓  إدارة العطل الرسمية")
        tk.Button(hdr, text="🔄  تحديث", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white", relief="flat",
                  cursor="hand2", padx=12, pady=6,
                  command=self._load).pack(side="left", padx=20, pady=15)

        # العطل الثابتة (معلومات فقط)
        fixed_f = tk.Frame(self.parent, bg=COLORS["stat_bg"],
                           highlightthickness=1, highlightbackground=COLORS["border"])
        fixed_f.pack(fill="x", padx=20, pady=10, ipady=8)
        tk.Label(fixed_f, text="📌  العطل الرسمية الثابتة (لا يمكن تعديلها)",
                 font=FONTS["label"], bg=COLORS["stat_bg"],
                 fg=COLORS["stat_fg"]).pack(anchor="e", padx=16, pady=(8,4))
        fixed_info = (
            "\xe2\x80\xa2 \xd8\xa3\xd9\x8a\xd8\xa7\xd9\x85 \xd8\xa7\xd9\x84\xd8\xac\xd9\x85\xd8\xb9\xd8\xa9 \xd9\x88\xd8\xa7\xd9\x84\xd8\xb3\xd8\xa8\xd8\xaa \xe2\x80\x94 \xd8\xa5\xd8\xac\xd8\xa7\xd8\xb2\xd8\xa9 \xd8\xa3\xd8\xb3\xd8\xa8\xd9\x88\xd8\xb9\xd9\x8a\xd8\xa9\\n"
            "\xe2\x80\xa2 22 \xd9\x81\xd8\xa8\xd8\xb1\xd8\xa7\xd9\x8a\xd8\xb1 \xe2\x80\x94 \xd9\x8a\xd9\x88\xd9\x85 \xd8\xa7\xd9\x84\xd8\xaa\xd8\xa3\xd8\xb3\xd9\x8a\xd8\xb3 \xd8\xa7\xd9\x84\xd8\xb3\xd8\xb9\xd9\x88\xd8\xaf\xd9\x8a\\n"
            "\xe2\x80\xa2 23 \xd8\xb3\xd8\xa8\xd8\xaa\xd9\x85\xd8\xa8\xd8\xb1 \xe2\x80\x94 \xd8\xa7\xd9\x84\xd9\x8a\xd9\x88\xd9\x85 \xd8\xa7\xd9\x84\xd9\x88\xd8\xb7\xd9\x86\xd9\x8a \xd8\xa7\xd9\x84\xd8\xb3\xd8\xb9\xd9\x88\xd8\xaf\xd9\x8a"
        )
        tk.Label(fixed_f, text=fixed_info,
                 font=("Segoe UI", 9), bg=COLORS["stat_bg"],
                 fg=COLORS["text_dark"], justify="right").pack(anchor="e", padx=16, pady=(0,10))

        # نموذج إضافة عطلة
        add_f = tk.Frame(self.parent, bg=COLORS["card"],
                         highlightthickness=1, highlightbackground=COLORS["border"])
        add_f.pack(fill="x", padx=20, pady=(0,10), ipady=8)
        tk.Label(add_f, text="➕  إضافة عطلة مخصصة",
                 font=FONTS["label"], bg=COLORS["card"],
                 fg=COLORS["text_dark"]).pack(anchor="e", padx=16, pady=(10,6))

        row = tk.Frame(add_f, bg=COLORS["card"])
        row.pack(fill="x", padx=16, pady=(0,10))

        # اسم العطلة
        self.e_name = tk.Entry(row, font=FONTS["input"],
                               bg=COLORS["input_bg"], fg=COLORS["text_dark"],
                               relief="flat", justify="right", width=28,
                               highlightthickness=1, highlightbackground=COLORS["border"])
        self.e_name.insert(0, "مثال: إجازة منتصف الفصل")
        self.e_name.config(fg=COLORS["text_gray"])
        self.e_name.bind("<FocusIn>", lambda e: (
            self.e_name.delete(0,"end") if self.e_name.get().startswith("مثال") else None,
            self.e_name.config(fg=COLORS["text_dark"])
        ))
        self.e_name.pack(side="right", ipady=8, padx=(0,8))

        # اختيار التاريخ — سنة/شهر/يوم
        df = tk.Frame(row, bg=COLORS["card"])
        df.pack(side="right", padx=(0,8))

        now = datetime.now()
        years_list = [str(now.year), str(now.year+1)]
        self.cb_year = ttk.Combobox(df, values=years_list, width=7,
                                     font=FONTS["input"], state="readonly", justify="right")
        self.cb_year.current(0)
        self.cb_year.pack(side="right", padx=(0,4), ipady=6)

        months_list = list(MONTHS.keys())
        self.cb_month = ttk.Combobox(df, values=months_list, width=10,
                                      font=FONTS["input"], state="readonly", justify="right")
        self.cb_month.current(now.month - 1)
        self.cb_month.pack(side="right", padx=(0,4), ipady=6)
        self.cb_month.bind("<<ComboboxSelected>>", self._update_days)

        days_list = [str(d) for d in range(1, 32)]
        self.cb_day = ttk.Combobox(df, values=days_list, width=5,
                                    font=FONTS["input"], state="readonly", justify="right")
        self.cb_day.current(now.day - 1)
        self.cb_day.pack(side="right", ipady=6)

        add_btn = tk.Button(row, text="✔  إضافة",
                            font=FONTS["button"], bg=COLORS["primary"],
                            fg="white", relief="flat", cursor="hand2",
                            padx=14, pady=8, command=self._add_holiday)
        add_btn.pack(side="right")

        # جدول العطل المخصصة
        tf = tk.Frame(self.parent, bg=COLORS["card"],
                      highlightthickness=1, highlightbackground=COLORS["border"])
        tf.pack(fill="both", expand=True, padx=20, pady=(0,15))

        style = ttk.Style()
        style.configure("H.Treeview",
                        background=COLORS["card"], foreground=COLORS["text_dark"],
                        fieldbackground=COLORS["card"],
                        font=FONTS["table"], rowheight=36)
        style.configure("H.Treeview.Heading",
                        background=COLORS["primary"], foreground="white",
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("H.Treeview",
                  background=[("selected", COLORS["primary"])],
                  foreground=[("selected", "white")])

        cols = ("date","name","day")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings",
                                  style="H.Treeview", selectmode="browse")
        for cid, heading, width in [
            ("date","التاريخ",130),("name","اسم العطلة",300),("day","اليوم",100)]:
            self.tree.heading(cid, text=heading)
            self.tree.column(cid, width=width, anchor="center")

        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        af = tk.Frame(self.parent, bg=COLORS["bg"])
        af.pack(fill="x", padx=20, pady=(0,15))
        tk.Button(af, text="🗑  حذف المحدد", font=FONTS["button"],
                  bg=COLORS["error"], fg="white", relief="flat",
                  cursor="hand2", padx=15, pady=8,
                  command=self._delete).pack(side="right")

        self._load()

    def _update_days(self, event=None):
        m = MONTHS.get(self.cb_month.get(), 1)
        try:
            y = int(self.cb_year.get())
        except Exception:
            y = datetime.now().year
        days = calendar.monthrange(y, m)[1]
        self.cb_day["values"] = [str(d) for d in range(1, days+1)]
        if int(self.cb_day.get() or 1) > days:
            self.cb_day.current(days-1)

    def _add_holiday(self):
        name = self.e_name.get().strip()
        if not name or name.startswith("مثال"):
            messagebox.showwarning("تنبيه", "يرجى إدخال اسم العطلة")
            return
        try:
            y = int(self.cb_year.get())
            m = MONTHS[self.cb_month.get()]
            d = int(self.cb_day.get())
            date_str = f"{y}-{m:02d}-{d:02d}"
        except Exception:
            messagebox.showwarning("تنبيه", "تاريخ غير صالح")
            return

        ok = database.add_custom_holiday(date_str, name)
        if ok:
            self._load()
            self.e_name.delete(0, "end")
            if self.dashboard:
                self.dashboard.toast(f"تمت إضافة العطلة: {name}", "success")
        else:
            messagebox.showwarning("تنبيه", "العطلة موجودة مسبقاً")

    def _load(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for h in database.get_custom_holidays():
            try:
                day_ar = ARABIC_DAYS.get(
                    datetime.strptime(h["date"], "%Y-%m-%d").strftime("%A"), "")
            except Exception:
                day_ar = ""
            self.tree.insert("", "end", iid=h["date"],
                             values=(h["date"], h["name"], day_ar))

    def _delete(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("تنبيه", "يرجى تحديد عطلة")
            return
        date_str = sel[0]
        if messagebox.askyesno("تأكيد", f"حذف عطلة {date_str}؟"):
            database.remove_custom_holiday(date_str)
            self._load()
            if self.dashboard:
                self.dashboard.toast("تم حذف العطلة", "info")



# ─────────────────────────────────────────
#  نافذة إشعار الحجز (Booking Slip)
# ─────────────────────────────────────────

class BookingSlipWindow:
    """
    نافذة إشعار الحجز الاحترافية — تصميم بطاقة تذكرة
    مع هيدر الجامعة وتنبيه الحضور.
    """

    # ── ألوان التصميم ─────────────────────────────
    S = {
        "uni_bg":       "#064E3B",
        "uni_text":     "#FFFFFF",
        "uni_sub":      "rgba(255,255,255,0.6)",
        "success_bg":   "#059669",
        "success_dark": "#047857",
        "card_bg":      "#FFFFFF",
        "hall_bg":      "#F0FDF4",
        "hall_fg":      "#064E3B",
        "hall_icon":    "#059669",
        "doc_bg":       "#EFF6FF",
        "doc_fg":       "#1E3A5F",
        "doc_icon":     "#1D4ED8",
        "info_bg":      "#F8FAFC",
        "info_brd":     "#E5E7EB",
        "warn_bg":      "#FFF7ED",
        "warn_brd":     "#FDE68A",
        "warn_icon":    "#D97706",
        "warn_fg":      "#92400E",
        "btn_print":    "#1D4ED8",
        "btn_print_hv": "#1E40AF",
        "btn_pdf":      "#059669",
        "btn_pdf_hv":   "#047857",
        "btn_close_bg": "#F3F4F6",
        "btn_close_fg": "#6B7280",
        "text_dark":    "#1F2937",
        "text_gray":    "#6B7280",
        "text_light":   "#9CA3AF",
        "primary":      "#064E3B",
        "time_green":   "#059669",
        "dashed":       "#E5E7EB",
    }

    def __init__(self, root, exam: dict):
        self.exam = exam
        self.win  = tk.Toplevel(root)
        self.win.title("إشعار الحجز")
        self.win.configure(bg=self.S["card_bg"])
        self.win.grab_set()
        self.win.resizable(False, False)
        self.win.overrideredirect(False)

        notes_txt = str(self.exam.get("notes", "") or "").strip()
        extra_h = 60 if notes_txt else 0
        w, h = 460, 750 + extra_h
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        self.win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        self._build()

    def _build(self):
        e = self.exam
        notes_txt = str(e.get("notes", "") or "").strip()
        BG = self.S["card_bg"]

        # ── ① هيدر الجامعة (أخضر غامق) ───────────────
        uni = tk.Frame(self.win, bg=self.S["uni_bg"])
        uni.pack(fill="x")

        uni_inner = tk.Frame(uni, bg=self.S["uni_bg"])
        uni_inner.pack(fill="x", padx=20, pady=10)

        # شعار الجامعة الحقيقي
        self._slip_logo = None
        if logo_utils:
            try:
                self._slip_logo = logo_utils.get_logo_slip()
            except Exception:
                pass

        if self._slip_logo:
            tk.Label(uni_inner, image=self._slip_logo,
                     bg=self.S["uni_bg"]).pack(side="right", padx=(0, 10))
        else:
            logo_f = tk.Frame(uni_inner, bg="#0B3D2E", width=38, height=38)
            logo_f.pack(side="right", padx=(0, 10))
            logo_f.pack_propagate(False)
            tk.Label(logo_f, text="🏛",
                     font=("Segoe UI Emoji", 16),
                     bg="#0B3D2E", fg="white").place(relx=0.5, rely=0.5, anchor="center")

        txt_f = tk.Frame(uni_inner, bg=self.S["uni_bg"])
        txt_f.pack(side="right", fill="x")
        tk.Label(txt_f, text="جامعة الأمير سطام بن عبدالعزيز",
                 font=("Segoe UI", 11, "bold"),
                 bg=self.S["uni_bg"], fg="white",
                 anchor="e").pack(fill="x")
        tk.Label(txt_f, text="كلية إدارة الأعمال",
                 font=("Segoe UI", 9),
                 bg=self.S["uni_bg"], fg="#A7F3D0",
                 anchor="e").pack(fill="x")

        # ── ② شريط النجاح (أخضر) ─────────────────────
        success = tk.Frame(self.win, bg=self.S["success_bg"])
        success.pack(fill="x")

        sc_inner = tk.Frame(success, bg=self.S["success_bg"])
        sc_inner.pack(pady=20)

        # دائرة الصح
        check_f = tk.Frame(sc_inner, bg="#2DB87A", width=52, height=52)
        check_f.pack()
        check_f.pack_propagate(False)
        tk.Label(check_f, text="✓",
                 font=("Segoe UI", 24, "bold"),
                 bg="#2DB87A", fg="white").place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(sc_inner, text="تم الحجز بنجاح !",
                 font=("Segoe UI", 17, "bold"),
                 bg=self.S["success_bg"], fg="white").pack(pady=(8, 0))

        ref = f"EX-{str(e.get('id', 0)).zfill(4)}"
        tk.Label(sc_inner, text=f"الرقم المرجعي: {ref}",
                 font=("Segoe UI", 10),
                 bg=self.S["success_bg"], fg="#B4F0D4").pack(pady=(2, 0))

        # الدائرة البيضاء اللي تقسم البطاقة
        bridge = tk.Frame(self.win, bg=BG, height=14)
        bridge.pack(fill="x")
        oval = tk.Canvas(bridge, bg=BG, highlightthickness=0,
                         width=28, height=14)
        oval.place(relx=0.5, rely=0, anchor="n", width=28, height=14)
        oval.create_oval(-2, -14, 30, 14, fill=BG, outline=BG)

        # ── الأزرار (تُعرَّف هنا قبل body حتى يعمل side=bottom صح) ──
        tk.Frame(self.win, bg=self.S["info_brd"], height=1).pack(fill="x", side="bottom")

        btn_row = tk.Frame(self.win, bg="#F9FAFB", pady=12)
        btn_row.pack(fill="x", padx=20, side="bottom")

        # زر طباعة
        pb = tk.Button(btn_row, text="🖨  طباعة",
                       font=("Segoe UI", 10, "bold"),
                       bg=self.S["btn_print"], fg="white",
                       relief="flat", cursor="hand2",
                       padx=14, pady=9,
                       command=self._print_slip)
        pb.pack(side="right", fill="x", expand=True, padx=(0, 4))
        pb.bind("<Enter>", lambda ev: pb.config(bg=self.S["btn_print_hv"]))
        pb.bind("<Leave>", lambda ev: pb.config(bg=self.S["btn_print"]))

        # زر حفظ PDF
        db = tk.Button(btn_row, text="📄  حفظ PDF",
                       font=("Segoe UI", 10, "bold"),
                       bg=self.S["btn_pdf"], fg="white",
                       relief="flat", cursor="hand2",
                       padx=14, pady=9,
                       command=self._download_slip)
        db.pack(side="right", fill="x", expand=True, padx=(0, 4))
        db.bind("<Enter>", lambda ev: db.config(bg=self.S["btn_pdf_hv"]))
        db.bind("<Leave>", lambda ev: db.config(bg=self.S["btn_pdf"]))

        # زر إغلاق
        cb = tk.Button(btn_row, text="إغلاق",
                       font=("Segoe UI", 10),
                       bg=self.S["btn_close_bg"], fg=self.S["btn_close_fg"],
                       relief="flat", cursor="hand2",
                       padx=14, pady=9,
                       command=self.win.destroy)
        cb.pack(side="right")

        # ── ③ جسم البطاقة ─────────────────────────────
        body = tk.Frame(self.win, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(4, 8))

        # اسم المادة + القسم
        tk.Label(body, text=e.get("course_name", ""),
                 font=("Segoe UI", 16, "bold"),
                 bg=BG, fg=self.S["primary"],
                 anchor="e").pack(fill="x")
        tk.Label(body, text=e.get("department", "") or "",
                 font=("Segoe UI", 11),
                 bg=BG, fg=self.S["text_gray"],
                 anchor="e").pack(fill="x", pady=(0, 14))

        # بطاقتين: القاعة + الدكتور
        cards_row = tk.Frame(body, bg=BG)
        cards_row.pack(fill="x", pady=(0, 12))

        # بطاقة القاعة
        hall_c = tk.Frame(cards_row, bg=self.S["hall_bg"])
        hall_c.pack(side="right", fill="x", expand=True, padx=(0, 5))
        tk.Label(hall_c, text="🏛",
                 font=("Segoe UI Emoji", 16),
                 bg=self.S["hall_bg"]).pack(pady=(12, 2))
        tk.Label(hall_c, text=e.get("hall_name", "—"),
                 font=("Segoe UI", 16, "bold"),
                 bg=self.S["hall_bg"], fg=self.S["hall_fg"]).pack()
        tk.Label(hall_c, text="القاعة",
                 font=("Segoe UI", 9),
                 bg=self.S["hall_bg"], fg=self.S["text_gray"]).pack(pady=(0, 10))

        # بطاقة الدكتور
        doc_c = tk.Frame(cards_row, bg=self.S["doc_bg"])
        doc_c.pack(side="right", fill="x", expand=True, padx=(5, 0))
        tk.Label(doc_c, text="👤",
                 font=("Segoe UI Emoji", 16),
                 bg=self.S["doc_bg"]).pack(pady=(12, 2))
        doctor = e.get("doctor_name", "") or "—"
        tk.Label(doc_c, text=doctor,
                 font=("Segoe UI", 12, "bold"),
                 bg=self.S["doc_bg"], fg=self.S["doc_fg"]).pack()
        tk.Label(doc_c, text="الدكتور",
                 font=("Segoe UI", 9),
                 bg=self.S["doc_bg"], fg=self.S["text_gray"]).pack(pady=(0, 10))

        # شريط التاريخ والوقت
        info_f = tk.Frame(body, bg=self.S["info_bg"],
                          highlightthickness=1,
                          highlightbackground=self.S["info_brd"])
        info_f.pack(fill="x", pady=(0, 10))

        # التاريخ
        date_row = tk.Frame(info_f, bg=self.S["info_bg"])
        date_row.pack(fill="x", padx=14, pady=(12, 0))

        try:
            day_ar = ARABIC_DAYS.get(
                datetime.strptime(e.get("exam_date", ""), "%Y-%m-%d").strftime("%A"), "")
            dt = datetime.strptime(e.get("exam_date", ""), "%Y-%m-%d")
            ar_months = {1:"يناير",2:"فبراير",3:"مارس",4:"أبريل",5:"مايو",6:"يونيو",
                         7:"يوليو",8:"أغسطس",9:"سبتمبر",10:"أكتوبر",11:"نوفمبر",12:"ديسمبر"}
            date_display = f"{day_ar} {dt.day} {ar_months.get(dt.month,'')} {dt.year}"
        except Exception:
            date_display = e.get("exam_date", "")

        tk.Label(date_row, text=f"📅  {date_display}",
                 font=("Segoe UI", 12, "bold"),
                 bg=self.S["info_bg"], fg=self.S["text_dark"],
                 anchor="e").pack(side="right")
        tk.Label(date_row, text="التاريخ",
                 font=("Segoe UI", 10),
                 bg=self.S["info_bg"], fg=self.S["text_light"],
                 anchor="w").pack(side="left")

        # فاصل
        tk.Frame(info_f, bg=self.S["info_brd"], height=1).pack(fill="x", padx=10, pady=8)

        # الوقت
        time_row = tk.Frame(info_f, bg=self.S["info_bg"])
        time_row.pack(fill="x", padx=14, pady=(0, 12))

        start_t = e.get("start_time", "")
        end_t   = e.get("end_time", "")
        try:
            time_display = f"{to12(start_t)} — {to12(end_t)}"
        except Exception:
            time_display = f"{start_t} — {end_t}"

        tk.Label(time_row, text=f"🕐  {time_display}",
                 font=("Segoe UI", 12, "bold"),
                 bg=self.S["info_bg"], fg=self.S["time_green"],
                 anchor="e").pack(side="right")
        tk.Label(time_row, text="الوقت",
                 font=("Segoe UI", 10),
                 bg=self.S["info_bg"], fg=self.S["text_light"],
                 anchor="w").pack(side="left")

        # ── الملاحظات (لو موجودة) ─────────────────────
        if notes_txt:
            notes_frame = tk.Frame(body, bg="#FFFBEB",
                                   highlightthickness=1,
                                   highlightbackground="#FAD68E")
            notes_frame.pack(fill="x", pady=(0, 10))
            tk.Label(notes_frame, text=f"📝  {notes_txt}",
                     font=("Segoe UI", 10),
                     bg="#FFFBEB", fg="#78350F",
                     anchor="e", justify="right",
                     wraplength=380).pack(fill="x", padx=12, pady=8)

        # ── تنبيه الحضور ──────────────────────────────
        warn_f = tk.Frame(body, bg=self.S["warn_bg"],
                          highlightthickness=1,
                          highlightbackground=self.S["warn_brd"])
        warn_f.pack(fill="x", pady=(0, 12))
        warn_inner = tk.Frame(warn_f, bg=self.S["warn_bg"])
        warn_inner.pack(fill="x", padx=12, pady=8)
        tk.Label(warn_inner, text="⚠",
                 font=("Segoe UI Emoji", 14),
                 bg=self.S["warn_bg"]).pack(side="right", padx=(0, 8))
        tk.Label(warn_inner, text="يرجى الحضور قبل موعد الاختبار بـ 15 دقيقة على الأقل",
                 font=("Segoe UI", 10),
                 bg=self.S["warn_bg"], fg=self.S["warn_fg"],
                 anchor="e", justify="right",
                 wraplength=340).pack(side="right", fill="x", expand=True)

    def _get_temp_path(self):
        """مسار مؤقت للـ PDF."""
        import tempfile
        course_safe = "".join(
            c for c in self.exam.get("course_name","اختبار") if c.isalnum() or c in " _-"
        ).strip()[:20]
        tmp_dir = tempfile.gettempdir()
        return os.path.join(tmp_dir, f"إشعار_{course_safe}_{self.exam.get('exam_date','')}.pdf")

    def _print_slip(self):
        """طباعة مباشرة — يولّد PDF مؤقت ويفتحه فوراً."""
        tmp_path = self._get_temp_path()
        ok = export.generate_booking_slip(
            self.exam, tmp_path,
            university_name="جامعة الأمير سطام بن عبدالعزيز")
        if ok:
            os.startfile(tmp_path)   # يفتح المتصفح/Acrobat — اضغط طباعة من هناك
            self.win.destroy()
        else:
            messagebox.showerror("خطأ", "تعذّر إنشاء ملف PDF.")

    def _download_slip(self):
        from tkinter import filedialog
        course_safe = "".join(
            c for c in self.exam.get("course_name","اختبار") if c.isalnum() or c in " _-"
        ).strip()[:20]
        default_name = f"إشعار_{course_safe}_{self.exam.get('exam_date','')}.pdf"

        filepath = filedialog.asksaveasfilename(
            title="حفظ إشعار الحجز",
            defaultextension=".pdf",
            filetypes=[("PDF Files","*.pdf")],
            initialfile=default_name
        )
        if not filepath:
            return

        ok = export.generate_booking_slip(
            self.exam, filepath,
            university_name="جامعة الأمير سطام بن عبدالعزيز")
        if ok:
            messagebox.showinfo(
                "تم ✔",
                f"تم حفظ الإشعار بنجاح!\nيمكنك مشاركته مع الطلاب عبر واتساب أو إيميل.\n\n{filepath}"
            )
            os.startfile(filepath)
            self.win.destroy()
        else:
            messagebox.showerror("خطأ", "تعذّر إنشاء ملف PDF. تأكد من وجود خط TTF في النظام.")



if __name__ == "__main__":
    # ملاحظة أمنية: كان هنا حساب admin وهمي يفتح النظام بلا كلمة مرور.
    # نقطة الدخول الوحيدة للنظام هي main.py (شاشة تسجيل الدخول).
    print("هذا الملف جزء من النظام ولا يُشغَّل وحده.")
    print("شغّل البرنامج من:  python main.py")