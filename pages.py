"""HTML pages, kept as Jinja templates."""

BASE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}University Quiz Portal{% endblock %}</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&display=swap">
  <link rel="stylesheet" href="/style.css">
</head>
<body>
  <header class="bar">
    <a class="brand" href="/"><img src="/favicon.svg" alt="" width="30" height="30">University Quiz Portal</a>
    {% block status %}{% if g.user %}
    <form action="/logout" method="post" class="who">
      <input type="hidden" name="csrf" value="{{ csrf_token() }}">
      <span><b>{{ g.user.name }}</b> <small>{{ CLASSES.get(g.user.class_code, "Student") if g.user.role == "student" else g.user.role|title }}</small></span><button class="ghost">Log out</button>
    </form>{% endif %}{% endblock %}
  </header>
  <main>
    {% for message in get_flashed_messages() %}<p class="notice" role="status">{{ message }}</p>{% endfor %}
    {% block main %}{% endblock %}
  </main>
</body>
</html>"""

HOME = """{% extends "base.html" %}
{% block main %}
<section class="hero">
  <div>
    <h1>Take your quizzes online</h1>
    <p class="lead">Quiz portal of the Department of AI and DS. Timed quizzes, instant marks and result sheets.</p>
    <div class="row"><a class="button" href="/login">Log in</a>{% if first_run %}<a class="button outline" href="/setup">Set up the admin account</a>{% endif %}</div>
  </div>
  <div class="sheet" aria-hidden="true">
    {% for filled in [1, 0, 3, 2, 1, 3] %}
    <div class="line"><b>{{ loop.index }}</b>{% for i in range(4) %}<span class="dot{% if i == filled %} on{% endif %}">{{ "ABCD"[i] }}</span>{% endfor %}</div>
    {% endfor %}
  </div>
</section>
<ul class="rules">
  <li>The timer starts when you press Start quiz.</li>
  <li>Refreshing the page does not reset the time.</li>
  <li>The quiz submits itself when time runs out.</li>
</ul>
{% endblock %}"""

QUIZ_PAGE = """{% extends "base.html" %}
{% block title %}Quiz in progress | University Quiz Portal{% endblock %}
{% block status %}<div class="status"><span id="done">0</span> of {{ questions|length }} answered <strong id="timer" role="timer">--:--</strong></div><div class="progress" aria-hidden="true"><i id="bar"></i></div>{% endblock %}
{% block main %}
<h1 class="small">{{ quiz.title }}</h1>
<p class="notice">Stay on this page until you submit. Copy and paste are off. Switching tab or app, answering a call, opening another window or reloading gives a warning, and every 2 warnings cut 1 mark. Warnings so far: <b id="warned">{{ warnings }}</b></p>
<div id="warning" class="warning" role="alertdialog" aria-labelledby="warning-title" hidden>
  <div><h2 id="warning-title"></h2><p id="warning-text"></p><button type="button" id="warning-ok">Back to the quiz</button></div>
</div>
<p id="blocked" class="toast" role="status" hidden>Copy and paste are off during the quiz.</p>
<form id="quiz" method="post">
  <input type="hidden" name="csrf" value="{{ csrf_token() }}">
  {% for item in questions %}
  {% set n = item.id %}
  <fieldset>
    <legend><b>{{ loop.index }}.</b> {{ item.text }}</legend>
    {% if item.kind == "short" %}
    <textarea name="q{{ n }}" rows="4" maxlength="1000" placeholder="Write your answer ({{ item.marks }} marks)" aria-label="Your answer"></textarea>
    {% else %}
    {% for value, option in item.choices %}
    <label class="option">
      <input type="radio" name="q{{ n }}" value="{{ value }}">
      <span class="dot">{{ "ABCD"[loop.index0] }}</span><span>{{ option }}</span>
    </label>
    {% endfor %}
    {% endif %}
  </fieldset>
  {% endfor %}
  <button>Submit quiz</button>
</form>
<script>
  let leaving = false;
  const form = document.getElementById("quiz");
  const timer = document.getElementById("timer");
  const end = Date.now() + {{ left }} * 1000;
  function tick() {
    const left = Math.max(0, Math.round((end - Date.now()) / 1000));
    timer.textContent = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
    timer.classList.toggle("low", left <= 60);
    if (left === 0) { clearInterval(clock); leaving = true; form.submit(); }
  }
  const clock = setInterval(tick, 500);
  tick();
  function count() {
    const written = [...form.querySelectorAll("textarea")].filter(box => box.value.trim()).length;
    const done = form.querySelectorAll("input:checked").length + written;
    document.getElementById("done").textContent = done;
    document.getElementById("bar").style.width = done * 100 / {{ questions|length }} + "%";
  }
  form.addEventListener("change", count);
  form.addEventListener("input", count);
  count();

  // Anti-cheating: no copy or paste, and a warning each time the student leaves the quiz.
  let toast;
  for (const type of ["copy", "cut", "paste", "drop", "dragstart", "contextmenu"]) {
    document.addEventListener(type, event => {
      event.preventDefault();
      const note = document.getElementById("blocked");
      note.hidden = false;
      clearTimeout(toast);
      toast = setTimeout(() => note.hidden = true, 2500);
    });
  }
  let last = 0;
  async function leftQuiz(reason) {
    if (leaving || Date.now() - last < 3000) return;
    last = Date.now();
    const body = new FormData();
    body.append("csrf", form.elements.csrf.value);
    body.append("reason", reason);
    const reply = await fetch("/attempt/{{ attempt_id }}/warning", {method: "POST", body, keepalive: true});
    if (!reply.ok) return;
    const now = await reply.json();
    document.getElementById("warned").textContent = now.warnings;
    document.getElementById("warning-title").textContent = "Warning " + now.warnings + ": you left the quiz";
    document.getElementById("warning-text").textContent = now.cut
      ? now.cut + (now.cut === 1 ? " mark" : " marks") + " will be cut from your score."
      : "One more warning will cut 1 mark.";
    document.getElementById("warning").hidden = false;
  }
  document.getElementById("warning-ok").addEventListener("click", () => document.getElementById("warning").hidden = true);
  document.addEventListener("visibilitychange", () => { if (document.hidden) leftQuiz("hidden"); });
  window.addEventListener("blur", () => setTimeout(() => { if (!document.hasFocus()) leftQuiz("blur"); }, 300));
  form.addEventListener("submit", () => leaving = true);
  window.addEventListener("beforeunload", () => leaving = true);
  window.addEventListener("pageshow", () => leaving = false);
</script>
{% endblock %}"""

RESULT = """{% extends "base.html" %}
{% block title %}Result | University Quiz Portal{% endblock %}
{% block main %}
{% if party %}<canvas id="sky" aria-hidden="true"{% if first %} data-auto="1"{% endif %}></canvas>{% endif %}
{% if a.pending %}
<section class="panel">
  <h1 class="small">{{ a.name }}: answers received</h1>
  <p>{{ a.title }}. The teacher has to check the short answers. Marks and grade will appear after that. Open this subject again later and press See result.</p>
  <p><a class="button" href="{{ back }}">Back</a>{% if teaches %} <a class="button outline" href="/teacher/attempt/{{ a.id }}/mark">Check answers</a>{% endif %}</p>
</section>
{% else %}
<section class="stage {{ 'party' if percent >= 80 else 'pass' if percent >= 50 else 'try' }}">
  <div class="ring" style="--p: {{ percent }}"><span>{{ a.score }}/{{ a.total }}</span></div>
  <div>
    <p class="badge">{{ badge }}</p>
    <h1>{{ a.name }} scored {{ percent }}%</h1>
    {% if mine %}<p class="cheer">{{ message }}</p>{% endif %}
    <p>{{ a.title }}. Grade {{ grade }}{% if grade == "F" %} (fail, repeat){% endif %}. Time taken {{ took|clock }}.{% if late %} Time was over before the quiz arrived, so no answers were counted.{% endif %}</p>
    <div class="row">
      <a class="button light" href="{{ back }}">Back</a>
      {% if party %}<button type="button" class="light" id="again">Celebrate again</button>{% endif %}
    </div>
  </div>
</section>
{% endif %}
{% if a.warnings %}
<section class="flag">
  <h2>{{ "You" if mine else a.name }} left the quiz {{ a.warnings }} {{ "time" if a.warnings == 1 else "times" }}</h2>
  {% if a.pending %}<p>Every 2 warnings cut 1 mark. The cut is applied when the answers are checked.</p>
  {% elif a.penalty %}<p class="sum">Marks earned {{ a.score + a.penalty }}, cut for warnings {{ a.penalty }}, final marks <b>{{ a.score }}/{{ a.total }}</b></p>
  {% else %}<p>No marks were cut. Every 2 warnings cut 1 mark.</p>{% endif %}
  <ul>{% for seconds, why in warning_log %}<li>{{ why }}, at {{ seconds|clock }} of the quiz</li>{% endfor %}</ul>
</section>
{% endif %}
{% if review is none %}<p class="notice">Answers will appear here after your teacher closes the quiz.</p>{% endif %}
{% for row in review or [] %}
<article class="review {{ 'right' if row.awarded == row.marks else 'wrong' }}">
  <h2>{{ loop.index }}. {{ row.q }}</h2>
  {% if row.kind == "short" %}
  <p><b>{{ "Not checked yet" if row.awarded is none else "Marks: %s/%s" % (row.awarded, row.marks) }}.</b> Your answer: {{ row.text or "not answered" }}</p>
  {% if row.model %}<p>Model answer: {{ row.model }}</p>{% endif %}
  {% else %}
  <p><b>{{ "Correct" if row.correct else "Incorrect" }}.</b>
     Your answer: {{ row.options[row.chosen] if row.chosen is not none else "not answered" }}</p>
  {% if not row.correct %}<p>Right answer: {{ row.options[row.answer] }}</p>{% endif %}
  {% endif %}
</article>
{% endfor %}
{% if party %}<script src="/fireworks.js"></script>{% endif %}
{% endblock %}"""

SETUP = """{% extends "base.html" %}
{% block title %}Admin setup | University Quiz Portal{% endblock %}
{% block main %}
<form method="post" class="panel narrow">
  <h1 class="small">Admin setup</h1><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <p>This creates the only admin account.</p>
  <label>Admin username <input name="username" required autocomplete="username"></label>
  <label>New password <input type="password" name="password" minlength="8" required autocomplete="new-password"></label>
  <label>Confirm password <input type="password" name="confirm" minlength="8" required autocomplete="new-password"></label>
  <label>Setup code <input type="password" name="code" required autocomplete="off"></label>
  <button>Create admin</button>
</form>
{% endblock %}"""

LOGIN = """{% extends "base.html" %}
{% block title %}Log in | University Quiz Portal{% endblock %}
{% block main %}
<form method="post" class="panel narrow">
  <h1 class="small">Log in</h1><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <label>Registration number or username <input name="username" required autocomplete="username"></label>
  <label>Password <input type="password" name="password" required autocomplete="current-password"></label>
  <button>Log in</button>
  <p><a href="/forgot">Forgot password?</a></p>
</form>
{% endblock %}"""

NEWPASS = """{% extends "base.html" %}
{% block title %}New password | University Quiz Portal{% endblock %}
{% block main %}
<form method="post" class="panel narrow">
  <h1 class="small">Choose your own password</h1><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <label>New password <input type="password" name="password" minlength="8" required autocomplete="new-password"></label>
  <label>Confirm password <input type="password" name="confirm" minlength="8" required autocomplete="new-password"></label>
  <button>Save password</button>
</form>
{% endblock %}"""

FORGOT = """{% extends "base.html" %}
{% block title %}Forgot password | University Quiz Portal{% endblock %}
{% block main %}
<div class="panel narrow">
  <h1 class="small">Forgot password</h1>
  {% if status %}<p class="notice" role="status">{{ status }}</p>{% endif %}
  <form method="post"><input type="hidden" name="csrf" value="{{ csrf_token() }}">
    <label>Registration number or username <input name="username" required></label>
    <div class="row"><button name="action" value="ask">Send reset request</button><button class="outline" name="action" value="check">Check my request</button></div>
  </form>
  <p><a href="/login">Back to log in</a></p>
</div>
{% endblock %}"""

COURSES = """{% extends "base.html" %}
{% block title %}My courses | University Quiz Portal{% endblock %}
{% block main %}
<section class="welcome">
  <h1>Hello {{ g.user.name }}</h1>
  <p>{{ CLASSES[g.user.class_code] }}, registration number {{ g.user.username|upper }}</p>
</section>
<h2 class="gap">My courses</h2>
<div class="classes">
  {% for c in courses %}
  <a class="class" href="/course/{{ c.id }}"><b>{{ c.name }}</b><span>{{ c.code }}</span><span>{{ c.teacher or "Teacher not assigned" }}</span>
  {% if c.waiting %}<span class="new">Quiz waiting: {{ c.waiting }}</span>{% endif %}{% if c.fresh %}<span class="new">New result: {{ c.fresh }}</span>{% endif %}</a>
  {% else %}<p>No course has been added for your class yet.</p>{% endfor %}
</div>
{% endblock %}"""

COURSE = """{% extends "base.html" %}
{% block title %}Course | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/courses">Back to my courses</a></p>
<h1 class="small">{{ course.code }}: {{ course.name }} <small>({{ teacher.name if teacher else "Teacher not assigned" }})</small></h1>
{% for quiz in waiting %}
<form method="post" action="/quiz/{{ quiz.id }}/start" class="panel item"><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <div><h2>{{ quiz.title }}</h2><p>{{ quiz.total }} questions, {{ quiz.minutes }} minutes, one attempt. Do not leave the quiz page: every 2 warnings cut 1 mark.</p></div>
  <button>Start quiz</button>
</form>
{% endfor %}
{% if done %}
<h2 class="gap">My quiz marks</h2>
<div class="scroll"><table>
  <tr><th>Quiz</th><th>Marks</th><th>Grade</th><th></th></tr>
  {% for quiz, a in done %}<tr><td>{{ quiz.title }}</td>
    {% if a.pending %}<td>Being checked by teacher</td><td>-</td><td></td>
    {% elif not a.seen %}<td><span class="new">New result</span></td><td>-</td><td><a class="button" href="/result/{{ a.id }}">See result</a></td>
    {% else %}<td>{{ a.score }}/{{ a.total }}</td><td>{{ grade_of(a.score, a.total) }}</td><td><a href="/result/{{ a.id }}">See</a></td>{% endif %}</tr>{% endfor %}
  {% if total %}<tr><th>Total</th><th>{{ score }}/{{ total }}</th><th>{{ grade_of(score, total) }}</th><th></th></tr>{% endif %}
</table></div>
{% elif not waiting %}<p>No quiz in this subject yet.</p>{% endif %}
{% endblock %}"""

ADMIN = """{% extends "base.html" %}
{% block title %}Admin | University Quiz Portal{% endblock %}
{% block main %}
<section class="welcome"><h1>Admin dashboard</h1><p>Department of AI and DS</p></section>
<h2 class="gap">Password reset requests ({{ asks|length }})</h2>
{% for u in asks %}
<form method="post" action="/admin/reset/{{ u.id }}" class="panel item"><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <div><h2>{{ u.name }}</h2><p>{{ u.role|title }}, {{ u.username|upper if u.role == "student" else u.username }}{% if u.class_code %}, {{ CLASSES[u.class_code] }}{% endif %}</p></div>
  <div class="row"><input name="password" minlength="8" required placeholder="New password" aria-label="New password" autocomplete="off"><button>Reset password</button></div>
</form>
{% else %}<p>No requests.</p>{% endfor %}
<h2 class="gap">Teachers and classes</h2>
<p><a class="button" href="/admin/teachers">Teachers ({{ teacher_count }})</a></p>
<div class="classes">
  {% for code, label in CLASSES.items() %}
  <a class="class" href="/admin/class/{{ code }}"><b>{{ label }}</b><span>Courses: {{ subjects.get(code, 0) }}</span><span>Students: {{ students.get(code, 0) }}</span></a>
  {% endfor %}
</div>
{% endblock %}"""

ADMIN_TEACHERS = """{% extends "base.html" %}
{% block title %}Teachers | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/admin">Back to admin dashboard</a></p>
<h1 class="small">Teachers</h1>
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="add">
  <h2>Add a teacher</h2>
  <label>Teacher name <input name="name" maxlength="60" required></label>
  <label>Username <input name="username" maxlength="30" required autocomplete="off"></label>
  <label>Password (8 or more; leave empty to set it later) <input name="password" minlength="8" autocomplete="off"></label>
  <button>Add teacher</button>
</form>
{% for t in teachers %}
<div class="panel">
  <h2>{{ t.name }} <small>({{ t.username }})</small></h2>
  <p>{% for c in t.courses %}{{ c.code }} {{ c.name }} ({{ CLASSES[c.class_code] }}){{ "; " if not loop.last }}{% else %}No course assigned. Open a class to assign one.{% endfor %}</p>
  <form method="post" action="/admin/reset/{{ t.id }}" class="row"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="back" value="/admin/teachers">
    <input name="password" minlength="8" required placeholder="New password" aria-label="New password" autocomplete="off"><button class="outline">Reset password</button></form>
  <form method="post" class="top" onsubmit="return confirm('Remove this teacher?')"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="{{ t.id }}"><button class="outline">Remove teacher</button></form>
</div>
{% endfor %}
{% endblock %}"""

ROSTER = """<form method="post" enctype="multipart/form-data" class="panel gap"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="students">
  <h2>Add students</h2>
  <label>Upload an Excel or CSV file with names and registration numbers <input type="file" name="roster" accept=".xlsx,.csv"></label>
  <label>Or type them, one per line: name, registration number <textarea name="list" rows="4" placeholder="Ali Khan, F23-DS-001"></textarea></label>
  <label>Temporary password for these students (8 or more) <input name="password" minlength="8" required autocomplete="off"></label>
  <button>Add students</button>
</form>"""

ADMIN_CLASS = """{% extends "base.html" %}
{% block title %}Class | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/admin">Back to admin dashboard</a></p>
<h1 class="small">{{ CLASSES[code] }}</h1>
{% macro pick(current) %}<select name="teacher_id" aria-label="Teacher"><option value="">No teacher yet</option>{% for t in teachers %}<option value="{{ t.id }}" {% if t.id == current %}selected{% endif %}>{{ t.name }}</option>{% endfor %}</select>{% endmacro %}
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="course">
  <h2>Add a course</h2>
  <div class="row"><input name="code" maxlength="20" required placeholder="Course code" aria-label="Course code"><input name="name" maxlength="80" required placeholder="Subject name" aria-label="Subject name">{{ pick(none) }}<button>Add course</button></div>
</form>
{% for c in courses %}
<div class="panel item">
  <div><h2>{{ c.code }}: {{ c.name }} <small>({% for t in teachers if t.id == c.teacher_id %}{{ t.name }}{% else %}No teacher yet{% endfor %})</small></h2></div>
  <form method="post" class="row"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="assign"><input type="hidden" name="id" value="{{ c.id }}">{{ pick(c.teacher_id) }}<button class="outline">Save teacher</button></form>
  <form method="post" onsubmit="return confirm('Delete this course, its quizzes and marks?')"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="delete_course"><input type="hidden" name="id" value="{{ c.id }}"><button class="outline">Delete</button></form>
</div>
{% endfor %}
""" + ROSTER + """
<h2 class="gap">{{ students|length }} students</h2>
<div class="scroll"><table>
  <tr><th>Name</th><th>Registration no.</th><th>Password</th><th>Reset</th><th></th></tr>
  {% for s in students %}<tr><td>{{ s.name }}</td><td>{{ s.username|upper }}</td><td>{{ "Temporary" if s.must_change else "Set by student" }}</td>
  <td><form method="post" action="/admin/reset/{{ s.id }}" class="row"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="back" value="/admin/class/{{ code }}"><input name="password" minlength="8" required placeholder="New password" aria-label="New password" autocomplete="off"><button class="outline">Reset</button></form></td>
  <td><form method="post" onsubmit="return confirm('Remove this student and their marks?')"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="remove"><input type="hidden" name="id" value="{{ s.id }}"><button class="outline">Remove</button></form></td></tr>{% endfor %}
</table></div>
{% endblock %}"""

TEACHER = """{% extends "base.html" %}
{% block title %}Teacher dashboard | University Quiz Portal{% endblock %}
{% block main %}
<section class="welcome"><h1>Welcome {{ g.user.name }}</h1><p>Your courses</p></section>
<div class="classes gap">
  {% for c in courses %}
  <a class="class" href="/teacher/course/{{ c.id }}"><b>{{ c.name }}</b><span>{{ c.code }}, {{ CLASSES[c.class_code] }}</span><span>Students: {{ c.students }}</span><span>Quizzes: {{ c.quizzes }}</span></a>
  {% else %}<p>The admin has not assigned a course to you yet.</p>{% endfor %}
</div>
{% endblock %}"""

TEACHER_COURSE = """{% extends "base.html" %}
{% block title %}Course | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/teacher">Back to my courses</a></p>
<h1 class="small">{{ course.code }}: {{ course.name }} <small>({{ g.user.name }}) {{ CLASSES[course.class_code] }}</small></h1>
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <h2>New quiz</h2>
  <div class="row"><input name="title" maxlength="80" required placeholder="Quiz title" aria-label="Quiz title"><input type="number" name="minutes" min="1" max="180" value="5" aria-label="Minutes" class="short"><button>Create quiz</button></div>
</form>
{% for quiz in quizzes %}
<div class="panel item">
  <div><h2>{{ quiz.title }}</h2><p>{{ "Open for students" if quiz.is_open else "Closed" }}. {{ quiz.total }} questions, {{ quiz.minutes }} minutes</p></div>
  <div class="row"><a class="button outline" href="/teacher/quiz/{{ quiz.id }}">Edit or upload</a><a class="button outline" href="/teacher/quiz/{{ quiz.id }}/results">Results</a><a class="button" href="/teacher/quiz/{{ quiz.id }}/pdf">Result sheet</a><a class="button" href="/teacher/quiz/{{ quiz.id }}/course-file">Course file</a></div>
</div>
{% endfor %}
<h2 class="gap">Students and marks</h2>
<div class="scroll"><table>
  <tr><th>Name</th><th>Registration no.</th>{% for quiz in quizzes %}<th>{{ quiz.title }}</th>{% endfor %}</tr>
  {% for s in students %}<tr><td>{{ s.name }}</td><td>{{ s.username|upper }}</td>
  {% for quiz in quizzes %}{% set a = marks.get((s.id, quiz.id)) %}<td>{% if a and a.pending %}To check{% elif a %}{{ a.score }}/{{ a.total }} ({{ grade_of(a.score, a.total) }}){% else %}-{% endif %}</td>{% endfor %}</tr>{% endfor %}
</table></div>
{% if not students %}<p>No students have been added to this class yet.</p>{% endif %}
{% endblock %}"""

EDIT = """{% extends "base.html" %}
{% block title %}Edit quiz | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/teacher/course/{{ course.id }}">Back to {{ course.code }}</a></p>
<h1 class="small">{{ quiz.title }}</h1>
<form method="post" class="panel item"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="open">
  <div><h2>{{ "This quiz is open" if quiz.is_open else "This quiz is closed" }}</h2><p>{{ "Students can take it now. They see the answers after you close it." if quiz.is_open else "Students cannot start it until you open it." }}</p></div>
  <button>{{ "Close quiz" if quiz.is_open else "Open for students" }}</button>
</form>
<form method="post" enctype="multipart/form-data" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="upload">
  <h2>Upload questions from a CSV file</h2>
  <p>Columns: question, A, B, C, D, correct letter, marks. For a short question write SHORT as the letter. <a href="/sample.csv">Download a sample file</a></p>
  <div class="row"><input type="file" name="file" accept=".csv" required aria-label="CSV file"><button>Upload</button></div>
</form>
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="add">
  <h2>Add one MCQ</h2>
  <label>Question <input name="text" required></label>
  {% for i in range(4) %}<label>Option {{ "ABCD"[i] }} <input name="o{{ i }}" required></label>{% endfor %}
  <label>Correct answer <select name="answer">{% for i in range(4) %}<option value="{{ i }}">{{ "ABCD"[i] }}</option>{% endfor %}</select></label>
  <button>Add question</button>
</form>
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="short">
  <h2>Add a short question</h2>
  <label>Question <input name="text" maxlength="500" required></label>
  <label>Model answer (optional, for the course file) <textarea name="model" rows="3" maxlength="1000"></textarea></label>
  <label>Marks <input type="number" name="marks" min="1" max="20" value="2" class="short"></label>
  <button>Add short question</button>
</form>
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="time">
  <h2>Time limit in minutes</h2>
  <div class="row"><input type="number" name="minutes" min="1" max="180" value="{{ quiz.minutes }}" aria-label="Minutes" class="short"><button>Save time</button></div>
</form>
<h2 class="gap">{{ questions|length }} questions</h2>
{% if not questions %}<form method="post"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="sample"><button class="outline">Add 10 sample cloud questions</button></form>{% endif %}
{% for item in questions %}
<form method="post" class="panel item"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="remove"><input type="hidden" name="question" value="{{ item.id }}">
  <div><b>{{ loop.index }}. {{ item.text }}</b><p>{% if item.kind == "short" %}Short question, {{ item.marks }} marks{% else %}Correct: {{ item.options[item.answer] }}{% endif %}</p></div>
  <div class="row"><a class="button outline" href="/teacher/quiz/{{ quiz.id }}/question/{{ item.id }}">Edit</a><button class="outline">Remove</button></div>
</form>
{% endfor %}
<form method="post" class="gap" onsubmit="return confirm('Delete this quiz and all of its marks?')"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="delete_quiz"><button class="outline">Delete this quiz</button></form>
{% endblock %}"""

RESULTS = """{% extends "base.html" %}
{% block title %}Results | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/teacher/course/{{ course.id }}">Back to {{ course.code }}</a></p>
<h1 class="small">{{ quiz.title }}: results</h1>
<p class="row"><a class="button" href="/teacher/quiz/{{ quiz.id }}/pdf">Result sheet</a> <a class="button" href="/teacher/quiz/{{ quiz.id }}/course-file">Course file (all solved quizzes)</a></p>
{% if waiting %}<p class="notice">{{ waiting }} students have short answers to check. Check them before you download the course file.</p>{% endif %}
<p class="lead">{{ count }} of {{ rows|length }} students attempted. Average marks {{ average }}%. Average time {{ average_time|clock }}.</p>
{% if count %}
<section class="panel"><h2>Grades</h2>{% for label, n in bands %}<div class="graph"><span>{{ label }}</span><div><i style="width: {{ n * 100 / most }}%"></i></div><b>{{ n }}</b></div>{% endfor %}</section>
<section class="panel"><h2>Time taken</h2>{% for a in done %}<div class="graph"><span>{{ a.name }}</span><div><i style="width: {{ [100, a.took * 100 / (quiz.minutes * 60)]|min }}%"></i></div><b>{{ a.took|clock }}</b></div>{% endfor %}</section>
<section class="panel"><h2>Average score per question (hardest first)</h2>{% for q, percent in hardest %}<div class="graph"><span>{{ q }}</span><div><i style="width: {{ percent }}%"></i></div><b>{{ percent }}%</b></div>{% endfor %}</section>
{% endif %}
<div class="scroll"><table>
  <tr><th>Name</th><th>Registration no.</th><th>Marks</th><th>Grade</th><th>Warnings</th><th></th><th></th></tr>
  {% for a in rows %}<tr><td>{{ a.name }}</td><td>{{ a.username|upper }}</td>
  {% if a.attempt_id %}<td>{{ "To check" if a.pending else "%s/%s" % (a.score, a.total) }}</td><td>{{ "-" if a.pending else grade_of(a.score, a.total) }}</td>
  <td>{% if a.warnings %}<b class="flagged">{{ a.warnings }}</b>{% if a.penalty %}: {{ a.penalty }} cut, earned {{ a.score + a.penalty }}{% elif a.pending %}: cut applies after checking{% else %}: no cut{% endif %}{% else %}0{% endif %}</td><td class="links">{% if a.written %}<a class="button" href="/teacher/attempt/{{ a.attempt_id }}/mark">{{ "Check answers" if a.pending else "Edit marks" }}</a> {% endif %}<a href="/result/{{ a.attempt_id }}">Review</a> <a href="/teacher/attempt/{{ a.attempt_id }}/pdf">PDF</a></td>
  <td><form method="post" onsubmit="return confirm('Delete these marks and let the student try again?')"><input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="attempt" value="{{ a.attempt_id }}"><button class="outline">Allow retake</button></form></td>
  {% else %}<td>Not attempted</td><td>-</td><td>-</td><td></td><td></td>{% endif %}</tr>{% endfor %}
</table></div>
{% endblock %}"""

MARK = """{% extends "base.html" %}
{% block title %}Check answers | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/teacher/quiz/{{ quiz.id }}/results">Back to results</a></p>
<h1 class="small">{{ student.name }} ({{ student.username|upper }}): {{ quiz.title }}</h1>
<form method="post"><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  {% for row in answers %}{% if row.kind == "short" %}
  <div class="panel">
    <h2>{{ loop.index }}. {{ row.q }}</h2>
    <p class="written"><b>Answer:</b> {{ row.text or "not answered" }}</p>
    {% if row.model %}<p class="written"><b>Model answer:</b> {{ row.model }}</p>{% endif %}
    <label>Marks out of {{ row.marks }} <input type="number" name="m{{ loop.index0 }}" min="0" max="{{ row.marks }}" value="{{ '' if row.awarded is none else row.awarded }}" class="short" required></label>
  </div>
  {% endif %}{% endfor %}
  <button>Save marks</button>
</form>
{% endblock %}"""

QEDIT = """{% extends "base.html" %}
{% block title %}Edit question | University Quiz Portal{% endblock %}
{% block main %}
<p><a href="/teacher/quiz/{{ quiz.id }}">Back to {{ quiz.title }}</a></p>
<h1 class="small">Edit question</h1>
<form method="post" class="panel"><input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <label>Question <textarea name="text" rows="3" maxlength="500" required>{{ item.text }}</textarea></label>
  {% if item.kind == "short" %}
  <label>Model answer <textarea name="model" rows="4" maxlength="1000">{{ item.model }}</textarea></label>
  {% else %}
  {% for option in item.options %}<label>Option {{ "ABCD"[loop.index0] }} <input name="o{{ loop.index0 }}" value="{{ option }}" required></label>{% endfor %}
  <label>Correct answer <select name="answer">{% for i in range(4) %}<option value="{{ i }}" {% if i == item.answer %}selected{% endif %}>{{ "ABCD"[i] }}</option>{% endfor %}</select></label>
  {% endif %}
  <label>Marks <input type="number" name="marks" min="1" max="20" value="{{ item.marks }}" class="short"></label>
  <button>Save question</button>
</form>
<p>Students who already took this quiz keep the question and marks they had.</p>
{% endblock %}"""

PAGES = {
    "qedit.html": QEDIT,
    "mark.html": MARK,
    "base.html": BASE,
    "home.html": HOME,
    "quiz.html": QUIZ_PAGE,
    "result.html": RESULT,
    "setup.html": SETUP,
    "login.html": LOGIN,
    "new_password.html": NEWPASS,
    "forgot.html": FORGOT,
    "courses.html": COURSES,
    "course.html": COURSE,
    "admin.html": ADMIN,
    "admin_teachers.html": ADMIN_TEACHERS,
    "admin_class.html": ADMIN_CLASS,
    "teacher.html": TEACHER,
    "teacher_course.html": TEACHER_COURSE,
    "edit.html": EDIT,
    "results.html": RESULTS,
}
