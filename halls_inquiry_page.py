"""
صفحة استعلام القاعات — نسخة محسّنة
  1. شريط زمني بصري لليوم كامل (8ص–8م) يبيّن المحجوز والمتاح والمنقضي بنظرة
  2. منع الحجز في وقت مضى — بصرياً ومنطقياً
  3. أزرار حجز ذكية لا تقترح إلا فترة متاحة فعلاً
  4. حساب حالة القاعة يدمج الفترات المتداخلة بدل جمعها مرتين
  5. منتقي تاريخ لا يقبل يوماً غير موجود ولا تاريخاً ماضياً
"""

import tkinter as tk
from tkinter import ttk, messagebox
import calendar
import database
from theme import (COLORS, FONTS, MONTHS, MONTHS_REV, ARABIC_DAYS, to12)
from datetime import datetime


# ── ألوان ────────────────────────────────────────
FREE_BG, FREE_FG, FREE_BRD = "#F0FFF4", "#166534", "#86EFAC"
PART_BG, PART_FG, PART_BRD = "#FFFBEB", "#92400E", "#FCD34D"
BUSY_BG, BUSY_FG, BUSY_BRD = "#FFF1F2", "#9F1239", "#FECDD3"
BOOK_BG, BOOK_HV            = "#059669", "#047857"

# ألوان الشريط الزمني
TL_FREE   = "#BBF7D0"   # متاح
TL_BUSY   = "#F87171"   # محجوز
TL_PAST   = "#CBD5E1"   # منقضٍ
TL_TRACK  = "#F1F5F9"
TL_NOW    = "#1D4ED8"

# ألوان بطاقة الحجز (أوضح من الأبيض على الأبيض)
EX_BG, EX_BRD, EX_ACCENT = "#FEF2F2", "#FCA5A5", "#DC2626"
EX_PAST_BG, EX_PAST_BRD, EX_PAST_ACCENT = "#F1F5F9", "#CBD5E1", "#94A3B8"

DAY_START, DAY_END = 8 * 60, 20 * 60   # نطاق يوم العمل


def _to_min(t: str) -> int:
    """
    يعتمد على المحلّل الموحّد في database بدل تحليل يدوي كان
    ينهار على صيغة 12 ساعة ('9:00 AM') ويُرجع 0 صامتاً.
    """
    v = database._normalize_time(t)
    return 0 if v is None else v


def _hhmm(m: int) -> str:
    return f"{m//60:02d}:{m%60:02d}"


def _merge(spans):
    """يدمج الفترات المتداخلة — حتى لا تُحتسب الدقيقة مرتين."""
    out = []
    for s0, e0 in sorted(spans):
        if e0 <= s0:
            continue
        if out and s0 <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e0)
        else:
            out.append([s0, e0])
    return [(a, b) for a, b in out]


def _gaps(busy, lo=DAY_START, hi=DAY_END):
    """يُعيد الفجوات الفاضية داخل نطاق اليوم."""
    res, cur = [], lo
    for s0, e0 in _merge(busy):
        s0, e0 = max(s0, lo), min(e0, hi)
        if e0 <= lo or s0 >= hi:
            continue
        if cur < s0:
            res.append((cur, s0))
        cur = max(cur, e0)
    if cur < hi:
        res.append((cur, hi))
    return res


def _date_ar(ds: str) -> str:
    try:
        dt = datetime.strptime(ds, "%Y-%m-%d")
        return f"{ARABIC_DAYS.get(dt.strftime('%A'),'')} {dt.day} {MONTHS_REV.get(dt.month,'')} {dt.year}"
    except Exception:
        return ds


# ══════════════════════════════════════════════════
class HallsInquiryPage:

    def __init__(self, parent, user_data, dashboard=None):
        self.parent    = parent
        self.user_data = user_data
        self.dashboard = dashboard

        self._sel_date  = datetime.now().strftime("%Y-%m-%d")
        self._sel_hall  = None
        self._stat_var  = tk.StringVar(value="الكل")
        self._srch_var  = tk.StringVar()

        # كاش
        self._halls   = []
        self._exams   = {}       # {date_str: [rows]}
        self._iid_map = {}       # iid → hall_name

        # مانع الحلقة المفرغة
        self._selecting = False
        self._cache_at  = 0
        self._tick_job  = None

        self._build()
        self._schedule_tick()

    def _schedule_tick(self):
        """
        يعيد رسم الحالة كل دقيقة حتى يتقدّم خط "الآن" وتُعطَّل
        الفترات التي تمضي أثناء فتح الصفحة.
        """
        try:
            self._tick_job = self.parent.after(60_000, self._tick)
        except Exception:
            pass

    def _tick(self):
        try:
            # لو المستخدم انتقل لصفحة أخرى فإن لوحة التفاصيل تُدمَّر بينما يبقى
            # parent حياً — نتوقف هنا بدل إعادة بناء عناصر لم تعد موجودة.
            if not self.parent.winfo_exists() or not self._det_outer.winfo_exists():
                return
            if self._sel_date == database.today_str():
                self._fill_tree()
                if self._sel_hall:
                    self._show(self._sel_hall)
        except Exception:
            pass
        self._schedule_tick()

    # ═══════════════════════════════════════════
    #  قاعدة البيانات
    # ═══════════════════════════════════════════

    def _fetch_exams(self, date_str):
        """
        استعلام واحد مخزّن في كاش بعمر محدود.
        (النسخة السابقة كانت تحتفظ بالكاش للأبد، فتبقى حالة "متاح الآن"
         قديمة لو تُركت الصفحة مفتوحة ساعات.)
        """
        import time
        now = time.time()
        if now - getattr(self, "_cache_at", 0) > 120:
            self._exams = {}
            self._cache_at = now
        if date_str in self._exams:
            return self._exams[date_str]
        try:
            import sqlite3
            cn = sqlite3.connect(database.DB_PATH, timeout=5)
            cn.row_factory = sqlite3.Row
            rows = cn.execute("""
                SELECT e.start_time, e.end_time, e.doctor_name,
                       c.name AS course_name,
                       h.name AS hall_name
                FROM exams e
                LEFT JOIN courses c ON e.course_id = c.id
                LEFT JOIN halls   h ON e.hall_id   = h.id
                WHERE e.exam_date=? AND e.status!='cancelled'
                ORDER BY e.start_time
            """, (date_str,)).fetchall()
            cn.close()
            data = [dict(r) for r in rows]
        except Exception:
            data = []
        self._exams[date_str] = data
        return data

    def _busy_spans(self, hall_name):
        """فترات القاعة المحجوزة (مدموجة) بالدقائق."""
        ex = [e for e in self._exams.get(self._sel_date, [])
              if e.get("hall_name") == hall_name]
        return _merge([(_to_min(e["start_time"]), _to_min(e["end_time"]))
                       for e in ex])

    def _is_past_date(self):
        return self._sel_date < database.today_str()

    def _cursor_min(self):
        """
        أول دقيقة يجوز الحجز فيها ضمن اليوم المعروض.
        اليوم الحالي → الساعة الآن. المستقبل → بداية الدوام.
        """
        if self._sel_date > database.today_str():
            return DAY_START
        if self._is_past_date():
            return DAY_END
        return max(DAY_START, database.now_minutes())

    def _free_minutes(self, hall_name):
        """دقائق متاحة فعلاً — تستثني المحجوز والمنقضي معاً."""
        lo = self._cursor_min()
        if lo >= DAY_END:
            return 0
        return sum(e - s for s, e in _gaps(self._busy_spans(hall_name), lo, DAY_END))

    def _status(self, hall_name):
        """
        free    = لا يوجد أي حجز
        partial = محجوزة جزئياً ولا يزال فيها فترة ساعة متاحة
        busy    = لا توجد فيها فترة ساعة واحدة متاحة
        (النسخة السابقة كانت تعتبر القاعة ممتلئة فقط بعد 7 ساعات حجز،
         وكانت تجمع الفترات المتداخلة مرتين.)
        """
        spans = self._busy_spans(hall_name)
        lo = self._cursor_min()
        longest = max((e - s for s, e in _gaps(spans, lo, DAY_END)), default=0)
        if not spans:
            return "free" if longest >= 60 else "busy"
        return "partial" if longest >= 60 else "busy"

    # ═══════════════════════════════════════════
    #  بناء الواجهة
    # ═══════════════════════════════════════════

    def _build(self):
        from dashboard import make_page_header
        hdr = make_page_header(self.parent, "🏛  استعلام القاعات")

        # زر حجز جديد في الهيدر
        b = tk.Button(hdr, text="➕ حجز جديد",
                      font=FONTS["button"], bg=BOOK_BG, fg="white",
                      relief="flat", cursor="hand2", padx=12, pady=6,
                      command=self._go_booking)
        b.pack(side="left", padx=16, pady=10)
        b.bind("<Enter>", lambda e: b.config(bg=BOOK_HV))
        b.bind("<Leave>", lambda e: b.config(bg=BOOK_BG))

        outer = tk.Frame(self.parent, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=20, pady=(8,15))

        self._build_filters(outer)

        body = tk.Frame(outer, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, pady=(8,0))

        # التفاصيل أولاً (تملأ المساحة الباقية)
        self._build_detail_panel(body)
        # القائمة ثانياً على اليمين
        self._build_halls_list(body)

        # تحميل البيانات بعد اكتمال الـ UI
        self.parent.after(100, self._first_load)

    # ── فلاتر ──────────────────────────────────

    def _build_filters(self, parent):
        bar = tk.Frame(parent, bg=COLORS["card"],
                       highlightthickness=1, highlightbackground=COLORS["border"])
        bar.pack(fill="x")
        row = tk.Frame(bar, bg=COLORS["card"])
        row.pack(fill="x", padx=12, pady=8)

        # تاريخ
        tk.Label(row, text="التاريخ:", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="right", padx=(0,4))
        self._date_btn = tk.Button(
            row, text=_date_ar(self._sel_date), font=FONTS["small"],
            bg=COLORS["input_bg"], fg=COLORS["text_dark"],
            relief="flat", cursor="hand2", padx=8, pady=3,
            highlightthickness=1, highlightbackground=COLORS["border"],
            command=self._pick_date)
        self._date_btn.pack(side="right", padx=(0,14))

        # حالة
        tk.Label(row, text="الحالة:", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="right", padx=(0,4))
        cb = ttk.Combobox(row, textvariable=self._stat_var,
                          values=["الكل","فاضية فقط","مشغولة جزئياً","ممتلئة"],
                          width=11, state="readonly", font=FONTS["small"])
        cb.pack(side="right", padx=(0,14))
        cb.bind("<<ComboboxSelected>>",
                lambda e: self.parent.after(10, self._refilter))

        # بحث
        tk.Label(row, text="بحث:", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="right", padx=(0,4))
        ef = tk.Frame(row, bg=COLORS["input_bg"],
                      highlightthickness=1, highlightbackground=COLORS["border"])
        ef.pack(side="right", padx=(0,14))
        tk.Entry(ef, textvariable=self._srch_var, font=FONTS["small"],
                 bg=COLORS["input_bg"], fg=COLORS["text_dark"],
                 relief="flat", width=13).pack(padx=6, ipady=3)
        self._srch_var.trace_add("write",
                                 lambda *_: self.parent.after(10, self._refilter))

        # تحديث
        tk.Button(row, text="↺ تحديث", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white",
                  relief="flat", cursor="hand2", padx=10, pady=3,
                  command=self._full_refresh).pack(side="right")

    # ── قائمة القاعات (يمين) ───────────────────

    def _build_halls_list(self, parent):
        sb = tk.Frame(parent, bg=COLORS["card"], width=240,
                      highlightthickness=1, highlightbackground=COLORS["border"])
        sb.pack(side="right", fill="y")
        sb.pack_propagate(False)

        hf = tk.Frame(sb, bg=COLORS["card"])
        hf.pack(fill="x", padx=10, pady=(8,4))
        tk.Label(hf, text="القاعات", font=FONTS["label"],
                 bg=COLORS["card"], fg=COLORS["text_dark"]).pack(side="right")
        self._cnt = tk.Label(hf, text="", font=FONTS["small"],
                             bg=COLORS["card"], fg=COLORS["text_gray"])
        self._cnt.pack(side="left")

        tk.Frame(sb, bg=COLORS["border"], height=1).pack(fill="x", padx=8, pady=(0,4))

        # Style للـ Treeview
        sty = ttk.Style()
        sty.configure("HQ.Treeview",
                      background=COLORS["card"],
                      foreground=COLORS["text_dark"],
                      fieldbackground=COLORS["card"],
                      font=("Segoe UI", 10),
                      rowheight=42)
        sty.map("HQ.Treeview",
                background=[("selected", COLORS["primary"])],
                foreground=[("selected", "white")])

        vsb = ttk.Scrollbar(sb, orient="vertical")
        vsb.pack(side="right", fill="y")

        self._tree = ttk.Treeview(sb, columns=("n","s"), show="headings",
                                  style="HQ.Treeview",
                                  yscrollcommand=vsb.set,
                                  selectmode="browse")
        self._tree.heading("n", text="القاعة", anchor="e")
        self._tree.heading("s", text="الحالة",  anchor="center")
        self._tree.column("n", width=130, anchor="e")
        self._tree.column("s", width=100, anchor="center")
        self._tree.pack(fill="both", expand=True)
        vsb.config(command=self._tree.yview)

        self._tree.tag_configure("free",    background=FREE_BG, foreground=FREE_FG)
        self._tree.tag_configure("partial", background=PART_BG, foreground=PART_FG)
        self._tree.tag_configure("busy",    background=BUSY_BG, foreground=BUSY_FG)

        # ربط الحدث — مؤجل + محمي من الحلقة
        self._tree.bind("<<TreeviewSelect>>",
                        lambda e: self.parent.after(10, self._on_tree_select))

    # ── منطقة التفاصيل (يسار) ──────────────────

    def _build_detail_panel(self, parent):
        # Frame خارجي ثابت
        self._det_outer = tk.Frame(parent, bg=COLORS["bg"])
        self._det_outer.pack(side="left", fill="both", expand=True, padx=(0,10))
        self._show_placeholder()

    def _show_placeholder(self):
        self._clear(self._det_outer)
        ph = tk.Frame(self._det_outer, bg=COLORS["card"],
                      highlightthickness=1, highlightbackground=COLORS["border"])
        ph.pack(fill="both", expand=True)
        tk.Label(ph, text="اختر قاعة من القائمة",
                 font=("Segoe UI", 13),
                 bg=COLORS["card"], fg=COLORS["text_gray"]
                 ).place(relx=.5, rely=.45, anchor="center")

    # ═══════════════════════════════════════════
    #  تحميل وعرض
    # ═══════════════════════════════════════════

    def _first_load(self):
        try:
            self._halls = database.get_all_halls(active_only=True)
        except Exception:
            self._halls = []
        self._fetch_exams(self._sel_date)
        self._fill_tree()

    def _fill_tree(self):
        # مسح الشجرة
        try:
            self._tree.delete(*self._tree.get_children())
        except Exception:
            pass

        self._iid_map = {}
        q    = self._srch_var.get().strip()
        stat = self._stat_var.get()
        LABELS = {"free":"✅ متاحة","partial":"⚡ جزئياً","busy":"🔴 ممتلئة"}

        shown = []
        for h in self._halls:
            nm = h.get("name","")
            if q and q not in nm:
                continue
            hs = self._status(nm)
            if stat == "فاضية فقط"     and hs != "free":    continue
            if stat == "مشغولة جزئياً" and hs != "partial": continue
            if stat == "ممتلئة"         and hs != "busy":    continue
            shown.append((h, hs))

        self._cnt.config(text=f"({len(shown)})")

        if not shown:
            self._tree.insert("","end", values=("لا توجد قاعات",""))
            return

        for h, hs in shown:
            n_bk = len([e for e in self._exams.get(self._sel_date, [])
                        if e.get("hall_name") == h["name"]])
            nm_txt = f"{h['name']}   ({n_bk})" if n_bk else h["name"]
            iid = self._tree.insert("","end",
                                    values=(nm_txt, LABELS[hs]),
                                    tags=(hs,))
            self._iid_map[iid] = h["name"]

        # تحديد أول قاعة — نضع flag لمنع الحلقة
        ch = self._tree.get_children()
        if ch:
            self._selecting = True
            self._tree.selection_set(ch[0])
            self._selecting = False
            first = self._iid_map.get(ch[0])
            if first:
                self.parent.after(150, lambda n=first: self._show(n))

    def _on_tree_select(self):
        # إذا كنا نحن من غيّر الـ selection، نتجاهل الحدث
        if self._selecting:
            return
        try:
            sel = self._tree.selection()
            if not sel:
                return
            nm = self._iid_map.get(sel[0])
            if nm and nm != self._sel_hall:
                self._show(nm)
        except Exception:
            pass

    # ── عرض التفاصيل ───────────────────────────

    def _show(self, hall_name: str):
        try:
            if not self._det_outer.winfo_exists():
                return
        except Exception:
            return

        self._sel_hall = hall_name

        # مسح + بناء بدون Canvas
        self._clear(self._det_outer)

        hall  = next((h for h in self._halls if h["name"] == hall_name), None)
        if not hall:
            self._show_placeholder()
            return

        exams = [e for e in self._exams.get(self._sel_date, [])
                 if e.get("hall_name") == hall_name]
        hs    = self._status(hall_name)

        # ── Scrollable بدون Canvas: Frame + Scrollbar ──
        # نستخدم Text widget مخفي كـ viewport بديل خفيف
        # الطريقة الأبسط: نبني في Frame عادي داخل PanedWindow
        wrap = tk.Frame(self._det_outer, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True)

        vsb = ttk.Scrollbar(wrap, orient="vertical")
        vsb.pack(side="right", fill="y")

        # Canvas واحد فقط للـ scroll — لا رسومات داخله
        cv = tk.Canvas(wrap, bg=COLORS["bg"], highlightthickness=0,
                       yscrollcommand=vsb.set)
        cv.pack(side="left", fill="both", expand=True)
        vsb.config(command=cv.yview)

        sf = tk.Frame(cv, bg=COLORS["bg"])
        win_id = cv.create_window((0,0), window=sf, anchor="nw")

        def _resize(e):
            cv.configure(scrollregion=cv.bbox("all"))
        def _width(e):
            cv.itemconfig(win_id, width=e.width)

        sf.bind("<Configure>", _resize)
        cv.bind("<Configure>", _width)
        cv.bind("<MouseWheel>",
                lambda e: cv.yview_scroll(-1 if e.delta>0 else 1, "units"))

        # بناء المحتوى داخل sf
        self._section_header(sf, hall, hs, exams)
        self._section_exams(sf, hall_name, exams)
        self._section_slots(sf, hall_name, exams)

    # ── قسم ① معلومات القاعة ───────────────────

    def _section_header(self, parent, hall, hs, exams):
        C = {"free":    (FREE_BG, FREE_FG, FREE_BRD, "✅  متاحة"),
             "partial": (PART_BG, PART_FG, PART_BRD, "⚡  محجوزة جزئياً"),
             "busy":    (BUSY_BG, BUSY_FG, BUSY_BRD, "🔴  لا توجد فترة متاحة")}
        bg, fg, brd, lbl = C.get(hs, C["free"])

        card = tk.Frame(parent, bg=COLORS["card"],
                        highlightthickness=1, highlightbackground=brd)
        card.pack(fill="x", pady=(0,8))
        tk.Frame(card, bg=brd, height=4).pack(fill="x")

        body = tk.Frame(card, bg=COLORS["card"])
        body.pack(fill="x", padx=16, pady=12)

        # يمين: اسم القاعة + معلومات
        ri = tk.Frame(body, bg=COLORS["card"])
        ri.pack(side="right", fill="x", expand=True)
        tk.Label(ri, text=f"🏛  {hall['name']}",
                 font=("Segoe UI", 16, "bold"),
                 bg=COLORS["card"], fg=COLORS["text_dark"],
                 anchor="e").pack(fill="x")

        spans   = self._busy_spans(hall["name"])
        booked  = sum(e - s for s, e in spans)
        free_m  = self._free_minutes(hall["name"])

        inf = tk.Frame(ri, bg=COLORS["card"])
        inf.pack(fill="x", pady=(4,0))
        for txt in [f"👥 {hall.get('capacity','—')}",
                    f"📅 {_date_ar(self._sel_date)}",
                    f"📋 {len(exams)} حجز",
                    f"⏱ محجوز {booked//60}س · متاح {free_m//60}س"]:
            tk.Label(inf, text=txt, font=FONTS["small"],
                     bg=COLORS["card"], fg=COLORS["text_gray"]
                     ).pack(side="right", padx=(10,0))

        # يسار: بادجة الحالة + زر حجز ذكي
        li = tk.Frame(body, bg=COLORS["card"])
        li.pack(side="left")
        tk.Label(li, text=lbl, font=("Segoe UI", 10, "bold"),
                 bg=bg, fg=fg, padx=14, pady=6).pack(pady=(0,8))

        # الزر يقترح أول فترة ساعة متاحة فعلاً — لا 08:00 ثابتة كما كان
        nxt = self._next_free_slot(hall["name"])
        if nxt:
            st, et = nxt
            bb = tk.Button(li, text=f"➕ احجز {to12(_hhmm(st))}",
                           font=("Segoe UI", 9, "bold"),
                           bg=BOOK_BG, fg="white", relief="flat",
                           cursor="hand2", padx=12, pady=7,
                           command=lambda a=_hhmm(st), b=_hhmm(et):
                               self._book(hall["name"], a, b))
            bb.pack()
            bb.bind("<Enter>", lambda e: bb.config(bg=BOOK_HV))
            bb.bind("<Leave>", lambda e: bb.config(bg=BOOK_BG))
        else:
            msg = "انتهى دوام اليوم" if not self._is_past_date() else "تاريخ مضى"
            tk.Label(li, text=f"⛔ {msg}", font=("Segoe UI", 9, "bold"),
                     bg="#F1F5F9", fg="#64748B", padx=12, pady=7).pack()

        # ── الشريط الزمني ──
        self._timeline(card, hall["name"])

    # ── الشريط الزمني البصري ───────────────────

    def _next_free_slot(self, hall_name):
        """أول فترة ساعة متاحة (غير محجوزة وغير منقضية) أو None."""
        lo = self._cursor_min()
        if lo >= DAY_END:
            return None
        for gs, ge in _gaps(self._busy_spans(hall_name), lo, DAY_END):
            st = gs if gs % 60 == 0 else ((gs // 60) + 1) * 60
            if st + 60 <= ge:
                return (st, st + 60)
            if ge - gs >= 60:
                return (gs, gs + 60)
        return None

    def _timeline(self, parent, hall_name):
        """
        شريط أفقي يمثّل اليوم من 8ص إلى 8م:
          رمادي = وقت منقضٍ · أحمر = محجوز · أخضر = متاح · خط أزرق = الآن
        الهدف أن تُعرف حالة القاعة بنظرة واحدة بدل قراءة كل بطاقة.
        """
        wrap = tk.Frame(parent, bg=COLORS["card"])
        wrap.pack(fill="x", padx=16, pady=(0,12))

        total = DAY_END - DAY_START
        H = 26
        cv = tk.Canvas(wrap, height=H, bg=TL_TRACK,
                       highlightthickness=1,
                       highlightbackground=COLORS["border"])
        cv.pack(fill="x")

        spans   = self._busy_spans(hall_name)
        cursor  = self._cursor_min()
        booked  = {}
        for e in self._exams.get(self._sel_date, []):
            if e.get("hall_name") == hall_name:
                booked[(_to_min(e["start_time"]), _to_min(e["end_time"]))] = \
                    e.get("course_name", "")

        def _draw(_evt=None):
            cv.delete("all")
            W = max(cv.winfo_width(), 200)

            def x(m):
                return (m - DAY_START) / total * W

            # المنقضي
            if cursor > DAY_START:
                cv.create_rectangle(0, 0, x(min(cursor, DAY_END)), H,
                                    fill=TL_PAST, outline="")
            # المتاح
            for gs, ge in _gaps(spans, max(DAY_START, cursor), DAY_END):
                cv.create_rectangle(x(gs), 0, x(ge), H, fill=TL_FREE, outline="")
            # المحجوز
            for bs, be in spans:
                bs2, be2 = max(bs, DAY_START), min(be, DAY_END)
                if be2 <= bs2:
                    continue
                cv.create_rectangle(x(bs2), 0, x(be2), H,
                                    fill=TL_BUSY, outline="#DC2626")
                if x(be2) - x(bs2) > 44:
                    cv.create_text((x(bs2)+x(be2))/2, H/2,
                                   text=_hhmm(bs2), fill="white",
                                   font=("Segoe UI", 8, "bold"))
            # علامات الساعات
            for m in range(DAY_START, DAY_END + 1, 120):
                cv.create_line(x(m), 0, x(m), H, fill="#94A3B8", dash=(2,3))
                cv.create_text(x(m) + 16, H - 7, text=to12(_hhmm(m)),
                               fill="#475569", font=("Segoe UI", 7))
            # خط "الآن"
            if (self._sel_date == database.today_str()
                    and DAY_START <= database.now_minutes() <= DAY_END):
                nx = x(database.now_minutes())
                cv.create_line(nx, 0, nx, H, fill=TL_NOW, width=2)

        cv.bind("<Configure>", _draw)
        wrap.after(60, _draw)

        # مفتاح الألوان
        lg = tk.Frame(wrap, bg=COLORS["card"])
        lg.pack(fill="x", pady=(5,0))
        for col, txt in [(TL_BUSY, "محجوز"), (TL_FREE, "متاح"), (TL_PAST, "منقضٍ")]:
            it = tk.Frame(lg, bg=COLORS["card"])
            it.pack(side="right", padx=(0,12))
            tk.Frame(it, bg=col, width=12, height=12).pack(side="right", padx=(0,4))
            tk.Label(it, text=txt, font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="right")

    # ── قسم ② الحجوزات ─────────────────────────

    def _section_exams(self, parent, hall_name, exams):
        card = tk.Frame(parent, bg=COLORS["card"],
                        highlightthickness=1, highlightbackground=COLORS["border"])
        card.pack(fill="x", pady=(0,8))

        hf = tk.Frame(card, bg=COLORS["card"])
        hf.pack(fill="x", padx=14, pady=(10,6))
        tk.Label(hf, text="📋  الحجوزات", font=("Segoe UI", 11, "bold"),
                 bg=COLORS["card"], fg=COLORS["text_dark"]).pack(side="right")
        tk.Label(hf, text=f"{len(exams)} حجز", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="left")
        tk.Frame(card, bg=COLORS["border"], height=1).pack(fill="x", padx=12)

        if not exams:
            tk.Label(card, text="✅  القاعة متاحة — لا توجد حجوزات في هذا اليوم",
                     font=("Segoe UI", 10, "bold"), bg=COLORS["card"],
                     fg=FREE_FG, anchor="e").pack(fill="x", padx=14, pady=14)
            return

        spans  = self._busy_spans(hall_name)
        cursor = self._cursor_min()

        for ex in sorted(exams, key=lambda x: _to_min(x.get("start_time","0:0"))):
            s_min = _to_min(ex.get("start_time",""))
            e_min = _to_min(ex.get("end_time",""))
            is_past = self._is_past_date() or (
                self._sel_date == database.today_str() and e_min <= database.now_minutes())

            cbg, cbrd, cacc = ((EX_PAST_BG, EX_PAST_BRD, EX_PAST_ACCENT) if is_past
                               else (EX_BG, EX_BRD, EX_ACCENT))

            row = tk.Frame(card, bg=cbg,
                           highlightthickness=1, highlightbackground=cbrd)
            row.pack(fill="x", padx=12, pady=3)
            tk.Frame(row, bg=cacc, width=5).pack(side="left", fill="y")

            inn = tk.Frame(row, bg=cbg)
            inn.pack(fill="both", expand=True, padx=10, pady=7)

            r1 = tk.Frame(inn, bg=cbg)
            r1.pack(fill="x")
            tk.Label(r1, text=f"{to12(_hhmm(s_min))} — {to12(_hhmm(e_min))}",
                     font=("Segoe UI", 11, "bold"),
                     bg=cbg, fg=cacc, anchor="e").pack(side="right")
            tk.Label(r1, text=ex.get("course_name","—"),
                     font=("Segoe UI", 10, "bold"), bg=cbg,
                     fg=COLORS["text_dark"] if not is_past else "#64748B",
                     anchor="w").pack(side="left")

            r2 = tk.Frame(inn, bg=cbg)
            r2.pack(fill="x", pady=(3,0))
            tk.Label(r2, text=f"👤 {ex.get('doctor_name','—')}",
                     font=FONTS["small"], bg=cbg,
                     fg=COLORS["text_gray"], anchor="e").pack(side="right")

            if is_past:
                tk.Label(r2, text="⏳ انتهى", font=("Segoe UI", 8, "bold"),
                         bg="#E2E8F0", fg="#475569", padx=7, pady=1).pack(side="left")
                continue

            # زر "احجز بعده" — لا يظهر إلا إذا كانت الساعة التي تليه متاحة فعلاً.
            # (النسخة السابقة كانت تعرضه دائماً بوقت نهاية الحجز، حتى لو كان
            #  ذلك الوقت محجوزاً بحجز آخر، فيصطدم المستخدم برسالة تعارض.)
            free_after = (e_min + 60 <= DAY_END
                          and e_min >= cursor
                          and not any(e_min < be and e_min + 60 > bs
                                      for bs, be in spans))
            if free_after:
                ab = tk.Button(r2, text=f"↓ احجز بعده ({to12(_hhmm(e_min))})",
                               font=("Segoe UI", 8, "bold"),
                               bg="#DBEAFE", fg="#1D4ED8",
                               relief="flat", cursor="hand2", padx=9, pady=2,
                               command=lambda a=_hhmm(e_min), b=_hhmm(e_min+60),
                                              h=hall_name: self._book(h, a, b))
                ab.pack(side="left")
                ab.bind("<Enter>", lambda e, b=ab: b.config(bg="#BFDBFE"))
                ab.bind("<Leave>", lambda e, b=ab: b.config(bg="#DBEAFE"))

        tk.Frame(card, bg=COLORS["card"], height=6).pack()

    # ── قسم ③ الفترات الفاضية ──────────────────

    def _section_slots(self, parent, hall_name, exams):
        card = tk.Frame(parent, bg=COLORS["card"],
                        highlightthickness=1, highlightbackground=FREE_BRD)
        lo = self._cursor_min()

        if lo >= DAY_END:
            card.pack(fill="x", pady=(0,8))
            msg = ("⛔  هذا التاريخ مضى — لا يمكن الحجز فيه"
                   if self._is_past_date()
                   else "⛔  انتهى دوام اليوم — اختر تاريخاً قادماً")
            tk.Label(card, text=msg, font=("Segoe UI", 10, "bold"),
                     bg=COLORS["card"], fg="#64748B", anchor="e"
                     ).pack(fill="x", padx=14, pady=14)
            return

        # نُحاذي بداية كل فترة على رأس الساعة، وإن لم يتسع نستخدم بداية الفجوة
        # نفسها — النسخة السابقة كانت تعدّ من بداية الفجوة فقط فتضيع فترات صالحة.
        hourly = []
        for gs, ge in _gaps(self._busy_spans(hall_name), lo, DAY_END):
            st = gs if gs % 60 == 0 else ((gs // 60) + 1) * 60
            if st + 60 > ge and ge - gs >= 60:
                st = gs
            while st + 60 <= ge:
                hourly.append((st, st + 60))
                st += 60

        if not hourly:
            card.pack(fill="x", pady=(0,8))
            tk.Label(card, text="🔴  لا توجد فترة ساعة متاحة في هذه القاعة اليوم",
                     font=("Segoe UI", 10, "bold"),
                     bg=COLORS["card"], fg=BUSY_FG, anchor="e"
                     ).pack(fill="x", padx=14, pady=14)
            return

        card.pack(fill="x", pady=(0,8))
        hf = tk.Frame(card, bg=COLORS["card"])
        hf.pack(fill="x", padx=14, pady=(10,6))
        tk.Label(hf, text="💡  الفترات المتاحة", font=("Segoe UI", 11, "bold"),
                 bg=COLORS["card"], fg=FREE_FG).pack(side="right")
        tk.Label(hf, text=f"{len(hourly)} فترة", font=FONTS["small"],
                 bg=COLORS["card"], fg=COLORS["text_gray"]).pack(side="left")
        tk.Frame(card, bg=FREE_BRD, height=1).pack(fill="x", padx=12)

        sf = tk.Frame(card, bg=COLORS["card"])
        sf.pack(fill="x", padx=12, pady=7)

        for sm, em in hourly:
            ss, es = _hhmm(sm), _hhmm(em)
            sr = tk.Frame(sf, bg=FREE_BG,
                          highlightthickness=1, highlightbackground=FREE_BRD)
            sr.pack(fill="x", pady=2)

            tk.Label(sr, text=f"  {to12(ss)} — {to12(es)}",
                     font=("Segoe UI", 10, "bold"),
                     bg=FREE_BG, fg=FREE_FG,
                     anchor="e").pack(side="right", padx=(10,4), pady=8)
            tk.Label(sr, text="(ساعة)", font=FONTS["small"],
                     bg=FREE_BG, fg="#16A34A").pack(side="right")

            bb = tk.Button(sr, text="➕ احجز",
                           font=("Segoe UI", 9, "bold"),
                           bg=BOOK_BG, fg="white", relief="flat",
                           cursor="hand2", padx=12, pady=4,
                           command=lambda t=ss, te=es, h=hall_name:
                               self._book(h, t, te))
            bb.pack(side="left", padx=9, pady=5)
            bb.bind("<Enter>", lambda e, b=bb: b.config(bg=BOOK_HV))
            bb.bind("<Leave>", lambda e, b=bb: b.config(bg=BOOK_BG))

        tk.Frame(card, bg=COLORS["card"], height=6).pack()

    # ═══════════════════════════════════════════
    #  الحجز المباشر
    # ═══════════════════════════════════════════

    def _go_booking(self):
        if self.dashboard:
            self.dashboard._show("booking")

    def _book(self, hall_name: str, start_time: str, end_time: str = None):
        """
        ينتقل لصفحة الحجز ببيانات جاهزة.
        نمرّرها إلى مُنشئ الصفحة مباشرة بدل التعبئة المتأخرة بعد 300ms،
        فلا يرى المستخدم التاريخ والقاعة يقفزان بعد فتح الصفحة.
        """
        if not self.dashboard:
            messagebox.showinfo("حجز", f"القاعة: {hall_name}\nالوقت: {start_time}")
            return
        self.dashboard._show("booking", preset={
            "hall":  hall_name,
            "start": start_time,
            "end":   end_time,
            "date":  self._sel_date,
        })

    # ═══════════════════════════════════════════
    #  فلاتر وتحديث
    # ═══════════════════════════════════════════

    def _refilter(self):
        self._fill_tree()

    def _full_refresh(self):
        database.auto_complete_past_exams()
        self._halls = []
        self._exams = {}
        self._cache_at = 0
        try:
            self._halls = database.get_all_halls(active_only=True)
        except Exception:
            pass
        self._fetch_exams(self._sel_date)
        self._fill_tree()
        if self._sel_hall:
            self.parent.after(200, lambda: self._show(self._sel_hall))

    def _pick_date(self):
        win = tk.Toplevel(self.parent)
        win.title("اختر التاريخ")
        win.geometry("330x260")
        win.resizable(False, False)
        win.configure(bg=COLORS["bg"])
        win.grab_set()

        cur = datetime.strptime(self._sel_date, "%Y-%m-%d")
        ml  = list(MONTHS.keys())
        mv  = tk.StringVar(value=ml[cur.month-1])
        dv  = tk.StringVar(value=str(cur.day))
        this_year = datetime.now().year
        yv  = tk.StringVar(value=str(cur.year))

        tk.Label(win, text="اختر التاريخ", font=("Segoe UI",12,"bold"),
                 bg=COLORS["bg"], fg=COLORS["text_dark"]).pack(pady=(14,4))
        err = tk.Label(win, text="", font=FONTS["small"],
                       bg=COLORS["bg"], fg=COLORS["error"])
        err.pack()

        rf = tk.Frame(win, bg=COLORS["bg"])
        rf.pack(pady=6)

        combos = {}
        for key, lbl, var, vals, w in [
            ("y", "السنة", yv, [str(y) for y in range(this_year, this_year+3)], 7),
            ("m", "الشهر", mv, ml, 11),
            ("d", "اليوم", dv, [str(d) for d in range(1,32)], 5),
        ]:
            f = tk.Frame(rf, bg=COLORS["bg"])
            f.pack(side="right", padx=5)
            tk.Label(f, text=lbl, font=FONTS["small"],
                     bg=COLORS["bg"], fg=COLORS["text_gray"]).pack()
            cb = ttk.Combobox(f, textvariable=var, values=vals,
                              width=w, state="readonly", font=FONTS["input"])
            cb.pack(ipady=3)
            combos[key] = cb

        def _sync_days(*_):
            """
            يضبط قائمة الأيام حسب طول الشهر فعلياً.
            (النسخة السابقة كانت تعرض 1..31 دائماً، فيُقبل '31 فبراير'
             بصمت ويُبنى نص تاريخ غير موجود.)
            """
            try:
                y = int(yv.get()); m = MONTHS.get(mv.get(), 1)
                n = calendar.monthrange(y, m)[1]
                combos["d"]["values"] = [str(d) for d in range(1, n+1)]
                if int(dv.get() or 1) > n:
                    dv.set(str(n))
            except Exception:
                pass

        combos["y"].bind("<<ComboboxSelected>>", _sync_days)
        combos["m"].bind("<<ComboboxSelected>>", _sync_days)
        _sync_days()

        def ok():
            try:
                m = MONTHS.get(mv.get(), cur.month)
                d, y = int(dv.get()), int(yv.get())
                datetime(y, m, d)                     # يرفض التاريخ غير الموجود
                new_date = f"{y}-{m:02d}-{d:02d}"
            except Exception:
                err.config(text="⚠ تاريخ غير صحيح")
                return
            if new_date < database.today_str():
                err.config(text="⚠ لا يمكن اختيار تاريخ مضى")
                return
            self._sel_date = new_date
            self._date_btn.config(text=_date_ar(self._sel_date))
            self._exams = {}
            self._full_refresh()
            win.destroy()

        tk.Button(win, text="✔ تأكيد", font=FONTS["button"],
                  bg=COLORS["primary"], fg="white",
                  relief="flat", cursor="hand2", padx=18, pady=7,
                  command=ok).pack(pady=12)

        tk.Button(win, text="اليوم", font=FONTS["small"],
                  bg=COLORS["input_bg"], fg=COLORS["text_dark"],
                  relief="flat", cursor="hand2", padx=14, pady=4,
                  command=lambda: (yv.set(str(datetime.now().year)),
                                   mv.set(ml[datetime.now().month-1]),
                                   _sync_days(),
                                   dv.set(str(datetime.now().day)))).pack()

    # ═══════════════════════════════════════════
    #  مساعدات
    # ═══════════════════════════════════════════

    def _clear(self, frame):
        try:
            for w in list(frame.winfo_children()):
                try:
                    w.destroy()
                except Exception:
                    pass
        except Exception:
            pass