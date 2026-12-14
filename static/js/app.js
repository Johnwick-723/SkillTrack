// Shell behaviour: mobile navigation drawer. Keyboard-accessible: Escape closes it.
// Navigation is instant. No page, route or sidebar animation runs here.
(function () {
  var body = document.body;
  var toggle = document.querySelector('[data-nav-toggle]');
  var scrim = document.querySelector('[data-nav-close]');
  if (!toggle) return;

  function setOpen(open) {
    body.classList.toggle('is-nav-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    var app = document.getElementById('app');
    if (app) app.classList.toggle('is-nav-open', open);
  }

  toggle.addEventListener('click', function () {
    var app = document.getElementById('app');
    setOpen(!(app && app.classList.contains('is-nav-open')));
  });
  if (scrim) scrim.addEventListener('click', function () { setOpen(false); });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') setOpen(false);
  });
})();

// Progress charts only. Runs solely inside [data-chart-scope], which exists on the Progress page.
(function () {
  var scope = document.querySelector('[data-chart-scope]');
  if (!scope) return;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce) return; // values are already in place; nothing to animate
  requestAnimationFrame(function () {
    scope.querySelectorAll('[data-animate-to]').forEach(function (bar) {
      bar.style.setProperty('--value', bar.getAttribute('data-animate-to') + '%');
    });
    scope.querySelectorAll('[data-draw]').forEach(function (chart) {
      chart.classList.add('is-drawn');
    });
  });
})();
