"""
====================================================
  ملف التصدير - export.py
====================================================
"""
import os
import struct
import zlib
import base64
import io
from datetime import datetime


_PDF_LOGO_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAHgAAABdCAYAAABuBaJXAAArhElEQVR4nO2deZAdx33fP90z"
    "73773t4HdrGLxeI+lwAJgCRIihSpg4coWTIVWzHtyHEldpyk4qrkr/yRo/JHKpU/nKrY5Zw+"
    "pEixZMmmKPE+cRE3Fsdi78Xe9/3emenOHzPz9i1AUDSP4pOjH+oV3k7Pm+7pb/evf2e30Fpr"
    "/j+g219TCLFe5v0DEN4//NvFxnuK5e7F4j0/rxxAoQCQyI9UfkcdH6KN5s/vml9c0gBKIYTc"
    "AGixXGkQAoTfR4Jib5U+xLu0Aby70M8rL4L3EcrvGEB3qb+0XPxdncFKu+BJoOBoBmanuNh"
    "/k5xlsX/7LvZt2kzcNNx7lUbIjeD4nXk3+jDlcHfAP275h27j3zWAldYI4b52zrZ5d6iXS4O"
    "9jC0vYAkAjRCSlopqHmzbzv6tHdRFogBoRyOkQIv1iXu37lN3K/d+6LPLO2bkxy0vuUeh3n9G"
)

def _decode_png_raw(png_data):
    """
    يفك صورة PNG ويُعيد (width, height, rgb_bytes) بدون Pillow.
    يدعم RGBA و RGB فقط (color_type 2 أو 6)، بدون interlace.
    """
    if png_data[:8] != b'\x89PNG\r\n\x1a\n':
        return None

    pos = 8
    width = height = 0
    bit_depth = color_type = 0
    idat_chunks = []

    while pos < len(png_data):
        chunk_len = struct.unpack('>I', png_data[pos:pos+4])[0]
        chunk_type = png_data[pos+4:pos+8]
        chunk_data = png_data[pos+8:pos+8+chunk_len]
        pos += 12 + chunk_len  # 4 len + 4 type + data + 4 crc

        if chunk_type == b'IHDR':
            width = struct.unpack('>I', chunk_data[0:4])[0]
            height = struct.unpack('>I', chunk_data[4:8])[0]
            bit_depth = chunk_data[8]
            color_type = chunk_data[9]
        elif chunk_type == b'IDAT':
            idat_chunks.append(chunk_data)
        elif chunk_type == b'IEND':
            break

    if not idat_chunks or width == 0:
        return None

    # فك ضغط بيانات الصورة
    raw = zlib.decompress(b''.join(idat_chunks))

    # عدد البايتات لكل بكسل
    if color_type == 6:    # RGBA
        bpp = 4
    elif color_type == 2:  # RGB
        bpp = 3
    else:
        return None  # أنواع أخرى غير مدعومة

    stride = width * bpp  # بايتات البكسلات في كل صف (بدون filter byte)

    # فك فلتر PNG (كل صف يبدأ بـ filter byte)
    pixels = bytearray(height * stride)
    prev_row = bytearray(stride)

    for y in range(height):
        row_start = y * (stride + 1)
        filter_type = raw[row_start]
        raw_row = bytearray(raw[row_start+1:row_start+1+stride])

        if filter_type == 0:  # None
            pass
        elif filter_type == 1:  # Sub
            for x in range(bpp, stride):
                raw_row[x] = (raw_row[x] + raw_row[x - bpp]) & 0xFF
        elif filter_type == 2:  # Up
            for x in range(stride):
                raw_row[x] = (raw_row[x] + prev_row[x]) & 0xFF
        elif filter_type == 3:  # Average
            for x in range(stride):
                a = raw_row[x - bpp] if x >= bpp else 0
                raw_row[x] = (raw_row[x] + (a + prev_row[x]) // 2) & 0xFF
        elif filter_type == 4:  # Paeth
            for x in range(stride):
                a = raw_row[x - bpp] if x >= bpp else 0
                b = prev_row[x]
                c = prev_row[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                if pa <= pb and pa <= pc:
                    pr = a
                elif pb <= pc:
                    pr = b
                else:
                    pr = c
                raw_row[x] = (raw_row[x] + pr) & 0xFF

        pixels[y*stride:(y+1)*stride] = raw_row
        prev_row = raw_row

    # تحويل إلى RGB (مع alpha compositing على خلفية بيضاء)
    rgb_bytes = bytearray()
    for y in range(height):
        for x in range(width):
            idx = (y * width + x) * bpp
            r = pixels[idx]
            g = pixels[idx + 1]
            b = pixels[idx + 2]
            if bpp == 4:
                a = pixels[idx + 3]
                af = a / 255.0
                r = int(r * af + 255 * (1 - af))
                g = int(g * af + 255 * (1 - af))
                b = int(b * af + 255 * (1 - af))
            rgb_bytes.append(r)
            rgb_bytes.append(g)
            rgb_bytes.append(b)

    return (width, height, bytes(rgb_bytes))


def _get_logo_for_pdf():
    """
    يُعيد الشعار كـ tuple (width, height, rgb_bytes) أو None.
    يحاول عدة طرق بالترتيب — أهمها فك PNG يدوي بدون أي مكتبة خارجية.
    """
    # ── الطريقة 1: من logo_utils (بدون Pillow) ──
    try:
        import logo_utils
        png_data = logo_utils.get_logo_pdf_bytes()
        result = _decode_png_raw(png_data)
        if result:
            return result
    except Exception:
        pass

    # ── الطريقة 2: من _PDF_B64 المضمّن في logo_utils ──
    try:
        import logo_utils
        raw = base64.b64decode(logo_utils._PDF_B64)
        result = _decode_png_raw(raw)
        if result:
            return result
    except Exception:
        pass

    # ── الطريقة 3: من _SLIP_B64 المضمّن في logo_utils ──
    try:
        import logo_utils
        raw = base64.b64decode(logo_utils._SLIP_B64)
        result = _decode_png_raw(raw)
        if result:
            return result
    except Exception:
        pass

    # ── الطريقة 4: ملف PNG محلي ──
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        for name in ("logo.png", "شعار_جامعة_سطام.webp", "logo.webp"):
            path = os.path.join(here, name)
            if os.path.exists(path):
                with open(path, "rb") as fp:
                    png_data = fp.read()
                result = _decode_png_raw(png_data)
                if result:
                    return result
    except Exception:
        pass

    # ── الطريقة 5: Pillow كـ fallback أخير ──
    try:
        from PIL import Image
        import logo_utils
        data = logo_utils.get_logo_pdf_bytes()
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        w, h = img.size
        pixels = list(img.getdata())
        rgb_bytes = bytearray()
        for px in pixels:
            r, g, b, a = px
            af = a / 255.0
            rgb_bytes.append(int(r * af + 255 * (1 - af)))
            rgb_bytes.append(int(g * af + 255 * (1 - af)))
            rgb_bytes.append(int(b * af + 255 * (1 - af)))
        return (w, h, bytes(rgb_bytes))
    except Exception:
        pass

    # ── الطريقة 6: Pillow من ملف محلي ──
    try:
        from PIL import Image
        here = os.path.dirname(os.path.abspath(__file__))
        for name in ("logo.png", "شعار_جامعة_سطام.webp", "logo.webp"):
            path = os.path.join(here, name)
            if os.path.exists(path):
                img = Image.open(path).convert("RGBA")
                img.thumbnail((120, 120), Image.LANCZOS)
                w, h = img.size
                pixels = list(img.getdata())
                rgb_bytes = bytearray()
                for px in pixels:
                    r, g, b, a = px
                    af = a / 255.0
                    rgb_bytes.append(int(r * af + 255 * (1 - af)))
                    rgb_bytes.append(int(g * af + 255 * (1 - af)))
                    rgb_bytes.append(int(b * af + 255 * (1 - af)))
                return (w, h, bytes(rgb_bytes))
    except Exception:
        pass

    print("[تحذير] لم يتم العثور على شعار الجامعة!")
    return None


ARABIC_DAYS = {
    "Monday":"الاثنين","Tuesday":"الثلاثاء",
    "Wednesday":"الأربعاء","Thursday":"الخميس",
    "Friday":"الجمعة","Saturday":"السبت","Sunday":"الأحد",
}
STATUS_MAP = {"scheduled":"مجدول","completed":"منتهي","cancelled":"ملغي"}


def _get_day(date_str):
    try:
        return ARABIC_DAYS.get(datetime.strptime(date_str,"%Y-%m-%d").strftime("%A"),"")
    except Exception:
        return ""


def _get_doctor(exam: dict) -> str:
    """استخرج اسم الدكتور — يدعم الحقل الجديد (doctor_name) والقديم (notes)."""
    # أولاً: الحقل المستقل الجديد
    d = exam.get("doctor_name", "")
    if d:
        return d
    # احتياطي: الطريقة القديمة من notes
    n = exam.get("notes", "") or ""
    if n.startswith("د. "):
        return n.split(" | ")[0]
    return ""


def _is_rtl_char(ch):
    cp = ord(ch)
    return (0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or
            0xFB50 <= cp <= 0xFDFF or 0xFE70 <= cp <= 0xFEFF or
            0x0590 <= cp <= 0x05FF)


# ============================================================
#  Arabic Shaping
# ============================================================
_SHAPES = {
    0x0621:(0xFE80,None,None,None),0x0622:(0xFE81,0xFE82,None,None),
    0x0623:(0xFE83,0xFE84,None,None),0x0624:(0xFE85,0xFE86,None,None),
    0x0625:(0xFE87,0xFE88,None,None),0x0626:(0xFE89,0xFE8A,0xFE8B,0xFE8C),
    0x0627:(0xFE8D,0xFE8E,None,None),0x0628:(0xFE8F,0xFE90,0xFE91,0xFE92),
    0x0629:(0xFE93,0xFE94,None,None),0x062A:(0xFE95,0xFE96,0xFE97,0xFE98),
    0x062B:(0xFE99,0xFE9A,0xFE9B,0xFE9C),0x062C:(0xFE9D,0xFE9E,0xFE9F,0xFEA0),
    0x062D:(0xFEA1,0xFEA2,0xFEA3,0xFEA4),0x062E:(0xFEA5,0xFEA6,0xFEA7,0xFEA8),
    0x062F:(0xFEA9,0xFEAA,None,None),0x0630:(0xFEAB,0xFEAC,None,None),
    0x0631:(0xFEAD,0xFEAE,None,None),0x0632:(0xFEAF,0xFEB0,None,None),
    0x0633:(0xFEB1,0xFEB2,0xFEB3,0xFEB4),0x0634:(0xFEB5,0xFEB6,0xFEB7,0xFEB8),
    0x0635:(0xFEB9,0xFEBA,0xFEBB,0xFEBC),0x0636:(0xFEBD,0xFEBE,0xFEBF,0xFEC0),
    0x0637:(0xFEC1,0xFEC2,0xFEC3,0xFEC4),0x0638:(0xFEC5,0xFEC6,0xFEC7,0xFEC8),
    0x0639:(0xFEC9,0xFECA,0xFECB,0xFECC),0x063A:(0xFECD,0xFECE,0xFECF,0xFED0),
    0x0640:(0x0640,0x0640,0x0640,0x0640),
    0x0641:(0xFED1,0xFED2,0xFED3,0xFED4),0x0642:(0xFED5,0xFED6,0xFED7,0xFED8),
    0x0643:(0xFED9,0xFEDA,0xFEDB,0xFEDC),0x0644:(0xFEDD,0xFEDE,0xFEDF,0xFEE0),
    0x0645:(0xFEE1,0xFEE2,0xFEE3,0xFEE4),0x0646:(0xFEE5,0xFEE6,0xFEE7,0xFEE8),
    0x0647:(0xFEE9,0xFEEA,0xFEEB,0xFEEC),0x0648:(0xFEED,0xFEEE,None,None),
    0x0649:(0xFEEF,0xFEF0,None,None),0x064A:(0xFEF1,0xFEF2,0xFEF3,0xFEF4),
}
_LAM_ALEF = {
    0x0622:(0xFEF5,0xFEF6),0x0623:(0xFEF7,0xFEF8),
    0x0625:(0xFEF9,0xFEFA),0x0627:(0xFEFB,0xFEFC),
}


def _can_join_next(cp):
    return cp in _SHAPES and _SHAPES[cp][2] is not None


def _shape_arabic(text):
    chars  = [(ch, ord(ch)) for ch in text]
    result = []
    i = 0
    while i < len(chars):
        ch, cp = chars[i]
        if cp not in _SHAPES:
            result.append(ch); i += 1; continue
        if cp == 0x0644 and i+1 < len(chars) and chars[i+1][1] in _LAM_ALEF:
            lig      = _LAM_ALEF[chars[i+1][1]]
            prev_con = _check_prev_joins(result, chars, i)
            result.append(chr(lig[1] if prev_con else lig[0]))
            i += 2; continue
        forms    = _SHAPES[cp]
        prev_con = _check_prev_joins(result, chars, i)
        next_con = _check_next_arabic(chars, i)
        if prev_con and next_con and forms[3]: result.append(chr(forms[3]))
        elif prev_con and forms[1]:            result.append(chr(forms[1]))
        elif next_con and forms[2]:            result.append(chr(forms[2]))
        else:                                  result.append(chr(forms[0]))
        i += 1
    return ''.join(result)


def _check_prev_joins(result, chars, idx):
    j = idx - 1
    while j >= 0:
        cp = chars[j][1]
        if cp in _SHAPES: return _can_join_next(cp)
        if 0x064B <= cp <= 0x065F or cp == 0x0670: j -= 1; continue
        return False
    return False


def _check_next_arabic(chars, idx):
    j = idx + 1
    while j < len(chars):
        cp = chars[j][1]
        if cp in _SHAPES: return True
        if 0x064B <= cp <= 0x065F or cp == 0x0670: j += 1; continue
        return False
    return False


def _bidi(text):
    text = str(text)
    if not any(_is_rtl_char(c) for c in text):
        return text
    text   = _shape_arabic(text)
    rev    = text[::-1]
    result = []
    i = 0
    while i < len(rev):
        ch = rev[i]
        if ch.isdigit() or ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'):
            ltr = []
            j   = i
            while j < len(rev):
                c = rev[j]
                if c.isdigit() or c.isalpha() or c in '.:/-': ltr.append(c); j += 1
                else: break
            while ltr and ltr[-1] in '.:/-': j -= 1; ltr.pop()
            result.append(''.join(reversed(ltr)))
            i = j
        elif ch == '(': result.append(')'); i += 1
        elif ch == ')': result.append('('); i += 1
        else:           result.append(ch);  i += 1
    return ''.join(result)


# ============================================================
#  تصدير Excel
# ============================================================

def export_to_excel(exams: list, filepath: str) -> bool:
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "جدول الاختبارات"
        ws.sheet_view.rightToLeft = True

        thin   = Side(style="thin", color="CBD5E0")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        # عنوان
        ws.merge_cells("A1:J1")
        c = ws["A1"]
        c.value     = "جدول اختبارات القاعات"
        c.font      = Font(name="Arial", size=16, bold=True, color="FFFFFF")
        c.fill      = PatternFill("solid", fgColor="1A50B8")
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 38

        ws.merge_cells("A2:J2")
        c = ws["A2"]
        c.value     = f"تاريخ التصدير: {datetime.now().strftime('%Y-%m-%d  %H:%M')}    |    إجمالي: {len(exams)}"
        c.font      = Font(name="Arial", size=10, color="4A5568")
        c.fill      = PatternFill("solid", fgColor="EBF4FF")
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[2].height = 20
        ws.row_dimensions[3].height = 6

        headers = ["#","القسم","المادة","الدكتور","القاعة","التاريخ","اليوم","من","إلى","الحالة","ملاحظات"]
        for col, h in enumerate(headers, 1):
            c = ws.cell(row=4, column=col, value=h)
            c.font      = Font(name="Arial", size=11, bold=True, color="FFFFFF")
            c.fill      = PatternFill("solid", fgColor="1A50B8")
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border    = border
        ws.row_dimensions[4].height = 28

        today = datetime.now().date()
        for i, exam in enumerate(exams):
            row    = i + 5
            status = exam.get("status", "")
            try:
                is_past = datetime.strptime(exam["exam_date"], "%Y-%m-%d").date() < today
            except Exception:
                is_past = False

            bg = ("FFF5F5" if status == "cancelled"
                  else ("F0F0F0" if status == "completed" or is_past
                        else ("FFFFFF" if i % 2 == 0 else "F7FAFC")))

            row_data = [
                i+1,
                exam.get("department", ""),
                exam.get("course_name", ""),
                _get_doctor(exam),
                exam.get("hall_name", ""),
                exam.get("exam_date", ""),
                _get_day(exam.get("exam_date", "")),
                exam.get("start_time", ""),
                exam.get("end_time", ""),
                STATUS_MAP.get(status, status),
                str(exam.get("notes", "") or ""),
            ]
            for col, val in enumerate(row_data, 1):
                c = ws.cell(row=row, column=col, value=val)
                c.fill      = PatternFill("solid", fgColor=bg)
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border    = border
                c.font      = Font(name="Arial", size=10)
            ws.row_dimensions[row].height = 24

        for letter, width in zip(
            ["A","B","C","D","E","F","G","H","I","J"],
            [5, 18, 24, 18, 10, 13, 11, 9, 9, 10]):
            ws.column_dimensions[letter].width = width

        tr = len(exams) + 5
        ws.merge_cells(f"A{tr}:J{tr}")
        c = ws[f"A{tr}"]
        c.value     = f"إجمالي الحجوزات: {len(exams)}"
        c.font      = Font(name="Arial", size=11, bold=True, color="1A50B8")
        c.fill      = PatternFill("solid", fgColor="EBF4FF")
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[tr].height = 26

        wb.save(filepath)
        return True
    except Exception as e:
        print(f"خطأ Excel: {e}")
        return False


# ============================================================
#  تصدير PDF — Pure Python
# ============================================================

def _read_ttf(font_path):
    with open(font_path, "rb") as f:
        data = f.read()

    num_tables = struct.unpack_from(">H", data, 4)[0]
    tables = {}
    for i in range(num_tables):
        off = 12 + i * 16
        tag = data[off:off+4].decode("ascii")
        tables[tag] = (
            struct.unpack_from(">I", data, off+8)[0],
            struct.unpack_from(">I", data, off+12)[0],
        )

    units_per_em = struct.unpack_from(">H", data, tables["head"][0]+18)[0]
    num_h        = struct.unpack_from(">H", data, tables["hhea"][0]+34)[0]
    hmtx_off     = tables["hmtx"][0]
    glyph_widths = {i: struct.unpack_from(">H", data, hmtx_off+i*4)[0] for i in range(num_h)}

    cmap_off = tables["cmap"][0]
    num_sub  = struct.unpack_from(">H", data, cmap_off+2)[0]
    unicode_map = {}

    for i in range(num_sub):
        st_off = cmap_off + 4 + i * 8
        pid    = struct.unpack_from(">H", data, st_off)[0]
        eid    = struct.unpack_from(">H", data, st_off+2)[0]
        sub_off= struct.unpack_from(">I", data, st_off+4)[0]
        abs_off= cmap_off + sub_off
        fmt    = struct.unpack_from(">H", data, abs_off)[0]

        if fmt == 4 and pid == 3 and eid == 1:
            seg_count   = struct.unpack_from(">H", data, abs_off+6)[0] // 2
            off         = abs_off + 14
            end_codes   = [struct.unpack_from(">H", data, off+j*2)[0] for j in range(seg_count)]
            off        += seg_count * 2 + 2
            start_codes = [struct.unpack_from(">H", data, off+j*2)[0] for j in range(seg_count)]
            off        += seg_count * 2
            id_deltas   = [struct.unpack_from(">h", data, off+j*2)[0] for j in range(seg_count)]
            off        += seg_count * 2
            iro_pos     = off
            id_range_offsets = [struct.unpack_from(">H", data, off+j*2)[0] for j in range(seg_count)]

            for seg in range(seg_count):
                if end_codes[seg] == 0xFFFF: continue
                for code in range(start_codes[seg], end_codes[seg]+1):
                    if id_range_offsets[seg] == 0:
                        gid = (code + id_deltas[seg]) & 0xFFFF
                    else:
                        idx = iro_pos + seg*2 + id_range_offsets[seg] + (code - start_codes[seg])*2
                        gid = struct.unpack_from(">H", data, idx)[0]
                        if gid: gid = (gid + id_deltas[seg]) & 0xFFFF
                    if gid: unicode_map[code] = gid
            break

    return data, unicode_map, glyph_widths, units_per_em


def export_to_pdf(exams: list, filepath: str) -> bool:
    try:
        today = datetime.now().date()

        # البحث عن خط TTF
        font_path = None
        user_home = os.path.expanduser("~")
        for fp in [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/ARIAL.TTF",
            "C:/Windows/Fonts/Tahoma.ttf",
            f"{user_home}/AppData/Local/Microsoft/Windows/Fonts/arial.ttf",
            f"{user_home}/AppData/Local/Microsoft/Windows/Fonts/tahoma.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]:
            if os.path.exists(fp):
                font_path = fp
                break

        if font_path is None:
            print("خطأ PDF: لم يتم العثور على خط TTF")
            return False

        font_data, unicode_map, glyph_widths, units_per_em = _read_ttf(font_path)
        scale = 1000.0 / units_per_em

        def _encode(text):
            return "".join(f"{unicode_map.get(ord(c),0):04X}" for c in str(text))

        def _tw(text, size):
            return sum(
                int(glyph_widths.get(unicode_map.get(ord(c),0),600)*scale)
                for c in str(text)
            ) * size / 1000.0

        objs = []
        def add(c):
            objs.append(c)
            return len(objs)

        comp_font = zlib.compress(font_data)
        fs_id     = add(b"__FONT_STREAM__")

        max_gid = min(max(glyph_widths.keys())+1, 2000)
        warr    = " ".join(str(int(glyph_widths.get(i,0)*scale)) for i in range(max_gid))

        fd_id = add(
            f"<< /Type /FontDescriptor /FontName /EmbeddedFont /Flags 32 "
            f"/FontBBox [-1021 -463 1794 1233] /ItalicAngle 0 "
            f"/Ascent 928 /Descent -236 /CapHeight 729 /StemV 87 "
            f"/FontFile2 {fs_id} 0 R >>"
        )
        cid_id = add(
            f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /EmbeddedFont "
            f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
            f"/FontDescriptor {fd_id} 0 R /W [0 [{warr}]] /CIDToGIDMap /Identity >>"
        )

        entries = [f"<{gid:04X}> <{uc:04X}>" for uc, gid in sorted(unicode_map.items(), key=lambda x: x[1])[:800]]
        tu  = ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
               "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> def\n"
               "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
               "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n")
        for cs in range(0, len(entries), 100):
            chunk = entries[cs:cs+100]
            tu   += f"{len(chunk)} beginbfchar\n" + "\n".join(chunk) + "\nendbfchar\n"
        tu += "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend"
        tu_id = add(f"<< /Length {len(tu)} >>\nstream\n{tu}\nendstream")

        t0_id = add(
            f"<< /Type /Font /Subtype /Type0 /BaseFont /EmbeddedFont "
            f"/Encoding /Identity-H /DescendantFonts [{cid_id} 0 R] "
            f"/ToUnicode {tu_id} 0 R >>"
        )

        # ── إعدادات الصفحة ──────────────────────────
        pw, ph  = 841.89, 595.28   # A4 أفقي
        headers = ["#","القسم","المادة","الدكتور","القاعة","التاريخ","اليوم","من","إلى","الحالة","ملاحظات"]
        col_w  = [28, 72, 120, 82, 60, 75, 56, 42, 42, 58, 90]
        table_w = sum(col_w)
        mx      = (pw - table_w) / 2
        row_h   = 20

        def _centered(lines, text, x, w, y, size, color="0.1 0.13 0.17 rg"):
            bt   = _bidi(text)
            tw   = _tw(bt, size)
            tx   = x + (w - tw) / 2
            lines.append(f"BT /F1 {size} Tf {color} {tx:.2f} {y:.2f} Td <{_encode(bt)}> Tj ET")

        def _build_page(page_exams, start_idx):
            L = []
            # ترويسة زرقاء
            L.append(f"q 0.102 0.314 0.894 rg 0 {ph-68:.2f} {pw:.2f} 68 re f Q")
            _centered(L, "جدول اختبارات القاعات", 0, pw, ph-38, 16, "1 1 1 rg")
            sub = f"تاريخ التصدير: {datetime.now().strftime('%Y-%m-%d')}   |   إجمالي: {len(exams)} اختبار"
            _centered(L, sub, 0, pw, ph-57, 9, "1 1 1 rg")

            # خط فاصل ذهبي
            L.append(f"q 0.839 0.624 0.169 rg 0 {ph-70:.2f} {pw:.2f} 2 re f Q")

            # رؤوس الأعمدة
            hy = ph - 96
            L.append(f"q 0.102 0.314 0.894 rg {mx:.2f} {hy:.2f} {table_w:.2f} 22 re f Q")
            x = mx
            for i, h in enumerate(headers):
                _centered(L, h, x, col_w[i], hy+7, 9, "1 1 1 rg")
                x += col_w[i]

            # صفوف
            cy = hy - row_h
            for li, exam in enumerate(page_exams):
                status = exam.get("status","")
                try:
                    ip = datetime.strptime(exam["exam_date"],"%Y-%m-%d").date() < today
                except Exception:
                    ip = False

                if status == "cancelled":
                    bg, tc = "1.0 0.96 0.96 rg", "0.77 0.19 0.19 rg"
                elif status == "completed" or ip:
                    bg, tc = "0.94 0.94 0.94 rg", "0.44 0.44 0.44 rg"
                else:
                    bg = "1 1 1 rg" if li % 2 == 0 else "0.969 0.98 0.988 rg"
                    tc = "0.1 0.13 0.17 rg"

                L.append(f"q {bg} {mx:.2f} {cy:.2f} {table_w:.2f} {row_h} re f Q")
                L.append(f"q 0.85 0.85 0.85 RG 0.3 w {mx:.2f} {cy:.2f} m {mx+table_w:.2f} {cy:.2f} l S Q")

                vals = [
                    str(start_idx + li + 1),
                    str(exam.get("department","") or "")[:12],
                    str(exam.get("course_name","") or "")[:18],
                    str(_get_doctor(exam) or "")[:12],
                    str(exam.get("hall_name","") or ""),
                    str(exam.get("exam_date","") or ""),
                    _get_day(exam.get("exam_date","")),
                    str(exam.get("start_time","") or ""),
                    str(exam.get("end_time","")   or ""),
                    STATUS_MAP.get(status, status),
                    str(exam.get("notes","") or "")[:16],
                ]
                x = mx
                for i, v in enumerate(vals):
                    _centered(L, v, x, col_w[i], cy+6, 8, tc)
                    x += col_w[i]
                cy -= row_h

            # فوتر
            L.append(f"q 0.839 0.624 0.169 rg 0 28 {pw:.2f} 1.5 re f Q")
            _centered(L, f"إجمالي الحجوزات: {len(exams)}  —  نظام جدولة اختبارات القاعات",
                      0, pw, 14, 8, "0.44 0.44 0.44 rg")
            return "\n".join(L)

        # تقسيم الصفحات
        rpp   = int((ph - 140) / row_h)
        pages = []
        for i in range(0, max(len(exams), 1), rpp):
            pages.append(_build_page(exams[i:i+rpp], i))
        if not pages:
            pages.append(_build_page([], 0))

        # كائنات الصفحات
        page_ids, cont_ids = [], []
        for content in pages:
            comp = zlib.compress(content.encode("latin-1", errors="replace"))
            cid  = add(b"__CONTENT__" + comp)
            cont_ids.append(cid)
            pid = add("__PAGE__")
            page_ids.append(pid)

        kids     = " ".join(f"{p} 0 R" for p in page_ids)
        pages_id = add(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>")

        for i, pid in enumerate(page_ids):
            objs[pid-1] = (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {pw:.2f} {ph:.2f}] "
                f"/Contents {cont_ids[i]} 0 R "
                f"/Resources << /Font << /F1 {t0_id} 0 R >> >> >>"
            )

        cat_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>")

        # كتابة الملف
        with open(filepath, "wb") as f:
            f.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
            offsets = []
            for i, obj in enumerate(objs):
                offsets.append(f.tell())
                f.write(f"{i+1} 0 obj\n".encode())
                if i == fs_id - 1:
                    f.write(f"<< /Length {len(comp_font)} /Length1 {len(font_data)} /Filter /FlateDecode >>\nstream\n".encode())
                    f.write(comp_font)
                    f.write(b"\nendstream")
                elif isinstance(obj, bytes) and obj.startswith(b"__CONTENT__"):
                    comp_data = obj[11:]
                    f.write(f"<< /Length {len(comp_data)} /Filter /FlateDecode >>\nstream\n".encode())
                    f.write(comp_data)
                    f.write(b"\nendstream")
                elif isinstance(obj, bytes):
                    f.write(obj)
                else:
                    f.write(obj.encode("latin-1", errors="replace"))
                f.write(b"\nendobj\n")

            xref = f.tell()
            f.write(b"xref\n")
            f.write(f"0 {len(objs)+1}\n".encode())
            f.write(b"0000000000 65535 f \n")
            for o in offsets:
                f.write(f"{o:010d} 00000 n \n".encode())
            f.write(b"trailer\n")
            f.write(f"<< /Size {len(objs)+1} /Root {cat_id} 0 R >>\n".encode())
            f.write(b"startxref\n")
            f.write(f"{xref}\n".encode())
            f.write(b"%%EOF\n")

        return True

    except Exception as e:
        import traceback
        print(f"خطأ PDF: {e}")
        traceback.print_exc()
        return False

# ============================================================
#  إشعار الحجز الفردي — Booking Slip
#  ورقة A5 أفقية مخصصة لإشعار الطالب بموعد الاختبار
# ============================================================

def generate_booking_slip(exam: dict, filepath: str,
                           university_name: str = "جامعة الأمير سطام بن عبدالعزيز") -> bool:
    """
    ينشئ إشعار PDF أنيق لحجز واحد فقط.
    مناسب للمشاركة مع الطلاب عبر واتساب أو إيميل.

    exam: قاموس يحتوي على بيانات الاختبار (نفس شكل get_exams_full)
    filepath: مسار حفظ ملف PDF
    university_name: اسم الجامعة/الكلية يظهر في الترويسة
    """
    try:
        # ── البحث عن خط TTF ───────────────────────────
        font_path = None
        user_home = os.path.expanduser("~")
        for fp in [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/ARIAL.TTF",
            "C:/Windows/Fonts/Tahoma.ttf",
            f"{user_home}/AppData/Local/Microsoft/Windows/Fonts/arial.ttf",
            f"{user_home}/AppData/Local/Microsoft/Windows/Fonts/tahoma.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]:
            if os.path.exists(fp):
                font_path = fp
                break
        if not font_path:
            print("[خطأ] لم يتم العثور على أي خط TTF!")
            print("[معلومة] المسارات المفحوصة:")
            for fp in ["C:/Windows/Fonts/arial.ttf","C:/Windows/Fonts/tahoma.ttf"]:
                print(f"  {fp} -> {'موجود' if os.path.exists(fp) else 'غير موجود'}")
            return False

        font_data, unicode_map, glyph_widths, units_per_em = _read_ttf(font_path)
        scale = 1000.0 / units_per_em

        def _enc(text):
            return "".join(f"{unicode_map.get(ord(c), 0):04X}" for c in str(text))

        def _tw(text, size):
            return sum(
                int(glyph_widths.get(unicode_map.get(ord(c), 0), 600) * scale)
                for c in str(text)
            ) * size / 1000.0

        # ── بيانات الاختبار ────────────────────────────
        course_name = str(exam.get("course_name", "") or "")
        department  = str(exam.get("department",  "") or "")
        doctor      = str(_get_doctor(exam) or "")
        hall        = str(exam.get("hall_name",   "") or "")
        exam_date   = str(exam.get("exam_date",   "") or "")
        start_time  = str(exam.get("start_time",  "") or "")
        end_time    = str(exam.get("end_time",    "") or "")
        exam_id     = str(exam.get("id",          "") or "")
        notes_raw   = str(exam.get("notes",       "") or "").strip()
        day_ar      = _get_day(exam_date)
        issued_date = datetime.now().strftime("%d-%m-%Y")
        ref_num     = f"EX-{exam_id.zfill(4)}"

        # ── حجم الصفحة: A5 أفقي ────────────────────────
        pw, ph = 595.28, 419.53   # A5 landscape بالـ points

        # ── كائنات PDF ─────────────────────────────────
        objs = []
        def add(c):
            objs.append(c)
            return len(objs)

        comp_font = zlib.compress(font_data)
        fs_id = add(b"__FONT_STREAM__")

        max_gid = min(max(glyph_widths.keys()) + 1, 2000)
        warr = " ".join(str(int(glyph_widths.get(i, 0) * scale)) for i in range(max_gid))

        fd_id = add(
            f"<< /Type /FontDescriptor /FontName /EmbeddedFont /Flags 32 "
            f"/FontBBox [-1021 -463 1794 1233] /ItalicAngle 0 "
            f"/Ascent 928 /Descent -236 /CapHeight 729 /StemV 87 "
            f"/FontFile2 {fs_id} 0 R >>"
        )
        cid_id = add(
            f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /EmbeddedFont "
            f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
            f"/FontDescriptor {fd_id} 0 R /W [0 [{warr}]] /CIDToGIDMap /Identity >>"
        )
        entries = [
            f"<{gid:04X}> <{uc:04X}>"
            for uc, gid in sorted(unicode_map.items(), key=lambda x: x[1])[:800]
        ]
        tu = (
            "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        )
        for cs in range(0, len(entries), 100):
            chunk = entries[cs:cs + 100]
            tu += f"{len(chunk)} beginbfchar\n" + "\n".join(chunk) + "\nendbfchar\n"
        tu += "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend"
        tu_id = add(f"<< /Length {len(tu)} >>\nstream\n{tu}\nendstream")
        t0_id = add(
            f"<< /Type /Font /Subtype /Type0 /BaseFont /EmbeddedFont "
            f"/Encoding /Identity-H /DescendantFonts [{cid_id} 0 R] "
            f"/ToUnicode {tu_id} 0 R >>"
        )

        # ── بناء محتوى الصفحة ─────────────────────────
        L = []

        def rect(x, y, w, h, r, g, b):
            L.append(f"q {r:.3f} {g:.3f} {b:.3f} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f Q")

        def hline(x, y, w, thick, r, g, b):
            L.append(f"q {r:.3f} {g:.3f} {b:.3f} RG {thick} w {x:.2f} {y:.2f} m {x+w:.2f} {y:.2f} l S Q")

        def text_at(shaped, x, y, size, r=0.1, g=0.13, b=0.17):
            """يستقبل نصاً مشكّلاً بالفعل (بعد _bidi) ويكتبه في PDF."""
            L.append(f"BT /F1 {size} Tf {r:.3f} {g:.3f} {b:.3f} rg {x:.2f} {y:.2f} Td <{_enc(shaped)}> Tj ET")

        def text_centered(txt, cx, y, size, r=0.1, g=0.13, b=0.17):
            """يشكّل النص مرة واحدة ثم يتوسطه حول cx."""
            shaped = _bidi(str(txt))
            tw     = _tw(shaped, size)
            text_at(shaped, cx - tw / 2, y, size, r, g, b)

        def text_right(txt, rx, y, size, r=0.1, g=0.13, b=0.17):
            """يشكّل النص مرة واحدة ثم يحاذيه يميناً عند rx."""
            shaped = _bidi(str(txt))
            tw     = _tw(shaped, size)
            text_at(shaped, rx - tw, y, size, r, g, b)

        # ── رسم الشعار — نجمع البيانات فقط الآن ────────
        logo_data    = None
        logo_xobj_id = None
        logo_w, logo_h = 0, 0

        try:
            logo_data = _get_logo_for_pdf()
            if logo_data:
                lw, lh, rgb_bytes = logo_data
                logo_w, logo_h = lw, lh
                comp_img     = zlib.compress(rgb_bytes)
                logo_xobj_id = add(b"__LOGO_IMG__" + comp_img + f"||{lw}||{lh}".encode())
        except Exception as e:
            print(f"[تحذير] فشل تجهيز شعار PDF: {e}")
            logo_data = None
            logo_xobj_id = None

        # ════════════════════════════════════════════
        #  التصميم الجديد — بطاقة تذكرة احترافية
        # ════════════════════════════════════════════

        col_mid = pw / 2

        # ── ① هيدر أخضر غامق (الجامعة) ──────────────
        hdr_h = 65
        rect(0, ph - hdr_h, pw, hdr_h, 0.024, 0.306, 0.231)       # #064E3B
        hline(0, ph - hdr_h - 3, pw, 3, 0.839, 0.624, 0.180)       # ذهبي

        # اسم الجامعة + الكلية — في وسط الصفحة
        text_centered(university_name, col_mid, ph - 24, 12, 1, 1, 1)
        text_centered("كلية إدارة الأعمال", col_mid, ph - 43, 9,
                      0.655, 0.953, 0.816)

        # الرقم المرجعي + التاريخ — يسار
        text_at(ref_num, 16, ph - 24, 9, 0.655, 0.953, 0.816)
        text_at(issued_date, 16, ph - 42, 8, 0.655, 0.953, 0.816)

        # ── ② شريط موعد حجز الاختبار (أخضر فاتح) ───
        suc_top = ph - hdr_h - 3
        suc_h   = 52
        suc_bot = suc_top - suc_h
        rect(0, suc_bot, pw, suc_h, 0.024, 0.588, 0.412)            # #059669
        text_centered("موعد حجز الاختبار", col_mid,
                      suc_bot + 19, 15, 1, 1, 1)

        # ── ③ اسم المادة + القسم (بين الشريط والبطاقات) ──
        course_y = suc_bot - 22
        text_centered(course_name or "—", col_mid, course_y, 13,
                      0.024, 0.306, 0.231)
        if department:
            text_centered(department, col_mid, course_y - 14, 9,
                          0.420, 0.447, 0.502)
            cards_offset = 14
        else:
            cards_offset = 0

        # ── ④ بطاقة القاعة (يمين) + بطاقة الدكتور (يسار) ──
        cards_top = suc_bot - 38 - cards_offset
        cards_h   = 78
        cards_bot = cards_top - cards_h
        card_pad  = 18                              # هامش داخلي
        half_w    = col_mid - 25                   # عرض كل بطاقة

        # خلفية القاعة — أخضر فاتح #F0FDF4
        rect(20, cards_bot, half_w, cards_h, 0.941, 0.992, 0.957)
        hline(20, cards_bot + cards_h, half_w, 0.5, 0.729, 0.860, 0.780)
        hline(20, cards_bot,           half_w, 0.5, 0.729, 0.860, 0.780)

        hall_cx = 20 + half_w / 2
        text_centered("القاعة", hall_cx, cards_bot + 14, 8, 0.420, 0.447, 0.502)
        text_centered(hall or "—", hall_cx, cards_bot + 36, 18,
                      0.024, 0.306, 0.231)

        # خلفية الدكتور — أزرق فاتح #EFF6FF
        doc_x = col_mid + 5
        rect(doc_x, cards_bot, half_w, cards_h, 0.937, 0.965, 1.0)
        hline(doc_x, cards_bot + cards_h, half_w, 0.5, 0.729, 0.792, 0.965)
        hline(doc_x, cards_bot,           half_w, 0.5, 0.729, 0.792, 0.965)

        doc_cx = doc_x + half_w / 2
        text_centered("الدكتور", doc_cx, cards_bot + 14, 8, 0.420, 0.447, 0.502)
        doc_display = (doctor or "—")[:22]
        text_centered(doc_display, doc_cx, cards_bot + 36, 12,
                      0.118, 0.227, 0.373)

        # ── ④ شريط التاريخ والوقت ────────────────────
        dt_top = cards_bot - 6
        dt_h   = 58
        dt_bot = dt_top - dt_h
        rect(20, dt_bot, pw - 40, dt_h, 0.973, 0.980, 0.988)       # #F8FAFC
        hline(20, dt_bot + dt_h, pw - 40, 0.5, 0.894, 0.906, 0.925)
        hline(20, dt_bot,        pw - 40, 0.5, 0.894, 0.906, 0.925)
        # فاصل عمودي
        hline(col_mid, dt_bot + 8, 1, dt_h - 16, 0.894, 0.906, 0.925)

        # التاريخ — يمين
        try:
            dt_obj    = datetime.strptime(exam_date, "%Y-%m-%d")
            ar_months = {1:"يناير",2:"فبراير",3:"مارس",4:"أبريل",5:"مايو",
                         6:"يونيو",7:"يوليو",8:"أغسطس",9:"سبتمبر",
                         10:"أكتوبر",11:"نوفمبر",12:"ديسمبر"}
            date_disp = f"{day_ar} {dt_obj.day} {ar_months.get(dt_obj.month,'')} {dt_obj.year}"
        except Exception:
            date_disp = exam_date

        date_cx = 20 + (col_mid - 20) / 2 + 10
        text_centered("التاريخ", date_cx, dt_bot + 10, 8, 0.612, 0.639, 0.686)
        text_centered(date_disp, date_cx, dt_bot + 28, 11, 0.122, 0.161, 0.216)

        # الوقت — يسار
        time_cx   = col_mid + (pw - 40 - col_mid) / 2 + 10
        time_disp = f"{start_time}  —  {end_time}"
        text_centered("الوقت", time_cx, dt_bot + 10, 8, 0.612, 0.639, 0.686)
        text_centered(time_disp, time_cx, dt_bot + 28, 12, 0.024, 0.588, 0.412)

        # ── ⑤ ملاحظات (لو وُجدت) ────────────────────
        note_top = dt_bot - 6
        if notes_raw:
            notes_disp = notes_raw[:60] + ("..." if len(notes_raw) > 60 else "")
            notes_h    = 28
            rect(20, note_top - notes_h, pw - 40, notes_h, 0.937, 0.953, 0.996)
            hline(20, note_top,              pw - 40, 0.5, 0.729, 0.792, 0.965)
            hline(20, note_top - notes_h,    pw - 40, 0.5, 0.729, 0.792, 0.965)
            shaped_lbl  = _bidi("ملاحظات:")
            tl_lbl      = _tw(shaped_lbl, 8)
            lbl_x       = pw - 34 - tl_lbl
            L.append(f"BT /F1 8 Tf 0.44 0.44 0.44 rg "
                     f"{lbl_x:.2f} {note_top - notes_h + 10:.2f} Td "
                     f"<{_enc(shaped_lbl)}> Tj ET")
            shaped_note = _bidi(notes_disp)
            tw_note     = _tw(shaped_note, 8)
            note_x      = max(lbl_x - tw_note - 8, 26)
            L.append(f"BT /F1 8 Tf 0.08 0.20 0.45 rg "
                     f"{note_x:.2f} {note_top - notes_h + 10:.2f} Td "
                     f"<{_enc(shaped_note)}> Tj ET")
            notice_bot = note_top - notes_h - 8
        else:
            notice_bot = note_top

        # ── ⑥ شريط التنبيه الأصفر ────────────────────
        notice_h = 32
        notice_y = notice_bot - notice_h
        rect(20, notice_y, pw - 40, notice_h, 1.0, 0.969, 0.929)   # #FFF7ED
        hline(20, notice_y + notice_h, pw - 40, 1.0, 0.992, 0.906, 0.541)
        hline(20, notice_y,            pw - 40, 1.0, 0.992, 0.906, 0.541)
        text_centered("يرجى الحضور قبل موعد الاختبار بـ 15 دقيقة على الأقل",
                      col_mid, notice_y + 12, 9, 0.573, 0.251, 0.055)

        # ── ⑦ فوتر أخضر (حالة الاختبار) ─────────────
        status = exam.get("status", "scheduled")
        status_colors = {
            "scheduled": (0.024, 0.306, 0.231),
            "completed": (0.44,  0.44,  0.44 ),
            "cancelled": (0.77,  0.19,  0.19 ),
        }
        sr, sg, sb   = status_colors.get(status, (0.024, 0.306, 0.231))
        status_label = STATUS_MAP.get(status, status)
        rect(0, 0, pw, 28, sr, sg, sb)
        footer_txt = (f"حالة الاختبار: {status_label}"
                      f"   |   {ref_num}"
                      f"   |   نظام جدولة اختبارات القاعات")
        text_centered(footer_txt, col_mid, 10, 8, 1, 1, 1)

        # ── رسم الشعار داخل الهيدر الأخضر ─────────────
        if logo_xobj_id and logo_data:
            lw2, lh2  = logo_w, logo_h
            max_logo_h = hdr_h - 12
            scale_factor = max_logo_h / lh2 if lh2 > max_logo_h else 1.0
            draw_w = lw2 * scale_factor
            draw_h = lh2 * scale_factor
            lx = pw - draw_w - 10
            ly = ph - hdr_h + (hdr_h - draw_h) / 2
            logo_cmd = f'q {draw_w:.2f} 0 0 {draw_h:.2f} {lx:.2f} {ly:.2f} cm /Im1 Do Q'
            L.insert(0, logo_cmd)

        # ── كتابة الملف ────────────────────────────────
        content_str  = "\n".join(L)
        comp_content = zlib.compress(content_str.encode("latin-1", errors="replace"))
        cid_cont     = add(b"__CONTENT__" + comp_content)

        page_id  = add('__PAGE__')
        pages_id = add(f'<< /Type /Pages /Kids [{page_id} 0 R] /Count 1 >>')

        # بناء resources: Font دائماً + XObject للشعار لو وُجد
        if logo_xobj_id:
            resources = (
                f'/Font << /F1 {t0_id} 0 R >> '
                f'/XObject << /Im1 {logo_xobj_id} 0 R >>'
            )
        else:
            resources = f'/Font << /F1 {t0_id} 0 R >>'

        objs[page_id - 1] = (
            f'<< /Type /Page /Parent {pages_id} 0 R '
            f'/MediaBox [0 0 {pw:.2f} {ph:.2f}] '
            f'/Contents {cid_cont} 0 R '
            f'/Resources << {resources} >> >>'
        )
        cat_id = add(f'<< /Type /Catalog /Pages {pages_id} 0 R >>')

        with open(filepath, 'wb') as f:
            f.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
            offsets = []
            for i, obj in enumerate(objs):
                offsets.append(f.tell())
                f.write(f'{i+1} 0 obj\n'.encode())
                if i == fs_id - 1:
                    f.write(
                        f'<< /Length {len(comp_font)} /Length1 {len(font_data)} '
                        f'/Filter /FlateDecode >>\nstream\n'.encode()
                    )
                    f.write(comp_font)
                    f.write(b'\nendstream')
                elif isinstance(obj, bytes) and obj.startswith(b'__LOGO_IMG__'):
                    # Image XObject: dictionary + stream في object واحد
                    rest     = obj[12:]
                    # rsplit من اليمين حتى لو البيانات المضغوطة فيها ||
                    parts    = rest.rsplit(b'||', 2)
                    comp_img = parts[0]
                    lw_s     = int(parts[1])
                    lh_s     = int(parts[2])
                    f.write(
                        f'<< /Type /XObject /Subtype /Image '
                        f'/Width {lw_s} /Height {lh_s} '
                        f'/ColorSpace /DeviceRGB /BitsPerComponent 8 '
                        f'/Filter /FlateDecode /Length {len(comp_img)} >>\nstream\n'.encode()
                    )
                    f.write(comp_img)
                    f.write(b'\nendstream')
                elif isinstance(obj, bytes) and obj.startswith(b'__CONTENT__'):
                    comp_data = obj[11:]
                    f.write(
                        f'<< /Length {len(comp_data)} /Filter /FlateDecode >>\nstream\n'.encode()
                    )
                    f.write(comp_data)
                    f.write(b'\nendstream')
                elif isinstance(obj, bytes):
                    f.write(obj)
                else:
                    f.write(obj.encode('latin-1', errors='replace'))
                f.write(b'\nendobj\n')

            xref = f.tell()
            f.write(b"xref\n")
            f.write(f"0 {len(objs)+1}\n".encode())
            f.write(b"0000000000 65535 f \n")
            for o in offsets:
                f.write(f"{o:010d} 00000 n \n".encode())
            f.write(b"trailer\n")
            f.write(f"<< /Size {len(objs)+1} /Root {cat_id} 0 R >>\n".encode())
            f.write(b"startxref\n")
            f.write(f"{xref}\n".encode())
            f.write(b"%%EOF\n")

        return True

    except Exception as e:
        import traceback
        print(f"خطأ Slip PDF: {e}")
        traceback.print_exc()
        return False