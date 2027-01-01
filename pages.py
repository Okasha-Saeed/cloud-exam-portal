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
    {% block status %}{% endblock %}
  </header>
  <main>{% block main %}{% endblock %}</main>
  <footer>Cloud Computing semester project. Built with Flask, hosted on Render.</footer>
</body>
</html>"""

HOME = """{% extends "base.html" %}
{% block main %}
<section class="hero">
  <div>
    <h1>Take your cloud computing quiz online</h1>
    <p class="lead">{{ total }} questions, {{ minutes }} minutes. Your marks appear as soon as you submit.</p>
    <form action="/start" method="post" class="start">
      <label for="name">Your name</label>
      <div class="row">
        <input id="name" name="name" maxlength="60" required autocomplete="name">
        <button>Start quiz</button>
      </div>
    </form>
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

EXAM = """{% extends "base.html" %}
{% block title %}Quiz in progress | Cloud Exam Portal{% endblock %}
{% block status %}<div class="status"><span id="done">0</span> of {{ questions|length }} answered <strong id="timer" role="timer">--:--</strong></div>{% endblock %}
{% block main %}
<h1 class="small">Good luck, {{ name }}</h1>
<form id="quiz" action="/submit" method="post">
  {% for item in questions %}
  {% set n = loop.index0 %}
  <fieldset>
    <legend><b>{{ loop.index }}.</b> {{ item.q }}</legend>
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
    document.getElementById("done").textContent = form.querySelectorAll("input:checked").length;
  }
  form.addEventListener("change", count);
  count();
</script>
{% endblock %}"""

RESULT = """{% extends "base.html" %}
{% block title %}Your result | Cloud Exam Portal{% endblock %}
{% block main %}
<section class="score">
  <div class="ring" style="--p: {{ percent }}"><span>{{ score }}/{{ total }}</span></div>
  <div>
    <h1>{{ name }}, you scored {{ percent }}%</h1>
    <p class="lead">{% if late %}Time was over before the quiz arrived, so no answers were counted.{% elif percent >= 50 %}You passed. Check the review below.{% else %}Below 50%. Read the review and try again.{% endif %}</p>
    <a class="button" href="/">Take the quiz again</a>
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
{% endblock %}"""

PAGES = {"base.html": BASE, "home.html": HOME, "exam.html": EXAM, "result.html": RESULT}
