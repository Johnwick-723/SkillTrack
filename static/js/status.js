/*
 * System status checker.
 * Uses the browser's Fetch API to call the Django health endpoint, measures
 * the round-trip time with performance.now(), and renders the result.
 */
(function () {
  "use strict";

  var panel = document.getElementById("status-panel");
  if (!panel) {
    return;
  }

  var endpoint = panel.dataset.endpoint;
  var button = document.getElementById("check-status-btn");
  var connection = document.getElementById("status-connection");
  var httpStatus = document.getElementById("status-http");
  var timing = document.getElementById("status-time");
  var database = document.getElementById("status-db");
  var body = document.getElementById("status-body");
  var history = document.getElementById("status-history");
  var historyItems = [];

  function setPill(text, modifier) {
    connection.textContent = text;
    connection.className = "status-pill " + modifier;
  }

  function addHistory(label, ok, ms) {
    historyItems.unshift({ label: label, ok: ok, ms: ms, at: new Date() });
    historyItems = historyItems.slice(0, 5);

    history.innerHTML = "";
    historyItems.forEach(function (item) {
      var li = document.createElement("li");
      li.className = "list-item";

      var left = document.createElement("div");
      var title = document.createElement("strong");
      title.textContent = item.label;
      var when = document.createElement("small");
      when.textContent = item.at.toLocaleTimeString();
      left.appendChild(title);
      left.appendChild(when);

      var right = document.createElement("span");
      right.className = "badge " + (item.ok ? "badge-success" : "badge-danger");
      right.textContent = (item.ok ? "OK" : "Failed") + " · " + item.ms + " ms";

      li.appendChild(left);
      li.appendChild(right);
      history.appendChild(li);
    });
  }

  function checkStatus() {
    setPill("Checking…", "status-idle");
    button.disabled = true;
    var started = performance.now();

    fetch(endpoint, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      credentials: "same-origin"
    })
      .then(function (response) {
        var elapsed = Math.round(performance.now() - started);
        return response.json().catch(function () { return null; }).then(function (data) {
          return { response: response, data: data, elapsed: elapsed };
        });
      })
      .then(function (result) {
        var response = result.response;
        var data = result.data;
        var ok = response.ok && data && data.status === "ok";

        setPill(ok ? "Connected" : "Problem detected", ok ? "status-ok" : "status-error");
        httpStatus.textContent = response.status + " " + response.statusText;
        timing.textContent = result.elapsed + " ms";
        database.textContent = data && data.database ? data.database : "unknown";
        body.textContent = data ? JSON.stringify(data, null, 2) : "Response was not valid JSON.";
        addHistory("GET " + endpoint, ok, result.elapsed);
      })
      .catch(function (error) {
        var elapsed = Math.round(performance.now() - started);
        setPill("Unreachable", "status-error");
        httpStatus.textContent = "No response";
        timing.textContent = elapsed + " ms";
        database.textContent = "unknown";
        body.textContent = "Network error: " + error.message;
        addHistory("GET " + endpoint, false, elapsed);
      })
      .finally(function () {
        button.disabled = false;
      });
  }

  button.addEventListener("click", checkStatus);
  checkStatus();
})();
