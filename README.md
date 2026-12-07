# Exam Hall Scheduling System

A desktop application that replaces a manual, Excel-based exam-hall booking process at the College of Business Administration, Prince Sattam Bin Abdulaziz University. It schedules exams across halls with automatic conflict detection, role-based access, full Arabic reporting, and a built-from-scratch Arabic PDF engine that needs no external libraries.

> نظام مكتبي لجدولة اختبارات القاعات، يحل محل إجراء حجز يدوي كان يُدار على Excel في كلية إدارة الأعمال بجامعة الأمير سطام بن عبدالعزيز. يجدول الاختبارات مع كشف تعارض آلي، صلاحيات مستخدمين، وتقارير عربية كاملة.

Graduation project — supervised by Dr. Maged Al-Ghamdi.

---

## Highlights

- **Zero-dependency Arabic PDF engine.** Generates right-to-left PDF reports and per-student booking slips by embedding a TrueType font, subsetting glyphs, and implementing Arabic letter shaping and bidirectional text ordering directly — no `reportlab`, no `arabic-reshaper`, no `python-bidi`. See `export.py`.
- **Conflict detection on two axes.** A hall cannot be double-booked, and the same instructor cannot be assigned to two exams at the same time (even in different halls). Invalid or unreadable times fail closed — they are treated as a conflict rather than silently allowed.
- **Real security.** Passwords hashed with PBKDF2-HMAC-SHA256 (200,000 iterations, per-user salt), automatic account lockout after 5 failed attempts, and legacy SHA-256 hashes upgraded transparently on next login.
- **Runs the full systems-analysis cycle:** requirements, data model, implementation, testing, and a 43-page technical report (`docs/Project_Report.pdf`), with DFD and ERD diagrams.

## Features

- Role-based access: **admin** (full control) and **staff** (manage only their own bookings)
- Visual day timeline (08:00–20:00) showing booked / free / elapsed time at a glance, with a live "now" marker
- Smart booking: suggests only genuinely free one-hour slots; never proposes a past or occupied time
- Excel import and export of the exam schedule (via `openpyxl`)
- Arabic PDF schedule export and individual booking slips (A5) for sharing with students
- Official and custom holidays — bookings are blocked on those days
- Audit log of key actions (logins, add/update/delete)
- Automatic daily database backup, keeping the last 10 copies
- Full Arabic (RTL) interface built with Tkinter

## Tech stack

- **Python** (standard library + Tkinter)
- **SQLite** for storage
- **openpyxl** for Excel import/export
- **Pillow** (optional) — only a fallback path for logo rendering; the app runs without it

## Database

SQLite with six tables: `users`, `halls`, `courses`, `exams`, `audit_log`, `custom_holidays`. The schema self-migrates from older versions on startup (adds missing columns, normalizes time and capacity formats).

## Project structure

```
main.py                 Entry point — dependency check, DB init, launches login
login.py                Login window (lockout, animated branding)
dashboard.py            Main shell, navigation, calendar and stats views
halls_inquiry_page.py   Hall availability, timeline, slot booking
settings_page.py        Users, courses, halls, holidays, security, backups
database.py             Data layer: schema, auth, conflict logic, backups
export.py               Excel export + zero-dependency Arabic PDF engine
theme.py                Shared colors, fonts, and constants
logo_utils.py           University logo assets/helpers
docs/Project_Report.pdf 43-page technical report (DFD, ERD, testing)
```

## Running it

Requires Python 3.9+ with Tkinter (bundled with the standard Windows/macOS Python installers).

```bash
pip install openpyxl Pillow
python main.py
```

On Windows you can also double-click `تشغيل_البرنامج.bat`.

Default administrator account on first run: **admin / admin123** — change it immediately from Settings → Security.

## Notes

- A Flask-based web version of this system was also built; this repository is the desktop application.
- The database file is created automatically on first run and is intentionally excluded from version control.
