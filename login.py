"""
====================================================
  ملف شاشة تسجيل الدخول - login.py
  مشروع: نظام جدولة اختبارات القاعات
  التصميم: مستوحى من واجهة جامعة الأمير سطام الرسمية
====================================================
"""

import tkinter as tk
from tkinter import ttk
import database
import math
from datetime import datetime, timedelta
from theme import COLORS, FONTS

try:
    import logo_utils
except ImportError:
    logo_utils = None

# ── ألوان التصميم الجديد ──────────────────────────
G = {
    "green":       "#0F6E56",
    "green_dark":  "#085041",
    "green_light": "#F0FFF4",
    "green_mid":   "#E1F5EE",
    "header_bg":   "#FFFFFF",
    "header_brd":  "#E2E8F0",
    "body_bg":     "#F7F9FC",
    "left_bg":     "#0F6E56",
    "right_bg":    "#FFFFFF",
    "field_brd":   "#CBD5E0",
    "field_focus": "#0F6E56",
    "field_bg":    "#FFFFFF",
    "text_dark":   "#1A202C",
    "text_gray":   "#718096",
    "text_light":  "#A0AEC0",
    "error_bg":    "#FFF5F5",
    "error_fg":    "#C53030",
    "error_brd":   "#FC8181",
    "white_20":    "#FFFFFF33",
    "white_40":    "#FFFFFF66",
    "white_60":    "#FFFFFF99",
}


class LoginWindow:
    def __init__(self):
        database.initialize_database()
        self.root = tk.Tk()
        self._locked_until  = None
        self._countdown_id  = None
        self._anim_job      = None
        self._anim_tick     = 0
        self._show_password = False
        self._setup_window()
        self._build_ui()
        self._start_animation()

    # ════════════════════════════════════════════
    #  إعداد النافذة
    # ════════════════════════════════════════════

    def _setup_window(self):
        self.root.title("نظام جدولة اختبارات القاعات")
        self.root.configure(bg=G["body_bg"])
        self.root.resizable(False, False)

        w, h = 900, 540
        sw   = self.root.winfo_screenwidth()
        sh   = self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        icon = tk.PhotoImage(width=1, height=1)
        self.root.iconphoto(True, icon)

    # ════════════════════════════════════════════
    #  بناء الواجهة الكاملة
    # ════════════════════════════════════════════

    def _build_ui(self):
        # ── الهيكل الرئيسي: أخضر يسار كامل + أبيض يمين ──
        main = tk.Frame(self.root, bg=G["body_bg"])
        main.pack(fill="both", expand=True)

        # يسار: الجانب الأخضر (من فوق لتحت كامل)
        self._build_left_visual(main)

        # يمين: الهيدر + الفورم
        right = tk.Frame(main, bg=G["body_bg"])
        right.pack(side="left", fill="both", expand=True)

        self._build_header(right)
        self._build_right_form(right)

    # ── الهيدر ────────────────────────────────
    def _build_header(self, parent):
        hdr = tk.Frame(parent, bg=G["header_bg"],
                       highlightthickness=1,
                       highlightbackground=G["header_brd"])
        hdr.pack(fill="x")

        inner = tk.Frame(hdr, bg=G["header_bg"])
        inner.pack(fill="x", padx=20, pady=10)

        # شعار + اسم الجامعة (يمين)
        logo_frame = tk.Frame(inner, bg=G["header_bg"])
        logo_frame.pack(side="right")

        # شعار الجامعة الحقيقي
        self._hdr_logo = None
        if logo_utils:
            try:
                self._hdr_logo = logo_utils.get_logo_login()
            except Exception:
                pass

        if self._hdr_logo:
            # الشعار فيه اسم الجامعة — ما نحتاج نص إضافي
            tk.Label(logo_frame, image=self._hdr_logo,
                     bg=G["header_bg"]).pack(side="right", padx=(0, 10))
        else:
            # fallback: إيموجي + نص
            logo_box = tk.Frame(logo_frame, bg=G["green"],
                                width=44, height=44)
            logo_box.pack(side="right", padx=(0, 10))
            logo_box.pack_propagate(False)
            tk.Label(logo_box, text="🏛",
                     font=("Segoe UI Emoji", 20),
                     bg=G["green"], fg="white").place(relx=0.5, rely=0.5, anchor="center")
            txt_frame = tk.Frame(logo_frame, bg=G["header_bg"])
            txt_frame.pack(side="right")
            tk.Label(txt_frame, text="جامعة الأمير سطام بن عبدالعزيز",
                     font=("Segoe UI", 11, "bold"),
                     bg=G["header_bg"], fg=G["text_dark"],
                     anchor="e").pack(anchor="e")
            tk.Label(txt_frame, text="Prince Sattam bin Abdulaziz University",
                     font=("Segoe UI", 9),
                     bg=G["header_bg"], fg=G["text_gray"],
                     anchor="e").pack(anchor="e")

        # يسار: اسم النظام
        left_frame = tk.Frame(inner, bg=G["header_bg"])
        left_frame.pack(side="left")

        tk.Frame(left_frame, bg=G["header_brd"],
                 width=1, height=30).pack(side="left", padx=12)
        tk.Label(left_frame, text="نظام جدولة الاختبارات",
                 font=("Segoe UI", 10),
                 bg=G["header_bg"], fg=G["text_gray"]).pack(side="left")

    # ── الجانب الأخضر (كامل من فوق لتحت) ────────
    def _build_left_visual(self, parent):
        left = tk.Frame(parent, bg=G["left_bg"], width=380)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        # Canvas للرسوم المتحركة
        self._canvas = tk.Canvas(left, bg=G["left_bg"],
                                  highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self.root.after(200, self._draw_scene)

    def _draw_scene(self):
        c  = self._canvas
        w  = 380
        h  = 500
        c.delete("static")
        mx   = w // 2
        gy   = h - 65      # مستوى الأرض
        bx1  = mx - 70
        bx2  = mx + 70
        by1  = gy - 210    # قمة المبنى الرئيسي

        # ── دوائر زخرفية ─────────────────────
        for ox, oy, r, a in [(-50,-50,200,0.04),(w+50,h-50,180,0.03),(mx,h//2,130,0.03)]:
            c.create_oval(ox-r,oy-r,ox+r,oy+r,
                          outline=self._blend("#FFFFFF",G["left_bg"],a),
                          width=1, tags="static")

        # ── مباني خلفية ──────────────────────
        for bdata in [(mx-160,gy-130,50,130),(mx+110,gy-110,50,110),
                      (mx-240,gy-90,40,90),(mx+190,gy-100,40,100)]:
            bx,by,bww,bhh = bdata
            c.create_rectangle(bx,by,bx+bww,gy,
                               fill=self._blend("#FFFFFF",G["left_bg"],0.1),
                               outline="",tags="static")
            for wy2 in range(by+10,gy-20,22):
                for wx2 in range(bx+5,bx+bww-5,16):
                    c.create_rectangle(wx2,wy2,wx2+9,wy2+14,
                                       fill=self._blend("#FFFFFF",G["left_bg"],0.18),
                                       outline="",tags="static")

        # ── المبنى الرئيسي ────────────────────
        # هيكل
        c.create_rectangle(bx1,by1,bx2,gy,
                           fill=self._blend("#FFFFFF",G["left_bg"],0.18),
                           outline=self._blend("#FFFFFF",G["left_bg"],0.08),
                           tags="static")
        # واجهة زجاجية
        c.create_rectangle(bx1+6,by1+6,bx2-6,gy,
                           fill=self._blend("#AADDFF",G["left_bg"],0.1),
                           outline="",tags="static")
        # شبكة أفقية
        for yy in range(by1+20, gy-10, 22):
            c.create_line(bx1+6,yy,bx2-6,yy,
                          fill=self._blend("#FFFFFF",G["left_bg"],0.08),
                          width=0.8,tags="static")
        # شبكة عمودية
        for xx in range(bx1+25, bx2-6, 22):
            c.create_line(xx,by1+6,xx,gy,
                          fill=self._blend("#FFFFFF",G["left_bg"],0.08),
                          width=0.8,tags="static")
        # نوافذ
        for row in range(4):
            for col in range(4):
                wx3 = bx1+14+col*30
                wy3 = by1+18+row*40
                c.create_rectangle(wx3,wy3,wx3+18,wy3+26,
                                   fill=self._blend("#AADDFF",G["left_bg"],0.28+((row+col)%2)*0.06),
                                   outline="",tags="static")
        # الطابق الأرضي
        c.create_rectangle(bx1,gy-55,bx2,gy,
                           fill=self._blend("#FFFFFF",G["left_bg"],0.22),
                           outline="",tags="static")
        # الباب الرئيسي
        c.create_rectangle(mx-18,gy-50,mx+18,gy,
                           fill=self._blend("#FFFFFF",G["left_bg"],0.38),
                           outline="",tags="static")
        c.create_rectangle(mx-16,gy-48,mx-1,gy,
                           fill=self._blend("#AADDFF",G["left_bg"],0.2),
                           outline="",tags="static")
        c.create_rectangle(mx+1,gy-48,mx+16,gy,
                           fill=self._blend("#AADDFF",G["left_bg"],0.2),
                           outline="",tags="static")
        # البرج / القمة
        c.create_rectangle(mx-28,by1-28,mx+28,by1+2,
                           fill=self._blend("#FFFFFF",G["left_bg"],0.22),
                           outline="",tags="static")
        c.create_rectangle(mx-18,by1-52,mx+18,by1-26,
                           fill=self._blend("#FFFFFF",G["left_bg"],0.26),
                           outline="",tags="static")
        # قبة
        c.create_arc(mx-20,by1-74,mx+20,by1-52,
                     start=0,extent=180,
                     fill=self._blend("#FFFFFF",G["left_bg"],0.22),
                     outline="",tags="static",style="chord")
        # عمود سارية العلم
        c.create_line(mx,by1-52,mx,by1-110,
                      fill=self._blend("#FFFFFF",G["left_bg"],0.55),
                      width=2,tags="static")

        # ── المظلات (مدخل الجامعة) ────────────
        for msize,malpha in [(100,0.12),(70,0.08)]:
            c.create_polygon(mx-msize,gy-15,mx,gy-msize//2+10,mx+msize,gy-15,
                             fill=self._blend("#FFFFFF",G["left_bg"],malpha),
                             outline="",tags="static")
        c.create_rectangle(mx-4,gy-50,mx+4,gy,
                           fill=self._blend("#FFFFFF",G["left_bg"],0.3),
                           outline="",tags="static")

        # ── النخيل ───────────────────────────
        for px,ph in [(mx-100,80),(mx+100,72),(mx-160,58),(mx+160,62)]:
            # جذع منحنٍ
            c.create_line(px,gy,px+8,gy-ph,
                          fill=self._blend("#FFFFFF",G["left_bg"],0.32),
                          width=4,tags="static")
            # سعف
            tip_x,tip_y = px+8, gy-ph
            for ang in [-55,-35,-15,10,30,50,70]:
                rad = math.radians(ang-90)
                ex  = tip_x + math.cos(rad)*ph*0.45
                ey  = tip_y + math.sin(rad)*ph*0.45
                c.create_line(tip_x,tip_y,ex,ey,
                              fill=self._blend("#FFFFFF",G["left_bg"],0.32),
                              width=2,tags="static")

        # ── الأرضية والطريق ──────────────────
        c.create_rectangle(0,gy,w,h,
                           fill=self._blend("#000000",G["left_bg"],0.08),
                           outline="",tags="static")
        c.create_line(0,gy,w,gy,
                      fill=self._blend("#FFFFFF",G["left_bg"],0.15),
                      width=1,tags="static")
        # خط الطريق المتقطع
        for dashx in range(0,w,50):
            c.create_line(dashx,gy+18,dashx+28,gy+18,
                          fill=self._blend("#FFFFFF",G["left_bg"],0.15),
                          width=1.5,tags="static")

        # ── نص أسفل ──────────────────────────
        c.create_text(mx,h-18,
                      text="جامعة الأمير سطام بن عبدالعزيز",
                      font=("Segoe UI",8),
                      fill=self._blend("#FFFFFF",G["left_bg"],0.4),
                      anchor="center",tags="static")

        self._scene = {"w":w,"h":h,"mx":mx,"gy":gy,"by1":by1,"bx1":bx1,"bx2":bx2}

    # ── الأنيميشن ─────────────────────────────
    def _start_animation(self):
        self._anim_tick = 0
        self._car_x  = 400
        self._car_x2 = -60
        self._animate()

    def _animate(self):
        if not self.root.winfo_exists():
            return
        c = self._canvas
        c.delete("anim")

        sc = getattr(self, "_scene", None)
        if not sc:
            self._anim_job = self.root.after(40, self._animate)
            return

        w   = sc["w"]
        gy  = sc["gy"]
        mx  = sc["mx"]
        by1 = sc["by1"]
        t   = self._anim_tick

        # ── علم السعودية المتحرك ─────────────
        fw = 52    # عرض العلم
        fh = 32    # ارتفاع العلم
        fx = mx    # بداية العلم من العمود
        fy = by1 - 108  # قمة العلم

        steps = 12
        def wave_y(step, row_offset=0):
            t_ratio = step / steps
            return math.sin(math.radians(t * 4 + t_ratio * 200)) * 3.5 + row_offset

        # طبقات العلم السعودي: أخضر / أبيض / أخضر
        regions = [
            (0,    fh*0.38, "#1A7A4A"),   # أخضر علوي
            (fh*0.38, fh*0.62, "#EEEEEE"), # أبيض
            (fh*0.62, fh,    "#1A7A4A"),   # أخضر سفلي
        ]
        for (r_top, r_bot, color) in regions:
            pts = []
            for i in range(steps+1):
                t_r = i/steps
                pts.append(fx + t_r*fw)
                pts.append(fy + r_top + wave_y(i))
            for i in range(steps, -1, -1):
                t_r = i/steps
                pts.append(fx + t_r*fw)
                pts.append(fy + r_bot + wave_y(i))
            c.create_polygon(pts, fill=color, outline="", tags="anim")

        # حدود العلم
        border_pts = []
        for i in range(steps+1):
            border_pts += [fx+i/steps*fw, fy+wave_y(i)]
        for i in range(steps,-1,-1):
            border_pts += [fx+i/steps*fw, fy+fh+wave_y(i)]
        c.create_polygon(border_pts, outline=self._blend("#FFFFFF",G["left_bg"],0.2),
                         fill="", width=0.5, tags="anim")

        # النخلة في الشريط الأبيض
        mid_wave = math.sin(math.radians(t*4+100)) * 3.5
        sym_x = fx + fw*0.38
        sym_y = fy + fh*0.5 + mid_wave

        # جذع النخلة
        c.create_line(sym_x, sym_y+4, sym_x+1, sym_y-6,
                      fill="#1A7A4A", width=1.5, tags="anim")
        # رأس النخلة
        c.create_oval(sym_x-4, sym_y-10, sym_x+6, sym_y-4,
                      fill="#1A7A4A", outline="", tags="anim")
        # سعفات
        for ang in [-40,-20,0,20,40]:
            rad = math.radians(ang-90)
            ex = (sym_x+1) + math.cos(rad)*7
            ey = (sym_y-6) + math.sin(rad)*7
            c.create_line(sym_x+1, sym_y-6, ex, ey,
                          fill="#1A7A4A", width=1, tags="anim")

        # السيف
        sw_x = sym_x + 8
        sw_y = sym_y
        c.create_line(sw_x, sw_y+5, sw_x+12, sw_y-4,
                      fill="#1A7A4A", width=1.5, tags="anim")
        c.create_line(sw_x, sw_y+5, sw_x+11, sw_y+4,
                      fill="#1A7A4A", width=1.2, tags="anim")

        # ── السيارة 1: من اليمين لليسار ──────
        cx1 = self._car_x
        if -60 < cx1 < w+20:
            # جسم
            c.create_rectangle(cx1-18, gy-13, cx1+18, gy-1,
                               fill=self._blend("#FFFFFF",G["left_bg"],0.5),
                               outline="", tags="anim")
            # سقف
            c.create_rectangle(cx1-12, gy-21, cx1+12, gy-13,
                               fill=self._blend("#FFFFFF",G["left_bg"],0.38),
                               outline="", tags="anim")
            # زجاج
            c.create_rectangle(cx1-10, gy-20, cx1+10, gy-14,
                               fill=self._blend("#AADDFF",G["left_bg"],0.3),
                               outline="", tags="anim")
            # عجلات
            for wx in [cx1-10, cx1+10]:
                c.create_oval(wx-5,gy-5,wx+5,gy+3,
                              fill=self._blend("#FFFFFF",G["left_bg"],0.55),
                              outline="",tags="anim")
                c.create_oval(wx-2,gy-3,wx+2,gy+1,
                              fill=self._blend("#000000",G["left_bg"],0.15),
                              outline="",tags="anim")
            # مصباح
            c.create_rectangle(cx1-20,gy-10,cx1-17,gy-7,
                               fill=self._blend("#FFFF88",G["left_bg"],0.6),
                               outline="",tags="anim")

        # ── السيارة 2: من اليسار لليمين (أصغر) ─
        cx2 = self._car_x2
        if -50 < cx2 < w+20:
            c.create_rectangle(cx2-14,gy+8,cx2+14,gy+18,
                               fill=self._blend("#FFFFFF",G["left_bg"],0.4),
                               outline="",tags="anim")
            c.create_rectangle(cx2-9,gy+2,cx2+9,gy+9,
                               fill=self._blend("#FFFFFF",G["left_bg"],0.3),
                               outline="",tags="anim")
            for wx in [cx2-8,cx2+8]:
                c.create_oval(wx-4,gy+15,wx+4,gy+21,
                              fill=self._blend("#FFFFFF",G["left_bg"],0.45),
                              outline="",tags="anim")
            # مصباح
            c.create_rectangle(cx2+14,gy+10,cx2+17,gy+13,
                               fill=self._blend("#FFFF88",G["left_bg"],0.5),
                               outline="",tags="anim")

        # ── غيوم متحركة ──────────────────────
        cloud_off = math.sin(math.radians(t*0.5)) * 8
        for (clx, cly, clr, cla) in [
            (w*0.2+cloud_off, 35, 20, 0.08),
            (w*0.75-cloud_off, 25, 16, 0.06),
            (w*0.5+cloud_off*0.5, 50, 13, 0.05),
        ]:
            for ox, oy, or_ in [(0,0,1),(clr*0.7,clr*0.2,0.75),(-clr*0.6,clr*0.25,0.65)]:
                c.create_oval(clx+ox-or_*clr, cly+oy-or_*clr,
                              clx+ox+or_*clr, cly+oy+or_*clr,
                              fill=self._blend("#FFFFFF",G["left_bg"],cla),
                              outline="",tags="anim")

        # ── تحديث ────────────────────────────
        self._anim_tick = (self._anim_tick + 1) % 360
        self._car_x    -= 1.5
        self._car_x2   += 1.0
        if self._car_x  < -60: self._car_x  = w + 20
        if self._car_x2 > w+20: self._car_x2 = -50

        self._anim_job = self.root.after(40, self._animate)

    # ── الفورم ────────────────────────────────
    def _build_right_form(self, parent):
        right = tk.Frame(parent, bg=G["right_bg"])
        right.pack(side="left", fill="both", expand=True)

        # توسيط المحتوى
        center = tk.Frame(right, bg=G["right_bg"])
        center.place(relx=0.5, rely=0.5, anchor="center", width=320)

        tk.Label(center, text="تسجيل الدخول",
                 font=("Segoe UI", 20, "bold"),
                 bg=G["right_bg"], fg=G["text_dark"],
                 anchor="e").pack(anchor="e", pady=(0, 20))

        # حقل اسم المستخدم
        self._build_field(center, "اسم المستخدم", "أدخل اسم المستخدم",
                          False, "entry_username", "👤")

        # مسافة
        tk.Frame(center, bg=G["right_bg"], height=8).pack()

        # حقل كلمة المرور
        self._build_field(center, "كلمة المرور", "أدخل كلمة المرور",
                          True, "entry_password", "🔒")

        tk.Frame(center, bg=G["right_bg"], height=12).pack()

        # رسالة الخطأ
        self.lbl_error = tk.Label(center, text="",
                                   font=("Segoe UI", 9),
                                   bg=G["right_bg"], fg=G["error_fg"],
                                   wraplength=310, justify="right", anchor="e")
        self.lbl_error.pack(fill="x", pady=(0, 8))

        # زر الدخول
        self._build_login_btn(center)

        # شارة الأمان
        sec = tk.Frame(center, bg=G["right_bg"])
        sec.pack(pady=(16, 0))
        tk.Label(sec, text="🔐",
                 font=("Segoe UI Emoji", 11),
                 bg=G["right_bg"], fg=G["text_light"]).pack(side="right")
        tk.Label(sec, text=" نظام آمن ومحمي",
                 font=("Segoe UI", 9),
                 bg=G["right_bg"], fg=G["text_light"]).pack(side="right")

    def _build_field(self, parent, label, placeholder, secret, attr, icon):
        frame = tk.Frame(parent, bg=G["right_bg"])
        frame.pack(fill="x")

        # التسمية
        tk.Label(frame, text=label,
                 font=("Segoe UI", 9, "bold"),
                 bg=G["right_bg"], fg=G["text_dark"],
                 anchor="e").pack(fill="x", pady=(0, 5))

        # إطار الحقل
        outer = tk.Frame(frame, bg=G["field_brd"], padx=1, pady=1)
        outer.pack(fill="x")
        inner = tk.Frame(outer, bg=G["field_bg"])
        inner.pack(fill="x")

        # الأيقونة
        tk.Label(inner, text=icon,
                 font=("Segoe UI Emoji", 13),
                 bg=G["field_bg"], fg=G["text_light"],
                 width=2).pack(side="right", padx=(0, 4), pady=7)

        # فاصل
        tk.Frame(inner, bg=G["field_brd"], width=1).pack(side="right", fill="y", pady=4)

        # زر إظهار كلمة المرور
        if secret:
            self._eye_lbl = tk.Label(inner, text="👁",
                                      font=("Segoe UI Emoji", 12),
                                      bg=G["field_bg"], fg=G["text_light"],
                                      cursor="hand2")
            self._eye_lbl.pack(side="left", padx=(4, 8), pady=7)

        # حقل الإدخال
        show = "●" if secret else ""
        entry = tk.Entry(inner,
                         font=("Segoe UI", 11),
                         bg=G["field_bg"], fg=G["text_gray"],
                         relief="flat", bd=0,
                         show=show, justify="right",
                         insertbackground=G["green"])
        entry.pack(side="right", fill="x", expand=True, ipady=9, padx=(0, 8))
        entry.insert(0, placeholder)

        if secret:
            self._eye_lbl.bind("<Button-1>",
                               lambda e, en=entry: self._toggle_pw(en))
            self._pw_entry = entry

        def on_focus_in(e):
            if entry.get() == placeholder:
                entry.delete(0, tk.END)
                entry.config(fg=G["text_dark"],
                             bg=G["green_light"], show=show)
                inner.config(bg=G["green_light"])
            outer.config(bg=G["field_focus"])

        def on_focus_out(e):
            if entry.get() == "":
                entry.insert(0, placeholder)
                entry.config(fg=G["text_gray"],
                             bg=G["field_bg"], show="")
                inner.config(bg=G["field_bg"])
            outer.config(bg=G["field_brd"])

        entry.bind("<FocusIn>",  on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)
        setattr(self, attr, entry)
        setattr(self, f"_{attr}_ph", placeholder)

    def _toggle_pw(self, entry):
        self._show_password = not self._show_password
        ph = getattr(self, "_entry_password_ph", "أدخل كلمة المرور")
        if entry.get() != ph:
            entry.config(show="" if self._show_password else "●")
        if hasattr(self, "_eye_lbl"):
            self._eye_lbl.config(text="🙈" if self._show_password else "👁")

    def _build_login_btn(self, parent):
        self.btn = tk.Button(
            parent, text="دخول  ←",
            font=("Segoe UI", 11, "bold"),
            bg=G["green"], fg="white",
            relief="flat", bd=0, cursor="hand2",
            activebackground=G["green_dark"],
            activeforeground="white",
            command=self._handle_login
        )
        self.btn.pack(fill="x", ipady=11)
        self.btn.bind("<Enter>", lambda e: self.btn.config(bg=G["green_dark"]))
        self.btn.bind("<Leave>", lambda e: self.btn.config(bg=G["green"]))
        self.root.bind("<Return>", lambda e: self._handle_login())

    # ════════════════════════════════════════════
    #  منطق الدخول
    # ════════════════════════════════════════════

    def _get_val(self, entry, attr):
        ph  = getattr(self, f"_{attr}_ph", "")
        val = entry.get().strip()
        return "" if val == ph else val

    def _handle_login(self):
        if self._locked_until:
            return
        username = self._get_val(self.entry_username, "entry_username")
        password = self._get_val(self.entry_password, "entry_password")
        if not username or not password:
            self._show_error("يرجى إدخال اسم المستخدم وكلمة المرور")
            return
        self._loading()
        self.root.after(500, lambda: self._verify(username, password))

    def _verify(self, username, password):
        user, error = database.verify_login(username, password)
        if user:
            if self._anim_job:
                self.root.after_cancel(self._anim_job)
            user_data = user if isinstance(user, dict) else dict(user)
            self.root.destroy()
            from dashboard import DashboardWindow
            DashboardWindow(user_data).run()
        else:
            self._reset_btn()
            if "مقفل" in (error or ""):
                try:
                    secs = int("".join(c for c in error if c.isdigit()))
                except Exception:
                    secs = 30
                self._lockout(secs)
            else:
                self._show_error(error or "بيانات غير صحيحة")

    def _lockout(self, secs):
        self._locked_until = datetime.now() + timedelta(seconds=secs)
        self._countdown()

    def _countdown(self):
        if not self._locked_until:
            return
        rem = int((self._locked_until - datetime.now()).total_seconds())
        if rem <= 0:
            self._locked_until = None
            self._reset_btn()
            self.lbl_error.config(text="")
            return
        self.btn.config(text=f"🔒  حاول بعد {rem} ثانية",
                        state="disabled", bg=G["text_light"])
        self.lbl_error.config(text=f"⚠ الحساب مقفل مؤقتاً — {rem} ثانية",
                              fg=G["error_fg"])
        self._countdown_id = self.root.after(1000, self._countdown)

    def _show_error(self, msg):
        self.lbl_error.config(text=f"⚠  {msg}", fg=G["error_fg"])
        x, y = self.root.winfo_x(), self.root.winfo_y()
        for i in range(6):
            off = 7 if i % 2 == 0 else -7
            self.root.after(i*40, lambda o=off: self.root.geometry(f"+{x+o}+{y}"))
        self.root.after(260, lambda: self.root.geometry(f"+{x}+{y}"))

    def _loading(self):
        self.btn.config(text="جاري التحقق...", state="disabled",
                        bg=G["text_light"])
        self.lbl_error.config(text="")

    def _reset_btn(self):
        self.btn.config(text="دخول  ←", state="normal", bg=G["green"])

    # ════════════════════════════════════════════
    #  أدوات مساعدة
    # ════════════════════════════════════════════

    @staticmethod
    def _blend(fg: str, bg: str, alpha: float) -> str:
        """يمزج لونين بنسبة alpha."""
        def parse(h): return int(h[1:3],16), int(h[3:5],16), int(h[5:7],16)
        fr, fg_, fb = parse(fg)
        br, bg_, bb = parse(bg)
        r = int(br + (fr-br)*alpha)
        g = int(bg_ + (fg_-bg_)*alpha)
        b = int(bb + (fb-bb)*alpha)
        return f"#{max(0,min(255,r)):02x}{max(0,min(255,g)):02x}{max(0,min(255,b)):02x}"

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    LoginWindow().run()