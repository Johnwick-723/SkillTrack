// Answer counter for the assessment form. Display only: grading happens on the server.
(function () {
  var form = document.getElementById('assessment-form');
  var counter = document.getElementById('answered-count');
  var bar = document.getElementById('answer-progress');
  if (!form || !counter || !bar) return;

  var groups = {};
  form.querySelectorAll('input[type="radio"]').forEach(function (input) {
    groups[input.name] = true;
  });
  var total = Object.keys(groups).length;

  function update() {
    var answered = 0;
    Object.keys(groups).forEach(function (name) {
      if (form.querySelector('input[name="' + name + '"]:checked')) answered += 1;
    });
    counter.textContent = answered;
    bar.style.setProperty('--value', total ? Math.round(100 * answered / total) + '%' : '0%');
  }

  form.addEventListener('change', update);
  update();
})();
