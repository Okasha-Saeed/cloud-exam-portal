"""HTML pages, kept as Jinja templates."""

BASE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}Cloud Exam Portal{% endblock %}</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&display=swap">
  <link rel="stylesheet" href="/style.css">
</head>
<body>
  <header class="bar">
    <a class="brand" href="/"><img src="/favicon.svg" alt="" width="30" height="30">Cloud Exam Portal</a>
    {% block status %}{% if g.user %}
    <form action="/logout" method="post" class="who">
      <input type="hidden" name="csrf" value="{{ csrf_token() }}">
      <span>{{ g.user.name }} ({{ g.user.role }})</span><button class="ghost">Log out</button>
    </form>{% endif %}{% endblock %}
  </header>
  <main>
    {% for message in get_flashed_messages() %}<p class="notice" role="status">{{ message }}</p>{% endfor %}
    {% block main %}{% endblock %}
  </main>
  <footer>Cloud Computing semester project. Built with Flask, hosted on Vercel.</footer>
</body>
</html>"""

HOME = """{% extends "base.html" %}
{% block main %}
<section class="hero">
  <div>
    <h1>Take your cloud computing quiz online</h1>
    <p class="lead">Timed quizzes with marks as soon as you submit. Teachers upload quizzes and see every result.</p>
    <div class="row"><a class="button" href="/login">Log in</a><a class="button outline" href="/register">Create account</a></div>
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

LOGIN = """{% extends "base.html" %}
{% block title %}Log in | Cloud Exam Portal{% endblock %}
{% block main %}
<form method="post" class="panel narrow">
  <h1 class="small">Log in</h1>
  <input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <label>Username <input name="username" required autocomplete="username"></label>
  <label>Password <input type="password" name="password" required autocomplete="current-password"></label>
  <button>Log in</button>
  <p>New here? <a href="/register">Create an account</a></p>
</form>
{% endblock %}"""

REGISTER = """{% extends "base.html" %}
{% block title %}Create account | Cloud Exam Portal{% endblock %}
{% block main %}
<form method="post" class="panel narrow">
  <h1 class="small">Create account</h1>
  <input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <label>Your name <input name="name" maxlength="60" required autocomplete="name"></label>
  <label>Username <input name="username" maxlength="30" required autocomplete="username"></label>
  <label>Password (8 characters or more) <input type="password" name="password" minlength="8" required autocomplete="new-password"></label>
  <label>Teacher code (students leave this empty) <input type="password" name="code" autocomplete="off"></label>
  <button>Create account</button>
  <p>Already registered? <a href="/login">Log in</a></p>
</form>
{% endblock %}"""

QUIZZES = """{% extends "base.html" %}
{% block title %}Quizzes | Cloud Exam Portal{% endblock %}
{% block main %}
<section class="welcome">
  <h1>Hello {{ g.user.name }}, ready to shine?</h1>
  <p>Score 80% or more and watch the fireworks.</p>
</section>
<h2 class="gap">Quizzes</h2>
{% for quiz in quizzes %}
<form method="post" action="/quiz/{{ quiz.id }}/start" class="panel item">
  <input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <div><h2>{{ quiz.title }}</h2><p>{{ quiz.total }} questions, {{ quiz.minutes }} minutes</p></div>
  <button>Start quiz</button>
</form>
{% else %}<p>No quiz is ready yet. Ask your teacher to upload one.</p>{% endfor %}
{% if history %}
<h2 class="gap">Your results</h2>
<div class="scroll"><table>
  <tr><th>Quiz</th><th>Marks</th><th></th></tr>
  {% for a in history %}<tr><td>{{ a.title }}</td><td>{{ a.score }}/{{ a.total }}</td><td><a href="/result/{{ a.id }}">Review</a></td></tr>{% endfor %}
</table></div>
{% endif %}
{% endblock %}"""

EXAM = """{% extends "base.html" %}
{% block title %}Quiz in progress | Cloud Exam Portal{% endblock %}
{% block status %}<div class="status"><span id="done">0</span> of {{ questions|length }} answered <strong id="timer" role="timer">--:--</strong></div><div class="progress" aria-hidden="true"><i id="bar"></i></div>{% endblock %}
{% block main %}
<h1 class="small">{{ quiz.title }}</h1>
<form id="quiz" method="post">
  <input type="hidden" name="csrf" value="{{ csrf_token() }}">
  {% for item in questions %}
  {% set n = item.id %}
  <fieldset>
    <legend><b>{{ loop.index }}.</b> {{ item.text }}</legend>
    {% for option in item.options %}
    <label class="option">
      <input type="radio" name="q{{ n }}" value="{{ loop.index0 }}">
      <span class="dot">{{ "ABCD"[loop.index0] }}</span><span>{{ option }}</span>
    </label>
    {% endfor %}
  </fieldset>
  {% endfor %}
  <button>Submit quiz</button>
</form>
<script>
  const form = document.getElementById("quiz");
  const timer = document.getElementById("timer");
  const end = Date.now() + {{ left }} * 1000;
  function tick() {
    const left = Math.max(0, Math.round((end - Date.now()) / 1000));
    timer.textContent = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
    timer.classList.toggle("low", left <= 60);
    if (left === 0) { clearInterval(clock); form.submit(); }
  }
  const clock = setInterval(tick, 500);
  tick();
  function count() {
    const done = form.querySelectorAll("input:checked").length;
    document.getElementById("done").textContent = done;
    document.getElementById("bar").style.width = done * 100 / {{ questions|length }} + "%";
  }
  form.addEventListener("change", count);
  count();
</script>
{% endblock %}"""

RESULT = """{% extends "base.html" %}
{% block title %}Result | Cloud Exam Portal{% endblock %}
{% block main %}
{% if party %}<canvas id="sky" aria-hidden="true"></canvas>{% endif %}
<section class="stage {{ 'party' if percent >= 80 else 'pass' if percent >= 50 else 'try' }}">
  <div class="ring" style="--p: {{ percent }}"><span>{{ a.score }}/{{ a.total }}</span></div>
  <div>
    <p class="badge">{{ badge }}</p>
    <h1>{{ a.name }} scored {{ percent }}%</h1>
    {% if mine %}<p class="cheer">{{ message }}</p>{% endif %}
    <p>{{ a.title }}. Time taken {{ took|clock }}.{% if late %} Time was over before the quiz arrived, so no answers were counted.{% endif %}</p>
    <div class="row">
      <a class="button light" href="{{ '/teacher/quiz/%d/results' % a.quiz_id if g.user.role == 'teacher' else '/quizzes' }}">Back</a>
      {% if party %}<button type="button" class="light" id="again">Celebrate again</button>{% endif %}
    </div>
  </div>
</section>
{% for row in review %}
<article class="review {{ 'right' if row.correct else 'wrong' }}">
  <h2>{{ loop.index }}. {{ row.q }}</h2>
  <p><b>{{ "Correct" if row.correct else "Incorrect" }}.</b>
     Your answer: {{ row.options[row.chosen] if row.chosen is not none else "not answered" }}</p>
  {% if not row.correct %}<p>Right answer: {{ row.options[row.answer] }}</p>{% endif %}
</article>
{% endfor %}
{% if party %}<script src="/fireworks.js"></script>{% endif %}
{% endblock %}"""

TEACHER = """{% extends "base.html" %}
{% block title %}Teacher dashboard | Cloud Exam Portal{% endblock %}
{% block main %}
<h1 class="small">Teacher dashboard</h1>
<form method="post" class="panel">
  <h2>New quiz</h2>
  <input type="hidden" name="csrf" value="{{ csrf_token() }}">
  <div class="row">
    <input name="title" maxlength="80" required placeholder="Quiz title" aria-label="Quiz title">
    <input type="number" name="minutes" min="1" max="180" value="5" aria-label="Minutes" class="short">
    <button>Create quiz</button>
  </div>
</form>
{% for quiz in quizzes %}
<div class="panel item">
  <div><h2>{{ quiz.title }}</h2><p>{{ quiz.total }} questions, {{ quiz.minutes }} minutes, taken {{ quiz.taken }} time{{ "" if quiz.taken == 1 else "s" }}</p></div>
  <div class="row"><a class="button outline" href="/teacher/quiz/{{ quiz.id }}">Edit or upload</a><a class="button" href="/teacher/quiz/{{ quiz.id }}/results">Results</a></div>
</div>
{% endfor %}
{% endblock %}"""

EDIT = """{% extends "base.html" %}
{% block title %}Edit quiz | Cloud Exam Portal{% endblock %}
{% block main %}
<p><a href="/teacher">Back to dashboard</a></p>
<h1 class="small">{{ quiz.title }}</h1>
<form method="post" enctype="multipart/form-data" class="panel">
  <h2>Upload questions from a CSV file</h2>
  <p>Columns: question, A, B, C, D, correct letter. <a href="/sample.csv">Download a sample file</a></p>
  <input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="upload">
  <div class="row"><input type="file" name="file" accept=".csv" required aria-label="CSV file"><button>Upload</button></div>
</form>
<form method="post" class="panel">
  <h2>Add one question</h2>
  <input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="add">
  <label>Question <input name="text" required></label>
  {% for i in range(4) %}<label>Option {{ "ABCD"[i] }} <input name="o{{ i }}" required></label>{% endfor %}
  <label>Correct answer <select name="answer">{% for i in range(4) %}<option value="{{ i }}">{{ "ABCD"[i] }}</option>{% endfor %}</select></label>
  <button>Add question</button>
</form>
<form method="post" class="panel">
  <h2>Time limit</h2>
  <input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="time">
  <div class="row"><input type="number" name="minutes" min="1" max="180" value="{{ quiz.minutes }}" aria-label="Minutes" class="short"><button>Save time</button></div>
</form>
<h2 class="gap">{{ questions|length }} questions</h2>
{% for item in questions %}
<form method="post" class="panel item">
  <input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="remove"><input type="hidden" name="question" value="{{ item.id }}">
  <div><b>{{ loop.index }}. {{ item.text }}</b><p>Correct: {{ item.options[item.answer] }}</p></div>
  <button class="outline">Remove</button>
</form>
{% endfor %}
<form method="post" class="gap" onsubmit="return confirm('Delete this quiz and all of its results?')">
  <input type="hidden" name="csrf" value="{{ csrf_token() }}"><input type="hidden" name="action" value="delete_quiz">
  <button class="outline">Delete this quiz</button>
</form>
{% endblock %}"""

RESULTS = """{% extends "base.html" %}
{% block title %}Results | Cloud Exam Portal{% endblock %}
{% block main %}
<p><a href="/teacher">Back to dashboard</a></p>
<h1 class="small">{{ quiz.title }}: results</h1>
{% if not count %}<p>No student has finished this quiz yet.</p>{% else %}
<p class="lead">{{ count }} attempt{{ "" if count == 1 else "s" }}. Average marks {{ average }}%. Average time {{ average_time|clock }}.</p>
<section class="panel">
  <h2>How marks are spread</h2>
  {% for label, n in bands %}<div class="graph"><span>{{ label }}</span><div><i style="width: {{ n * 100 / most }}%"></i></div><b>{{ n }}</b></div>{% endfor %}
</section>
<section class="panel">
  <h2>Time taken by each attempt</h2>
  {% for a in rows %}<div class="graph"><span>{{ a.name }}</span><div><i style="width: {{ [100, a.took * 100 / (quiz.minutes * 60)]|min }}%"></i></div><b>{{ a.took|clock }}</b></div>{% endfor %}
</section>
<section class="panel">
  <h2>Correct answers per question (hardest first)</h2>
  {% for q, percent in hardest %}<div class="graph"><span>{{ q }}</span><div><i style="width: {{ percent }}%"></i></div><b>{{ percent }}%</b></div>{% endfor %}
</section>
<div class="scroll"><table>
  <tr><th>Student</th><th>Username</th><th>Marks</th><th>Time</th><th></th></tr>
  {% for a in rows %}<tr><td>{{ a.name }}</td><td>{{ a.username }}</td><td>{{ a.score }}/{{ a.total }}</td><td>{{ a.took|clock }}</td><td><a href="/result/{{ a.id }}">Review</a></td></tr>{% endfor %}
</table></div>
{% endif %}
{% endblock %}"""

PAGES = {"base.html": BASE, "home.html": HOME, "login.html": LOGIN, "register.html": REGISTER,
         "quizzes.html": QUIZZES, "exam.html": EXAM, "result.html": RESULT,
         "teacher.html": TEACHER, "edit.html": EDIT, "results.html": RESULTS}
