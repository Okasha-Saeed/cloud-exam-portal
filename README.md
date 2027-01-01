# University Quiz Portal

Quiz portal for the Department of AI and DS. Semester project for Cloud Computing
(Flask, PostgreSQL, GitHub, Vercel).

Live site: https://cloud-exam-portal-livid.vercel.app

## Author
Individual project by Okasha-Saeed.

## Roles
- **Admin:** adds teachers, courses (code and subject) and students for six classes
  (DS semesters 1, 3, 5, 7 and AI sections A, B), assigns teachers and resets passwords. Students can be uploaded from an Excel or CSV file.
- **Teacher:** creates and opens quizzes with MCQs and short questions, uploads questions from CSV,
  edits questions, marks short answers, sees graphs, and downloads the result sheet, each solved quiz and a
  course file PDF.
- **Student:** changes the temporary password on first login, takes each quiz once, sees marks.

## Quiz rules
MCQs and their options are shuffled for each student. Copy and paste are off. Leaving the quiz
screen or reloading gives a warning, and every 2 warnings cut 1 mark. The student and teacher see
the warnings; the PDFs show only final marks. A browser cannot detect a second phone or computer.

Grades: A 80-100, B 60-79, C 40-59, D 30-39, F below 30 (fail, repeat).

## Files
- `app.py` - login, passwords and student pages
- `staff.py` - admin and teacher pages
- `roster.py` - reads class lists from Excel or CSV
- `core.py` - classes, marking and grades
- `report.py` - PDF result sheet
- `db.py` - database (PostgreSQL online, SQLite on your computer)
- `pages.py` - HTML pages
- `questions.py` - sample questions a teacher can add
- `style.css`, `favicon.svg`, `fireworks.js` - theme, tab icon and celebration

## Settings (environment variables, never commit them)
- `SECRET_KEY` - signs the login session
- `DATABASE_URL` - PostgreSQL connection, set by the hosting platform
- `ADMIN_CODE` (or `TEACHER_CODE`) - needed once, to create the admin account

## Run on Windows
    python -m venv venv
    venv\Scripts\python -m pip install -r requirements.txt
    $env:ADMIN_CODE="choose-your-own-code"
    venv\Scripts\python app.py

Open http://127.0.0.1:5000

## Tools used
AI assistance: Claude (code and setup help).
