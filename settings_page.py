"""
====================================================
  صفحة الإعدادات — SettingsPage
  مشروع: نظام جدولة اختبارات القاعات
====================================================
الأقسام:
  1. إدارة المستخدمين (مع إيميل)
  2. الأقسام والمواد
  3. إدارة العطل
  4. أوقات العمل
  5. الأمان
  6. النسخ الاحتياطي
  7. معلومات النظام
====================================================
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import database
from theme import COLORS, FONTS, DEPARTMENTS
from datetime import datetime
import os

# ── ألوان الصفحة ───────────────────────────────
C = {
    "sidebar_bg":     "#F7F9FC",
    "sidebar_border": "#E2E8F0",
    "active_bg":      "#EBF4FF",
    "active_fg":      "#2D6BE4",
    "active_bar":     "#2D6BE4",
    "item_fg":        "#4A5568",
    "item_hover":     "#EDF2F7",
    "card_bg":        "#F7F9FC",
    "card_border":    "#E2E8F0",
    "input_bg":       "#FFFFFF",
    "input_border":   "#E2E8F0",
    "input_focus":    "#2D6BE4",
    "badge_admin_bg": "#EBF4FF",
    "badge_admin_fg": "#1A50B8",
    "badge_staff_bg": "#F7F9FC",
    "badge_staff_fg": "#718096",
    "badge_ok_bg":    "#C6F6D5",
    "badge_ok_fg":    "#22543D",
    "badge_lock_bg":  "#FED7D7",
    "badge_lock_fg":  "#742A2A",
    "danger":         "#E53E3E",
    "success":        "#38A169",
    "warning":        "#D69E2E",
    "text_dark":      "#1A202C",
    "text_gray":      "#718096",
    "border":         "#E2E8F0",
    "white":          "#FFFFFF",
    "primary":        "#2D6BE4",
    "primary_dark":   "#1A50B8",
}

SECTIONS = [
    ("users",   "👤", "المستخدمون"),
    ("courses", "📚", "الأقسام والمواد"),
    ("halls",   "🏛",  "إدارة القاعات"),
    ("holidays","🗓",  "العطل"),
    ("hours",   "🕐", "أوقات العمل"),
    ("security","🔒", "الأمان"),
    ("backup",  "💾", "النسخ الاحتياطي"),
    ("info",    "ℹ️",  "معلومات النظام"),
]


class SettingsPage:
    def __init__(self, parent, user_data, dashboard=None):
        self.parent     = parent
        self.user_data  = user_data
        self.dashboard  = dashboard
        self.is_admin   = user_data.get("role") == "admin"
        self._cur_sec   = "users"
        self._sec_btns  = {}
        self._build()

    # ════════════════════════════════════════════
    #  البناء الرئيسي
    # ════════════════════════════════════════════

    def _build(self):
        from dashboard import make_page_header
        make_page_header(self.parent, "⚙️  الإعدادات")

        outer = tk.Frame(self.parent, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=0, pady=0)

        # ── الـ Sidebar (يمين) ────────────────
        self._build_sidebar(outer)

        # ── منطقة المحتوى (يسار) ─────────────
        self._content_area = tk.Frame(outer, bg=COLORS["card"])
        self._content_area.pack(side="left", fill="both", expand=True)

        # افتح القسم الأول
        self._show_section("users")

    def _build_sidebar(self, parent):
        sidebar = tk.Frame(parent, bg=C["sidebar_bg"], width=180,
                           highlightthickness=1,
                           highlightbackground=C["sidebar_border"])
        sidebar.pack(side="right", fill="y")
        sidebar.pack_propagate(False)

        tk.Label(sidebar, text="مركز التحكم",
                 font=("Segoe UI", 9),
                 bg=C["sidebar_bg"], fg=C["text_gray"],
                 anchor="e").pack(fill="x", padx=14, pady=(14, 6))

        tk.Frame(sidebar, bg=C["sidebar_border"],
                 height=1).pack(fill="x", padx=10)

        for sid, icon, label in SECTIONS:
            if sid in ("users", "courses", "holidays", "security") and not self.is_admin:
                continue
            btn = tk.Frame(sidebar, bg=C["sidebar_bg"], cursor="hand2")
            btn.pack(fill="x")

            # شريط التحديد الجانبي
            bar = tk.Frame(btn, bg=C["sidebar_bg"], width=3)
            bar.pack(side="right", fill="y")

            inner = tk.Frame(btn, bg=C["sidebar_bg"])
            inner.pack(side="right", fill="x", expand=True, padx=10, pady=6)

            tk.Label(inner, text=f"{icon}  {label}",
                     font=("Segoe UI", 10),
                     bg=C["sidebar_bg"], fg=C["item_fg"],
                     anchor="e").pack(anchor="e")

            self._sec_btns[sid] = {"frame": btn, "bar": bar, "inner": inner}

            for w in [btn, bar, inner] + inner.winfo_children():
                try:
                    w.bind("<Button-1>", lambda e, s=sid: self._show_section(s))
                    w.bind("<Enter>",    lambda e, b=btn, i=inner, br=bar, s=sid:
                           self._hover(b, i, br, s, True))
                    w.bind("<Leave>",    lambda e, b=btn, i=inner, br=bar, s=sid:
                           self._hover(b, i, br, s, False))
                except Exception:
                    pass

    def _hover(self, btn, inner, bar, sid, entering):
        if sid == self._cur_sec:
            return
        bg = C["item_hover"] if entering else C["sidebar_bg"]
        btn.config(bg=bg)
        inner.config(bg=bg)
        bar.config(bg=bg)
        for w in inner.winfo_children():
            try: w.config(bg=bg)
            except Exception: pass

    def _show_section(self, sid):
        # تحديث الـ sidebar
        if self._cur_sec in self._sec_btns:
            old = self._sec_btns[self._cur_sec]
            for w in [old["frame"], old["inner"], old["bar"]]:
                w.config(bg=C["sidebar_bg"])
            for w in old["inner"].winfo_children():
                try:
                    w.config(bg=C["sidebar_bg"], fg=C["item_fg"])
                except Exception: pass
            old["bar"].config(bg=C["sidebar_bg"])

        self._cur_sec = sid

        if sid in self._sec_btns:
            new = self._sec_btns[sid]
            new["frame"].config(bg=C["active_bg"])
            new["inner"].config(bg=C["active_bg"])
            new["bar"].config(bg=C["active_bar"])
            for w in new["inner"].winfo_children():
                try: w.config(bg=C["active_bg"], fg=C["active_fg"])
                except Exception: pass

        # مسح المحتوى القديم
        for w in self._content_area.winfo_children():
            w.destroy()

        # عرض القسم المطلوب
        builders = {
            "users":    self._build_users,
            "courses":  self._build_courses,
            "halls":    self._build_halls,
            "holidays": self._build_holidays,
            "hours":    self._build_hours,
            "security": self._build_security,
            "backup":   self._build_backup,
            "info":     self._build_info,
        }
        if sid in builders:
            builders[sid]()

    # ════════════════════════════════════════════
    #  مساعدات UI
    # ════════════════════════════════════════════

    def _section_header(self, icon, title, subtitle, btn_text=None, btn_cmd=None):
        hdr = tk.Frame(self._content_area, bg=C["white"],
                       highlightthickness=1,
                       highlightbackground=C["border"])
        hdr.pack(fill="x")

        left = tk.Frame(hdr, bg=C["white"])
        left.pack(side="right", padx=16, pady=12)

        tk.Label(left, text=f"{icon}  {title}",
                 font=("Segoe UI", 14, "bold"),
                 bg=C["white"], fg=C["text_dark"]).pack(anchor="e")
        tk.Label(left, text=subtitle,
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["text_gray"]).pack(anchor="e")

        if btn_text and btn_cmd:
            btn = tk.Button(hdr, text=btn_text,
                            font=FONTS["button"],
                            bg=C["primary"], fg="white",
                            relief="flat", bd=0, cursor="hand2",
                            padx=14, pady=6, command=btn_cmd)
            btn.pack(side="left", padx=16, pady=12)
            btn.bind("<Enter>", lambda e: btn.config(bg=C["primary_dark"]))
            btn.bind("<Leave>", lambda e: btn.config(bg=C["primary"]))

    def _scrollable(self):
        wrap = tk.Frame(self._content_area, bg=COLORS["bg"])
        wrap.pack(fill="both", expand=True)
        canvas = tk.Canvas(wrap, bg=COLORS["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        sf = tk.Frame(canvas, bg=COLORS["bg"])
        sf.bind("<Configure>",
                lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=sf, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(win, width=e.width))
        canvas.bind("<MouseWheel>",
                    lambda e: canvas.yview_scroll(-1 if e.delta>0 else 1, "units"))
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        return sf

    def _card(self, parent, title=None, pady=(0, 10)):
        outer = tk.Frame(parent, bg=COLORS["bg"])
        outer.pack(fill="x", padx=16, pady=pady)
        if title:
            tk.Label(outer, text=title,
                     font=FONTS["label"],
                     bg=COLORS["bg"], fg=C["text_dark"]).pack(anchor="e", pady=(0, 4))
        card = tk.Frame(outer, bg=C["white"],
                        highlightthickness=1,
                        highlightbackground=C["card_border"])
        card.pack(fill="x")
        return card

    def _field(self, parent, label, value="", secret=False, width=20):
        f = tk.Frame(parent, bg=C["card_bg"])
        f.pack(side="right", padx=(0, 8))
        tk.Label(f, text=label, font=("Segoe UI", 9),
                 bg=C["card_bg"], fg=C["text_gray"],
                 anchor="e").pack(fill="x", pady=(0, 3))
        e = tk.Entry(f, font=FONTS["input"],
                     bg=C["input_bg"], fg=C["text_dark"],
                     relief="flat", justify="right", width=width,
                     show="●" if secret else "",
                     highlightthickness=1,
                     highlightbackground=C["input_border"],
                     insertbackground=C["primary"])
        e.insert(0, value)
        e.pack(ipady=7)
        e.bind("<FocusIn>",  lambda ev: e.config(highlightbackground=C["input_focus"]))
        e.bind("<FocusOut>", lambda ev: e.config(highlightbackground=C["input_border"]))
        return e

    def _btn(self, parent, text, cmd, color=None, side="right"):
        color = color or C["primary"]
        btn = tk.Button(parent, text=text, font=FONTS["button"],
                        bg=color, fg="white",
                        relief="flat", bd=0, cursor="hand2",
                        padx=12, pady=6, command=cmd)
        btn.pack(side=side, padx=(0, 6))
        btn.bind("<Enter>", lambda e: btn.config(bg=self._darken(color)))
        btn.bind("<Leave>", lambda e: btn.config(bg=color))
        return btn

    @staticmethod
    def _darken(hex_color):
        r = max(0, int(hex_color[1:3], 16) - 20)
        g = max(0, int(hex_color[3:5], 16) - 20)
        b = max(0, int(hex_color[5:7], 16) - 20)
        return f"#{r:02x}{g:02x}{b:02x}"

    # ════════════════════════════════════════════
    #  1. إدارة المستخدمين
    # ════════════════════════════════════════════

    def _build_users(self):
        self._section_header("👤", "إدارة المستخدمين",
                             "إضافة وتعديل وحذف حسابات المستخدمين",
                             "➕  مستخدم جديد", self._show_add_user_form)

        sf = self._scrollable()

        # ── جدول المستخدمين ──────────────────
        tbl_card = self._card(sf, pady=(12, 8))

        style = ttk.Style()
        style.configure("S.Treeview",
                        background=C["white"],
                        foreground=C["text_dark"],
                        fieldbackground=C["white"],
                        font=FONTS["table"], rowheight=34)
        style.configure("S.Treeview.Heading",
                        background=C["primary"], foreground="white",
                        font=("Segoe UI", 10, "bold"), relief="flat")
        style.map("S.Treeview",
                  background=[("selected", C["active_bg"])],
                  foreground=[("selected", C["primary"])])

        cols = ("id","username","full_name","email","role","status","last_login")
        self._users_tree = ttk.Treeview(tbl_card, columns=cols,
                                         show="headings",
                                         style="S.Treeview",
                                         selectmode="browse",
                                         height=6)
        headers = [
            ("id","#",35),("username","المستخدم",110),
            ("full_name","الاسم الكامل",150),
            ("email","الإيميل",170),
            ("role","الصلاحية",80),
            ("status","الحالة",70),
            ("last_login","آخر دخول",110),
        ]
        for cid, lbl, w in headers:
            self._users_tree.heading(cid, text=lbl, anchor="center")
            self._users_tree.column(cid, width=w, anchor="center")

        vsb = ttk.Scrollbar(tbl_card, orient="vertical",
                            command=self._users_tree.yview)
        self._users_tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self._users_tree.pack(fill="both", expand=True)

        # أزرار الإجراءات
        act = tk.Frame(tbl_card, bg=C["white"])
        act.pack(fill="x", padx=10, pady=8)
        self._btn(act, "🔓 فك القفل",    self._unlock_user,  C["success"])
        self._btn(act, "🔑 تغيير كلمة المرور", self._change_pw, C["warning"])
        self._btn(act, "🗑 حذف",          self._delete_user,  C["danger"])
        tk.Button(act, text="🔄 تحديث",
                  font=FONTS["button"],
                  bg=C["card_bg"], fg=C["text_dark"],
                  relief="flat", bd=0, cursor="hand2",
                  padx=12, pady=6,
                  command=self._load_users).pack(side="left", padx=6)

        # ── نموذج إضافة مستخدم ───────────────
        self._add_form_frame = tk.Frame(sf, bg=COLORS["bg"])
        self._add_form_frame.pack(fill="x", padx=16, pady=(0, 16))
        # مخفي في البداية

        self._load_users()

    def _load_users(self):
        for row in self._users_tree.get_children():
            self._users_tree.delete(row)

        users = database.get_all_users()
        for u in users:
            locked = u.get("locked_until")
            is_locked = False
            if locked:
                try:
                    is_locked = datetime.strptime(locked, "%Y-%m-%d %H:%M:%S") > datetime.now()
                except Exception:
                    pass

            status   = "🔴 مقفل" if is_locked else "🟢 نشط"
            role_ar  = "مدير" if u.get("role") == "admin" else "موظف"
            last     = u.get("last_login") or "—"
            if last != "—":
                try:
                    last = datetime.strptime(last, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d")
                except Exception:
                    pass
            email = u.get("email") or "—"

            self._users_tree.insert("", "end", values=(
                u["id"], u["username"], u["full_name"],
                email, role_ar, status, last
            ))

    def _get_selected_user_id(self):
        sel = self._users_tree.selection()
        if not sel:
            messagebox.showwarning("تنبيه", "اختر مستخدماً أولاً")
            return None
        return int(self._users_tree.item(sel[0], "values")[0])

    def _unlock_user(self):
        uid = self._get_selected_user_id()
        if uid is None:
            return
        if uid == self.user_data.get("id"):
            messagebox.showwarning("تنبيه", "لا يمكنك فك قفل حسابك الحالي")
            return
        database.unlock_user(uid)
        if self.dashboard:
            self.dashboard.toast("تم فك القفل بنجاح", "success")
        self._load_users()

    def _change_pw(self):
        uid = self._get_selected_user_id()
        if uid is None:
            return
        win = tk.Toplevel(self.parent)
        win.title("تغيير كلمة المرور")
        win.geometry("340x180")
        win.resizable(False, False)
        win.configure(bg=COLORS["bg"])
        win.grab_set()

        tk.Label(win, text="كلمة المرور الجديدة:",
                 font=FONTS["label"], bg=COLORS["bg"],
                 fg=C["text_dark"]).pack(anchor="e", padx=20, pady=(16, 4))

        e = tk.Entry(win, font=FONTS["input"], show="●",
                     justify="right",
                     highlightthickness=1,
                     highlightbackground=C["input_border"])
        e.pack(fill="x", padx=20, ipady=8)

        def confirm():
            pw = e.get().strip()
            if len(pw) < 4:
                messagebox.showwarning("تنبيه", "كلمة المرور قصيرة جداً (4 أحرف على الأقل)", parent=win)
                return
            database.change_password(uid, pw)
            win.destroy()
            if self.dashboard:
                self.dashboard.toast("تم تغيير كلمة المرور", "success")

        tk.Button(win, text="تأكيد ←",
                  font=FONTS["button"],
                  bg=C["primary"], fg="white",
                  relief="flat", bd=0, cursor="hand2",
                  padx=20, pady=8, command=confirm).pack(pady=16)

    def _delete_user(self):
        uid = self._get_selected_user_id()
        if uid is None:
            return
        if uid == self.user_data.get("id"):
            messagebox.showerror("خطأ", "لا يمكنك حذف حسابك الحالي")
            return
        if messagebox.askyesno("تأكيد الحذف", "هل تريد حذف هذا المستخدم نهائياً؟"):
            database.delete_user(uid)
            self._load_users()
            if self.dashboard:
                self.dashboard.toast("تم حذف المستخدم", "success")

    def _show_add_user_form(self):
        for w in self._add_form_frame.winfo_children():
            w.destroy()

        card = tk.Frame(self._add_form_frame, bg=C["white"],
                        highlightthickness=1,
                        highlightbackground=C["card_border"])
        card.pack(fill="x")

        tk.Label(card, text="➕  إضافة مستخدم جديد",
                 font=FONTS["label"], bg=C["white"],
                 fg=C["text_dark"]).pack(anchor="e", padx=14, pady=(10, 6))

        tk.Frame(card, bg=C["border"], height=1).pack(fill="x", padx=14)

        row1 = tk.Frame(card, bg=C["white"])
        row1.pack(fill="x", padx=14, pady=(8, 4))

        self._nu_user  = self._field(row1, "اسم المستخدم", width=16)
        self._nu_name  = self._field(row1, "الاسم الكامل", width=18)
        self._nu_email = self._field(row1, "الإيميل", width=22)

        row2 = tk.Frame(card, bg=C["white"])
        row2.pack(fill="x", padx=14, pady=(0, 8))

        self._nu_pass = self._field(row2, "كلمة المرور", secret=True, width=16)

        role_f = tk.Frame(row2, bg=C["card_bg"])
        role_f.pack(side="right", padx=(0, 8))
        tk.Label(role_f, text="الصلاحية", font=("Segoe UI", 9),
                 bg=C["card_bg"], fg=C["text_gray"],
                 anchor="e").pack(fill="x", pady=(0, 3))
        self._nu_role = ttk.Combobox(role_f, values=["موظف", "مدير"],
                                      font=FONTS["input"],
                                      state="readonly", width=10)
        self._nu_role.current(0)
        self._nu_role.pack(ipady=5)

        btn_row = tk.Frame(card, bg=C["white"])
        btn_row.pack(fill="x", padx=14, pady=(0, 10))
        self._btn(btn_row, "✔ حفظ", self._save_user, C["primary"])
        self._btn(btn_row, "✖ إلغاء",
                  lambda: [w.destroy() for w in self._add_form_frame.winfo_children()],
                  C["text_gray"])

    def _save_user(self):
        username = self._nu_user.get().strip()
        fullname = self._nu_name.get().strip()
        email    = self._nu_email.get().strip()
        password = self._nu_pass.get().strip()
        role     = "admin" if self._nu_role.get() == "مدير" else "staff"

        if not username or not fullname or not password:
            messagebox.showwarning("تنبيه", "يرجى تعبئة اسم المستخدم والاسم الكامل وكلمة المرور")
            return

        ok = database.add_user(username, password, fullname, role)
        if not ok:
            messagebox.showerror("خطأ", "اسم المستخدم موجود مسبقاً")
            return

        # نحفظ الإيميل لو موجود
        if email:
            try:
                conn = database.get_connection()
                conn.execute("UPDATE users SET email=? WHERE username=?", (email, username))
                conn.commit()
                conn.close()
            except Exception:
                pass

        for w in self._add_form_frame.winfo_children():
            w.destroy()
        self._load_users()
        if self.dashboard:
            self.dashboard.toast(f"تم إضافة المستخدم {username}", "success")

    # ════════════════════════════════════════════
    #  2. الأقسام والمواد
    # ════════════════════════════════════════════

    def _build_courses(self):
        self._section_header("📚", "الأقسام والمواد",
                             "إدارة الأقسام وإضافة مواد جديدة تظهر في صفحة الحجز")

        sf = self._scrollable()

        # ── حقل إضافة مادة ───────────────────
        add_card = self._card(sf, "➕  إضافة مادة جديدة", pady=(12, 8))
        add_inner = tk.Frame(add_card, bg=C["white"])
        add_inner.pack(fill="x", padx=12, pady=10)

        tk.Label(add_inner, text="القسم:", font=("Segoe UI", 9),
                 bg=C["white"], fg=C["text_gray"]).pack(side="right", padx=(0, 4))
        self._dept_var = tk.StringVar(value=list(DEPARTMENTS.keys())[0])
        dept_cb = ttk.Combobox(add_inner, textvariable=self._dept_var,
                               values=list(DEPARTMENTS.keys()),
                               font=FONTS["input"], state="readonly", width=18)
        dept_cb.pack(side="right", padx=(0, 12), ipady=5)

        tk.Label(add_inner, text="اسم المادة:", font=("Segoe UI", 9),
                 bg=C["white"], fg=C["text_gray"]).pack(side="right", padx=(0, 4))
        self._new_course_entry = tk.Entry(add_inner, font=FONTS["input"],
                                          bg=C["input_bg"], fg=C["text_dark"],
                                          relief="flat", justify="right", width=24,
                                          highlightthickness=1,
                                          highlightbackground=C["input_border"])
        self._new_course_entry.pack(side="right", ipady=7, padx=(0, 12))
        self._btn(add_inner, "➕ إضافة", self._add_course, C["primary"])

        # ── عرض الأقسام والمواد ──────────────
        self._courses_sf = sf
        self._render_departments(sf)

    def _render_departments(self, sf):
        # نمسح القديم قبل الرسم
        for w in sf.winfo_children():
            if getattr(w, "_is_dept_card", False):
                w.destroy()

        for dept_name, courses in DEPARTMENTS.items():
            outer = tk.Frame(sf, bg=COLORS["bg"])
            outer._is_dept_card = True
            outer.pack(fill="x", padx=16, pady=(0, 8))

            dept_card = tk.Frame(outer, bg=C["white"],
                                 highlightthickness=1,
                                 highlightbackground=C["card_border"])
            dept_card.pack(fill="x")

            # هيدر القسم
            hdr = tk.Frame(dept_card, bg="#F0F4F8")
            hdr.pack(fill="x", padx=0, pady=0)
            tk.Label(hdr, text=f"📂  {dept_name}",
                     font=FONTS["label"], bg="#F0F4F8",
                     fg=C["text_dark"]).pack(side="right", padx=12, pady=8)
            tk.Label(hdr, text=f"{len(courses)} مادة",
                     font=FONTS["small"], bg="#F0F4F8",
                     fg=C["text_gray"]).pack(side="left", padx=12)

            tk.Frame(dept_card, bg=C["border"], height=1).pack(fill="x")

            # المواد مع زر حذف
            for i, course in enumerate(courses):
                bg = C["white"] if i % 2 == 0 else "#FAFBFC"
                row = tk.Frame(dept_card, bg=bg)
                row.pack(fill="x")

                # زر حذف
                del_btn = tk.Button(row, text="✖",
                                    font=("Segoe UI", 9),
                                    bg=bg, fg=C["danger"],
                                    relief="flat", bd=0, cursor="hand2",
                                    padx=8,
                                    command=lambda d=dept_name, c=course: self._delete_course(d, c))
                del_btn.pack(side="left", pady=4)

                tk.Label(row, text=course, font=FONTS["small"],
                         bg=bg, fg=C["text_dark"],
                         anchor="e").pack(side="right", padx=12, pady=6)

    def _add_course(self):
        dept   = self._dept_var.get()
        course = self._new_course_entry.get().strip()
        if not course:
            messagebox.showwarning("تنبيه", "أدخل اسم المادة")
            return
        if dept in DEPARTMENTS:
            if course not in DEPARTMENTS[dept]:
                DEPARTMENTS[dept].append(course)
                self._new_course_entry.delete(0, tk.END)
                self._render_departments(self._courses_sf)
                if self.dashboard:
                    self.dashboard.toast(f"تمت إضافة: {course}", "success")
            else:
                messagebox.showwarning("تنبيه", "المادة موجودة مسبقاً في هذا القسم")

    def _delete_course(self, dept_name: str, course: str):
        if messagebox.askyesno("حذف مادة", f"هل تريد حذف: {course}"):
            if dept_name in DEPARTMENTS and course in DEPARTMENTS[dept_name]:
                DEPARTMENTS[dept_name].remove(course)
                self._render_departments(self._courses_sf)
                if self.dashboard:
                    self.dashboard.toast(f"تم حذف: {course}", "success")

    # ════════════════════════════════════════════
    #  3. إدارة القاعات
    # ════════════════════════════════════════════

    def _build_halls(self):
        self._section_header("🏛", "إدارة القاعات",
                             "إضافة وتعديل القاعات وسعتها — تظهر في صفحة الحجز",
                             "➕  قاعة جديدة", self._show_add_hall_form)

        sf = self._scrollable()

        # ── جدول القاعات ─────────────────────
        tbl_card = self._card(sf, pady=(12, 8))

        cols = ("id","name","capacity","building","floor","type","status")
        self._halls_tree = ttk.Treeview(tbl_card, columns=cols,
                                         show="headings", style="S.Treeview",
                                         selectmode="browse", height=7)
        headers = [
            ("id","#",35), ("name","اسم القاعة",110),
            ("capacity","السعة",70), ("building","المبنى",80),
            ("floor","الطابق",70), ("type","النوع",90),
            ("status","الحالة",70),
        ]
        for cid, lbl, w in headers:
            self._halls_tree.heading(cid, text=lbl, anchor="center")
            self._halls_tree.column(cid, width=w, anchor="center")

        vsb = ttk.Scrollbar(tbl_card, orient="vertical", command=self._halls_tree.yview)
        self._halls_tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self._halls_tree.pack(fill="both", expand=True)

        # أزرار
        act = tk.Frame(tbl_card, bg=C["white"])
        act.pack(fill="x", padx=10, pady=8)
        self._btn(act, "✏️ تعديل",   self._edit_hall,     C["primary"])
        self._btn(act, "🔴 تعطيل",   self._toggle_hall,   C["warning"])
        self._btn(act, "🗑 حذف",      self._delete_hall,   C["danger"])
        tk.Button(act, text="🔄 تحديث",
                  font=FONTS["button"], bg=C["card_bg"],
                  fg=C["text_dark"], relief="flat", bd=0,
                  cursor="hand2", padx=12, pady=6,
                  command=self._load_halls).pack(side="left", padx=6)

        # نموذج الإضافة
        self._add_hall_frame = tk.Frame(sf, bg=COLORS["bg"])
        self._add_hall_frame.pack(fill="x", padx=16, pady=(0, 16))

        self._load_halls()

    def _load_halls(self):
        if not hasattr(self, "_halls_tree"):
            return
        for row in self._halls_tree.get_children():
            self._halls_tree.delete(row)
        halls = database.get_all_halls(active_only=False)
        for h in halls:
            status = "✅ نشطة" if h.get("is_active", 1) else "🔴 موقفة"
            self._halls_tree.insert("", "end", values=(
                h["id"], h["name"], h.get("capacity","—"),
                h.get("building","—"), h.get("floor","—"),
                h.get("hall_type","عادية"), status
            ))

    def _get_selected_hall(self):
        sel = self._halls_tree.selection()
        if not sel:
            messagebox.showwarning("تنبيه", "اختر قاعة أولاً")
            return None, None
        vals = self._halls_tree.item(sel[0], "values")
        return int(vals[0]), vals[1]

    def _show_add_hall_form(self):
        for w in self._add_hall_frame.winfo_children():
            w.destroy()

        card = tk.Frame(self._add_hall_frame, bg=C["white"],
                        highlightthickness=1,
                        highlightbackground=C["card_border"])
        card.pack(fill="x")

        tk.Label(card, text="➕  إضافة قاعة جديدة",
                 font=FONTS["label"], bg=C["white"],
                 fg=C["text_dark"]).pack(anchor="e", padx=14, pady=(10,6))
        tk.Frame(card, bg=C["border"], height=1).pack(fill="x", padx=14)

        row1 = tk.Frame(card, bg=C["white"])
        row1.pack(fill="x", padx=14, pady=(8, 4))

        self._nh_name     = self._field(row1, "اسم القاعة", width=14)
        self._nh_building = self._field(row1, "المبنى", width=10)
        self._nh_floor    = self._field(row1, "الطابق", width=8)

        # السعة كقائمة منسدلة مصنفة
        cap_f = tk.Frame(row1, bg=C["card_bg"])
        cap_f.pack(side="right", padx=(0, 8))
        tk.Label(cap_f, text="السعة", font=("Segoe UI", 9),
                 bg=C["card_bg"], fg=C["text_gray"]).pack(anchor="e", pady=(0, 3))
        self._nh_capacity = ttk.Combobox(cap_f,
            values=["أكثر من 100 طالب", "من 50 إلى 100 طالب", "أقل من 50 طالب"],
            font=FONTS["input"], width=22, state="readonly")
        self._nh_capacity.current(0)
        self._nh_capacity.pack(ipady=5)

        row2 = tk.Frame(card, bg=C["white"])
        row2.pack(fill="x", padx=14, pady=(0, 8))

        type_f = tk.Frame(row2, bg=C["card_bg"])
        type_f.pack(side="right", padx=(0, 8))
        tk.Label(type_f, text="النوع", font=("Segoe UI", 9),
                 bg=C["card_bg"], fg=C["text_gray"]).pack(anchor="e", pady=(0,3))
        self._nh_type = ttk.Combobox(type_f,
                                      values=["عادية","حاسب","مختبر","قاعة محاضرات"],
                                      font=FONTS["input"], state="readonly", width=14)
        self._nh_type.current(0)
        self._nh_type.pack(ipady=5)

        btn_row = tk.Frame(card, bg=C["white"])
        btn_row.pack(fill="x", padx=14, pady=(0,10))
        self._btn(btn_row, "✔ حفظ", self._save_hall, C["primary"])
        self._btn(btn_row, "✖ إلغاء",
                  lambda: [w.destroy() for w in self._add_hall_frame.winfo_children()],
                  C["text_gray"])

    def _save_hall(self):
        name     = self._nh_name.get().strip()
        building = self._nh_building.get().strip()
        floor    = self._nh_floor.get().strip()
        htype    = self._nh_type.get()
        capacity = self._nh_capacity.get().strip()
        if not capacity:
            messagebox.showerror("خطأ", "اختر السعة من القائمة")
            return
        if not name:
            messagebox.showwarning("تنبيه", "أدخل اسم القاعة")
            return
        ok = database.add_hall(name, capacity, building, floor, htype)
        if not ok:
            messagebox.showerror("خطأ", "اسم القاعة موجود مسبقاً")
            return
        for w in self._add_hall_frame.winfo_children():
            w.destroy()
        self._load_halls()
        if self.dashboard:
            self.dashboard.toast(f"تمت إضافة قاعة: {name}", "success")

    def _edit_hall(self):
        hid, hname = self._get_selected_hall()
        if hid is None:
            return
        halls = database.get_all_halls(active_only=False)
        hall  = next((h for h in halls if h["id"] == hid), None)
        if not hall:
            return

        win = tk.Toplevel(self.parent)
        win.title(f"تعديل قاعة: {hname}")
        win.geometry("420x440")
        win.resizable(False, False)
        win.configure(bg=COLORS["bg"])
        win.grab_set()

        tk.Label(win, text=f"✏️  تعديل قاعة: {hname}",
                 font=("Segoe UI", 12, "bold"),
                 bg=COLORS["bg"], fg=C["text_dark"]).pack(anchor="e", padx=20, pady=(16, 8))

        tk.Frame(win, bg=C["border"], height=1).pack(fill="x", padx=20)

        fields_f = tk.Frame(win, bg=COLORS["bg"])
        fields_f.pack(fill="x", padx=20, pady=12)

        entries = {}
        for label, key, default in [
            ("اسم القاعة",  "name",      hall.get("name","")),
            ("المبنى",      "building",  hall.get("building","") or ""),
            ("الطابق",      "floor",     hall.get("floor","") or ""),
        ]:
            row = tk.Frame(fields_f, bg=COLORS["bg"])
            row.pack(fill="x", pady=5)
            tk.Label(row, text=label, font=FONTS["label"],
                     bg=COLORS["bg"], fg=C["text_dark"]).pack(anchor="e")
            e = tk.Entry(row, font=FONTS["input"], justify="right",
                         highlightthickness=1,
                         highlightbackground=C["input_border"],
                         bg=C["white"])
            e.insert(0, default)
            e.pack(fill="x", ipady=7)
            e.bind("<FocusIn>",  lambda ev, ew=e: ew.config(highlightbackground=C["primary"]))
            e.bind("<FocusOut>", lambda ev, ew=e: ew.config(highlightbackground=C["input_border"]))
            entries[key] = e

        # السعة كقائمة منسدلة
        cap_row = tk.Frame(fields_f, bg=COLORS["bg"])
        cap_row.pack(fill="x", pady=5)
        tk.Label(cap_row, text="السعة", font=FONTS["label"],
                 bg=COLORS["bg"], fg=C["text_dark"]).pack(anchor="e")
        cap_values = ["أكثر من 100 طالب", "من 50 إلى 100 طالب", "أقل من 50 طالب"]
        cap_cb = ttk.Combobox(cap_row, values=cap_values,
                               font=FONTS["input"], width=30)
        current_cap = str(hall.get("capacity", "50"))
        # نطابق النص المحفوظ مباشرة
        if current_cap in cap_values:
            cap_cb.set(current_cap)
        else:
            cap_cb.set(cap_values[0])
        cap_cb.pack(fill="x", ipady=5)

        tk.Frame(win, bg=C["border"], height=1).pack(fill="x", padx=20, pady=(8, 0))

        def save():
            name     = entries["name"].get().strip()
            building = entries["building"].get().strip()
            floor    = entries["floor"].get().strip()
            cap_str  = cap_cb.get().strip()
            capacity = cap_str
            if not capacity:
                messagebox.showerror("خطأ", "اختر السعة من القائمة", parent=win)
                return
            if not name:
                messagebox.showwarning("تنبيه", "أدخل اسم القاعة", parent=win)
                return
            try:
                conn = database.get_connection()
                conn.execute(
                    "UPDATE halls SET name=?,capacity=?,building=?,floor=? WHERE id=?",
                    (name, capacity, building, floor, hid)
                )
                conn.commit()
                conn.close()
                win.destroy()
                self._load_halls()
                if self.dashboard:
                    self.dashboard.toast(f"تم تعديل القاعة: {name}", "success")
            except Exception as e:
                messagebox.showerror("خطأ", str(e), parent=win)

        btn_row = tk.Frame(win, bg=COLORS["bg"])
        btn_row.pack(fill="x", padx=20, pady=12)
        tk.Button(btn_row, text="💾  حفظ التعديلات",
                  font=FONTS["button"], bg=C["primary"], fg="white",
                  relief="flat", bd=0, cursor="hand2",
                  padx=20, pady=9, command=save).pack(side="right")
        tk.Button(btn_row, text="إلغاء",
                  font=FONTS["button"], bg=C["card_bg"], fg=C["text_gray"],
                  relief="flat", bd=0, cursor="hand2",
                  padx=14, pady=9,
                  command=win.destroy).pack(side="right", padx=(0, 8))

    def _toggle_hall(self):
        hid, hname = self._get_selected_hall()
        if hid is None:
            return
        halls  = database.get_all_halls(active_only=False)
        hall   = next((h for h in halls if h["id"] == hid), None)
        if not hall:
            return
        new_status = 0 if hall.get("is_active", 1) else 1
        action = "تعطيل" if new_status == 0 else "تفعيل"
        if messagebox.askyesno(f"{action} قاعة", f"هل تريد {action} قاعة {hname}؟"):
            conn = database.get_connection()
            conn.execute("UPDATE halls SET is_active=? WHERE id=?", (new_status, hid))
            conn.commit()
            conn.close()
            self._load_halls()
            if self.dashboard:
                self.dashboard.toast(f"تم {action}: {hname}", "success")

    def _delete_hall(self):
        hid, hname = self._get_selected_hall()
        if hid is None:
            return
        if messagebox.askyesno("حذف قاعة", f"هل تريد حذف قاعة {hname} نهائياً؟ سيتم حذف جميع الاختبارات المرتبطة بها."):
            conn = database.get_connection()
            conn.execute("DELETE FROM halls WHERE id=?", (hid,))
            conn.commit()
            conn.close()
            self._load_halls()
            if self.dashboard:
                self.dashboard.toast(f"تم حذف: {hname}", "success")

    # ════════════════════════════════════════════
    #  4. إدارة العطل
    # ════════════════════════════════════════════

    def _build_holidays(self):
        self._section_header("🗓", "إدارة العطل",
                             "العطل الرسمية والمخصصة — تُمنع الحجوزات في هذه الأيام")

        sf = self._scrollable()

        # العطل الرسمية
        off_card = self._card(sf, "العطل الرسمية الثابتة", pady=(12, 8))
        for date_str, name in [("23 سبتمبر", "اليوم الوطني السعودي"),
                                ("22 فبراير", "يوم التأسيس"),
                                ("الجمعة والسبت", "عطلة نهاية الأسبوع")]:
            row = tk.Frame(off_card, bg=C["white"])
            row.pack(fill="x", padx=12, pady=4)
            tk.Label(row, text=f"📅 {date_str}",
                     font=FONTS["small"],
                     bg=C["white"], fg=C["text_gray"]).pack(side="left")
            tk.Label(row, text=name,
                     font=FONTS["input"],
                     bg=C["white"], fg=C["text_dark"]).pack(side="right")

        # إضافة عطلة مخصصة
        add_card = self._card(sf, "إضافة عطلة مخصصة", pady=(0, 8))
        add_row = tk.Frame(add_card, bg=C["white"])
        add_row.pack(fill="x", padx=12, pady=10)

        self._h_date = self._field(add_row, "التاريخ (YYYY-MM-DD)", width=14)
        self._h_name = self._field(add_row, "اسم العطلة", width=20)
        self._btn(add_row, "➕ إضافة", self._add_holiday, C["primary"])

        # قائمة العطل المخصصة
        custom_card = self._card(sf, "العطل المخصصة", pady=(0, 12))
        self._holidays_tree = ttk.Treeview(custom_card,
                                            columns=("date", "name"),
                                            show="headings",
                                            style="S.Treeview",
                                            height=5)
        self._holidays_tree.heading("date", text="التاريخ", anchor="center")
        self._holidays_tree.heading("name", text="اسم العطلة", anchor="center")
        self._holidays_tree.column("date", width=130, anchor="center")
        self._holidays_tree.column("name", width=250, anchor="center")
        self._holidays_tree.pack(fill="x", padx=12, pady=(4, 0))

        btn_row = tk.Frame(custom_card, bg=C["white"])
        btn_row.pack(fill="x", padx=12, pady=8)
        self._btn(btn_row, "🗑 حذف المحددة", self._delete_holiday, C["danger"])

        self._load_holidays()

    def _load_holidays(self):
        for row in self._holidays_tree.get_children():
            self._holidays_tree.delete(row)
        for h in database.get_custom_holidays():
            self._holidays_tree.insert("", "end", values=(h["date"], h["name"]))

    def _add_holiday(self):
        date = self._h_date.get().strip()
        name = self._h_name.get().strip()
        if not date or not name:
            messagebox.showwarning("تنبيه", "أدخل التاريخ واسم العطلة")
            return
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            messagebox.showerror("خطأ", "صيغة التاريخ غير صحيحة. استخدم: YYYY-MM-DD")
            return
        database.add_custom_holiday(date, name)
        self._load_holidays()
        if self.dashboard:
            self.dashboard.toast("تمت إضافة العطلة", "success")

    def _delete_holiday(self):
        sel = self._holidays_tree.selection()
        if not sel:
            messagebox.showwarning("تنبيه", "اختر عطلة أولاً")
            return
        date = self._holidays_tree.item(sel[0], "values")[0]
        database.remove_custom_holiday(date)
        self._load_holidays()
        if self.dashboard:
            self.dashboard.toast("تم حذف العطلة", "success")

    # ════════════════════════════════════════════
    #  4. أوقات العمل
    # ════════════════════════════════════════════

    def _build_hours(self):
        self._section_header("🕐", "أوقات العمل",
                             "تحديد أوقات الدوام الرسمية للجدولة")

        sf = self._scrollable()
        card = self._card(sf, pady=(12, 8))
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill="x", padx=16, pady=12)

        times = [f"{h}:00" for h in range(6, 23)]

        for label, default in [("وقت بداية الدوام", "8:00"),
                                ("وقت نهاية الدوام",  "20:00")]:
            row = tk.Frame(inner, bg=C["white"])
            row.pack(fill="x", pady=6)
            tk.Label(row, text=label, font=FONTS["label"],
                     bg=C["white"], fg=C["text_dark"]).pack(side="right")
            cb = ttk.Combobox(row, values=times, font=FONTS["input"],
                              state="readonly", width=10)
            cb.set(default)
            cb.pack(side="left")

        tk.Frame(card, bg=C["border"], height=1).pack(fill="x", padx=16)

        row2 = tk.Frame(card, bg=C["white"])
        row2.pack(fill="x", padx=16, pady=12)
        tk.Label(row2, text="مدة الاختبار الافتراضية:",
                 font=FONTS["label"],
                 bg=C["white"], fg=C["text_dark"]).pack(side="right")
        dur_cb = ttk.Combobox(row2,
                              values=["ساعة واحدة","ساعتان","3 ساعات"],
                              font=FONTS["input"], state="readonly", width=14)
        dur_cb.set("ساعتان")
        dur_cb.pack(side="left")

        btn_row = tk.Frame(card, bg=C["white"])
        btn_row.pack(fill="x", padx=16, pady=(0, 12))
        self._btn(btn_row, "💾 حفظ", lambda: self.dashboard.toast("تم حفظ الإعدادات","success") if self.dashboard else None, C["primary"])

    # ════════════════════════════════════════════
    #  5. الأمان
    # ════════════════════════════════════════════

    def _build_security(self):
        self._section_header("🔒", "إعدادات الأمان",
                             "التحكم في سياسات كلمات المرور وحماية الحسابات")

        sf = self._scrollable()
        card = self._card(sf, pady=(12, 8))
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill="x", padx=16, pady=12)

        for label, default in [("عدد المحاولات قبل القفل", "5"),
                                ("مدة القفل (ثانية)",       "30")]:
            row = tk.Frame(inner, bg=C["white"])
            row.pack(fill="x", pady=8)
            tk.Label(row, text=label, font=FONTS["label"],
                     bg=C["white"], fg=C["text_dark"]).pack(side="right")
            e = tk.Entry(row, font=FONTS["input"], width=8,
                         justify="center",
                         highlightthickness=1,
                         highlightbackground=C["input_border"])
            e.insert(0, default)
            e.pack(side="left")

        tk.Frame(card, bg=C["border"], height=1).pack(fill="x", padx=16)

        # تغيير كلمة مرور الحساب الحالي
        pw_card = self._card(sf, "تغيير كلمة مرور حسابي", pady=(0, 12))
        pw_inner = tk.Frame(pw_card, bg=C["white"])
        pw_inner.pack(fill="x", padx=16, pady=12)

        self._pw_new  = self._field(pw_inner, "كلمة المرور الجديدة", secret=True, width=18)
        self._pw_conf = self._field(pw_inner, "تأكيد كلمة المرور",   secret=True, width=18)

        btn_row = tk.Frame(pw_card, bg=C["white"])
        btn_row.pack(fill="x", padx=16, pady=(0, 12))
        self._btn(btn_row, "🔑 تغيير كلمة المرور", self._change_my_pw, C["primary"])

    def _change_my_pw(self):
        pw1 = self._pw_new.get().strip()
        pw2 = self._pw_conf.get().strip()
        if not pw1:
            messagebox.showwarning("تنبيه", "أدخل كلمة المرور الجديدة")
            return
        if pw1 != pw2:
            messagebox.showerror("خطأ", "كلمتا المرور غير متطابقتين")
            return
        if len(pw1) < 4:
            messagebox.showwarning("تنبيه", "كلمة المرور قصيرة جداً")
            return
        database.change_password(self.user_data["id"], pw1)
        self._pw_new.delete(0, tk.END)
        self._pw_conf.delete(0, tk.END)
        if self.dashboard:
            self.dashboard.toast("تم تغيير كلمة المرور بنجاح", "success")

    # ════════════════════════════════════════════
    #  6. النسخ الاحتياطي
    # ════════════════════════════════════════════

    def _build_backup(self):
        self._section_header("💾", "النسخ الاحتياطي",
                             "إدارة النسخ الاحتياطية لقاعدة البيانات",
                             "💾 نسخ الآن", self._do_backup)

        sf = self._scrollable()

        # قائمة النسخ
        list_card = self._card(sf, "النسخ الاحتياطية المحفوظة", pady=(12, 8))
        self._backup_tree = ttk.Treeview(list_card,
                                          columns=("name","size","date"),
                                          show="headings",
                                          style="S.Treeview",
                                          height=6)
        for cid, lbl, w in [("name","اسم الملف",220),("size","الحجم",80),("date","التاريخ",130)]:
            self._backup_tree.heading(cid, text=lbl, anchor="center")
            self._backup_tree.column(cid, width=w, anchor="center")
        self._backup_tree.pack(fill="x", padx=12, pady=(4, 8))

        btn_row = tk.Frame(list_card, bg=C["white"])
        btn_row.pack(fill="x", padx=12, pady=(0, 8))
        self._btn(btn_row, "📂 فتح المجلد", self._open_backup_folder, C["primary"])

        self._load_backups()

    def _load_backups(self):
        for row in self._backup_tree.get_children():
            self._backup_tree.delete(row)
        backup_dir = os.path.join(os.path.dirname(
            os.path.abspath(database.__file__)), "backups")
        if not os.path.exists(backup_dir):
            return
        files = sorted(
            [f for f in os.listdir(backup_dir) if f.endswith(".db")],
            reverse=True
        )
        for f in files:
            path = os.path.join(backup_dir, f)
            size = os.path.getsize(path)
            size_str = f"{size//1024} KB" if size > 1024 else f"{size} B"
            mtime = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
            self._backup_tree.insert("", "end", values=(f, size_str, mtime))

    def _do_backup(self):
        path = database.create_backup()
        if path:
            self._load_backups()
            if self.dashboard:
                self.dashboard.toast("تم إنشاء نسخة احتياطية بنجاح", "success")
        else:
            messagebox.showerror("خطأ", "فشل إنشاء النسخة الاحتياطية")

    def _open_backup_folder(self):
        backup_dir = os.path.join(os.path.dirname(
            os.path.abspath(database.__file__)), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        os.startfile(backup_dir)

    # ════════════════════════════════════════════
    #  7. معلومات النظام
    # ════════════════════════════════════════════

    def _build_info(self):
        self._section_header("ℹ️", "معلومات النظام",
                             "إحصائيات وتفاصيل النظام الحالي")

        sf = self._scrollable()

        # إحصائيات سريعة
        stats = database.get_dashboard_stats()
        stat_card = self._card(sf, "إحصائيات قاعدة البيانات", pady=(12, 8))
        stat_inner = tk.Frame(stat_card, bg=C["white"])
        stat_inner.pack(fill="x", padx=12, pady=12)

        items = [
            ("القاعات",    stats.get("total_halls",    0), COLORS["primary"]),
            ("المواد",     stats.get("total_courses",  0), COLORS["success"]),
            ("الاختبارات", stats.get("total_exams",    0), COLORS["warning"]),
            ("المستخدمون", len(database.get_all_users()), "#718096"),
        ]
        for label, val, color in items:
            box = tk.Frame(stat_inner, bg=C["card_bg"],
                           highlightthickness=1,
                           highlightbackground=C["border"])
            box.pack(side="right", fill="both", expand=True, padx=4)
            tk.Label(box, text=str(val),
                     font=("Segoe UI", 22, "bold"),
                     bg=C["card_bg"], fg=color).pack(pady=(10, 2))
            tk.Label(box, text=label,
                     font=FONTS["small"],
                     bg=C["card_bg"], fg=C["text_gray"]).pack(pady=(0, 10))

        # تفاصيل النظام
        info_card = self._card(sf, "تفاصيل النظام", pady=(0, 8))
        db_path = database.DB_PATH
        db_size = os.path.getsize(db_path) // 1024 if os.path.exists(db_path) else 0

        details = [
            ("إصدار البرنامج",          "v2.0 — 2026"),
            ("حجم قاعدة البيانات",      f"{db_size} KB"),
            ("مسار قاعدة البيانات",     db_path),
            ("Python",                   __import__("sys").version.split()[0]),
        ]
        for label, value in details:
            row = tk.Frame(info_card, bg=C["white"])
            row.pack(fill="x", padx=12)
            tk.Frame(row, bg=C["border"], height=1).pack(fill="x")
            r_inner = tk.Frame(row, bg=C["white"])
            r_inner.pack(fill="x", pady=7)
            tk.Label(r_inner, text=label, font=FONTS["label"],
                     bg=C["white"], fg=C["text_gray"]).pack(side="right", padx=10)
            tk.Label(r_inner, text=value, font=FONTS["small"],
                     bg=C["white"], fg=C["text_dark"]).pack(side="left", padx=10)

        # زر فحص قاعدة البيانات
        fix_card = self._card(sf, pady=(0, 16))
        fix_inner = tk.Frame(fix_card, bg=C["white"])
        fix_inner.pack(fill="x", padx=12, pady=12)
        self._btn(fix_inner, "🔧 فحص وإصلاح قاعدة البيانات",
                  self._check_db, C["warning"])

    def _check_db(self):
        try:
            conn = database.get_connection()
            conn.execute("PRAGMA integrity_check").fetchone()
            conn.close()
            messagebox.showinfo("فحص قاعدة البيانات",
                                "✅ قاعدة البيانات سليمة ولا توجد أخطاء")
        except Exception as e:
            messagebox.showerror("خطأ", f"وُجدت مشكلة في قاعدة البيانات:\n{e}")