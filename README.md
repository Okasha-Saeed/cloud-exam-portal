# Cloud Exam Portal

Online quiz app with student and teacher logins, a server-side timer, automatic marking,
quiz upload from CSV and a teacher dashboard with graphs.
Six classes (DS semesters 1, 3, 5, 7 and AI sections A, B); each teacher has their own subject dashboard.
Semester project for Cloud Computing (Flask, GitHub, Vercel).

Live site: https://cloud-exam-portal-livid.vercel.app

## Team
- Okasha-Saeed
- usaid8260-dotcom
- MHassaanAli-hub

## Files
- `app.py` - routes, login, timer, marking and dashboard
- `db.py` - database (PostgreSQL online, SQLite on your computer)
- `pages.py` - HTML pages
- `questions.py` - sample questions a teacher can add
- `style.css`, `favicon.svg` - theme and tab icon
- `fireworks.js` - celebration for marks of 80% and above

## Settings (environment variables, never commit them)
- `SECRET_KEY` - signs the login session
- `DATABASE_URL` - PostgreSQL connection, set by the hosting platform
- `TEACHER_CODE` - needed to create a teacher account

## Run on Windows
    python -m venv venv
    venv\Scripts\python -m pip install -r requirements.txt
    $env:TEACHER_CODE="choose-your-own-code"
    venv\Scripts\python app.py

Open http://127.0.0.1:5000

## Tools used
AI assistance: Claude (code and setup help).
