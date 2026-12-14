// Theme switch: updates the page at once and saves the choice on the server.
// If JavaScript is unavailable the form still submits and the server applies the same change.
(function () {
  var forms = document.querySelectorAll('[data-theme-form]');
  forms.forEach(function (form) {
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var data = new FormData(form);
      var next = data.get('theme');
      fetch(form.action, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'fetch', 'Accept': 'application/json' },
        body: data
      }).then(function (response) {
        if (!response.ok) throw new Error('Theme not saved');
        return response.json();
      }).then(function (result) {
        var applied = result.theme || next;
        document.documentElement.classList.add('theme-switching');
        document.documentElement.setAttribute('data-theme', applied);
        setTimeout(function () { document.documentElement.classList.remove('theme-switching'); }, 300);
        var dark = applied === 'dark';
        form.querySelectorAll('[data-theme-toggle]').forEach(function (button) {
          button.setAttribute('aria-pressed', String(dark));
          button.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
          button.setAttribute('title', dark ? 'Light mode' : 'Dark mode');
        });
        form.querySelector('input[name="theme"]').value = dark ? 'light' : 'dark';
      }).catch(function () {
        form.submit();
      });
    });
  });
})();
