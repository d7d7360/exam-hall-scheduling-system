"""
====================================================
  نقطة تشغيل النظام - main.py
  مشروع: نظام جدولة اختبارات القاعات
  جامعة الأمير سطام بن عبدالعزيز - كلية إدارة الأعمال
  ─────────────────────────────────────────────────
  شغّل البرنامج من هنا فقط:   python main.py
  أو بالنقر المزدوج على:      تشغيل_البرنامج.bat
====================================================
"""

import os
import sys
import traceback

# نجعل مجلد المشروع هو مجلد العمل دائماً، مهما كان مكان التشغيل.
# هذا يحل مشكلة "البرنامج ما يفتح إلا لو كتبت مسار الملف كامل".
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# نجبر مخرجات الطباعة على ترميز UTF-8.
# بدون هذا، تشغيل البرنامج من نافذة أوامر بترميز cp1252 (وهو الافتراضي
# في بعض بيئات ويندوز) يجعل أي رسالة عربية أو رمز مثل ✅ يُسقط البرنامج
# بخطأ UnicodeEncodeError قبل أن تظهر الواجهة أصلاً.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _check_requirements():
    """يتأكد من وجود المكتبات المطلوبة ويعطي رسالة واضحة بدل Traceback."""
    missing = []
    try:
        import tkinter          # noqa: F401
    except ImportError:
        missing.append("tkinter (أعد تثبيت Python وفعّل خيار tcl/tk)")
    try:
        import openpyxl         # noqa: F401
    except ImportError:
        missing.append("openpyxl  →  pip install openpyxl")
    try:
        from PIL import Image   # noqa: F401
    except ImportError:
        missing.append("Pillow    →  pip install Pillow")
    return missing


def main():
    missing = _check_requirements()
    if missing:
        print("=" * 55)
        print("  لا يمكن تشغيل البرنامج — مكتبات ناقصة:")
        for m in missing:
            print("   -", m)
        print("=" * 55)
        input("اضغط Enter للخروج...")
        return 1

    import database
    database.initialize_database()

    from login import LoginWindow
    LoginWindow().run()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        print("\n حدث خطأ غير متوقع:\n")
        traceback.print_exc()
        input("\nاضغط Enter للخروج...")
        sys.exit(1)