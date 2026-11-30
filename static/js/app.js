/* Shared UI behaviour: mobile sidebar toggle and dismissible flash messages. */
(function () {
  "use strict";

  var toggle = document.getElementById("menu-toggle");
  var sidebar = document.getElementById("sidebar");

  if (toggle && sidebar) {
    toggle.addEventListener("click", function () {
      var isOpen = sidebar.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(isOpen));
    });
  }

  document.addEventListener("click", function (event) {
    var closeButton = event.target.closest(".alert-close");
    if (closeButton) {
      closeButton.closest(".alert").remove();
    }
  });
})();
