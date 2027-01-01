// Fireworks for a high score. Plain canvas, no library.
(function () {
  const canvas = document.getElementById("sky");
  if (!canvas) return;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  const pen = canvas.getContext("2d");
  const colors = ["#38bdf8", "#ffc53d", "#33d6a6", "#5b8cff", "#b266ff", "#ff7a45"];
  let sparks = [], running = false;

  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }

  function burst() {
    const x = canvas.width * (0.12 + Math.random() * 0.76);
    const y = canvas.height * (0.12 + Math.random() * 0.45);
    const color = colors[Math.floor(Math.random() * colors.length)];
    for (let i = 0; i < 70; i++) {
      const angle = (Math.PI * 2 * i) / 70;
      const speed = 2 + Math.random() * 4;
      sparks.push({ x, y, dx: Math.cos(angle) * speed, dy: Math.sin(angle) * speed, life: 1, color });
    }
  }

  function draw() {
    pen.clearRect(0, 0, canvas.width, canvas.height);
    sparks = sparks.filter((s) => s.life > 0);
    for (const s of sparks) {
      s.x += s.dx; s.y += s.dy; s.dy += 0.06; s.dx *= 0.98; s.life -= 0.012;
      pen.globalAlpha = Math.max(0, s.life);
      pen.strokeStyle = s.color;
      pen.lineWidth = 3;
      pen.beginPath();
      pen.moveTo(s.x, s.y);
      pen.lineTo(s.x - s.dx * 2.5, s.y - s.dy * 2.5);
      pen.stroke();
    }
    if (sparks.length) requestAnimationFrame(draw);
    else running = false;
  }

  function show() {
    if (calm.matches) return;
    resize();
    for (let i = 0; i < 9; i++) {
      setTimeout(() => {
        burst();
        if (!running) { running = true; requestAnimationFrame(draw); }
      }, i * 380);
    }
  }

  window.addEventListener("resize", resize);
  const again = document.getElementById("again");
  if (again) again.addEventListener("click", show);
  if (canvas.dataset.auto) show(); // by itself only the first time the result is opened
})();
