/* Chart.js rendering for the dashboard and progress report pages. */
(function () {
  "use strict";

  var PALETTE = {
    blue: "#0b4f9c",
    blueLight: "#1262c0",
    orange: "#f28c28",
    green: "#15803d",
    red: "#b91c1c",
    grey: "#cbd5e1"
  };

  function readJson(id) {
    var element = document.getElementById(id);
    if (!element) {
      return null;
    }
    try {
      return JSON.parse(element.textContent);
    } catch (error) {
      console.error("Could not parse chart data for " + id, error);
      return null;
    }
  }

  function render(canvasId, config) {
    var canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") {
      return;
    }
    new Chart(canvas, config);
  }

  var baseOptions = {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 600 },
    plugins: {
      legend: { position: "bottom", labels: { usePointStyle: true, padding: 16 } }
    }
  };

  // Dashboard: skill status doughnut
  var dashboardData = readJson("dashboard-chart-data");
  if (dashboardData) {
    render("dashboard-chart", {
      type: "doughnut",
      data: {
        labels: dashboardData.labels,
        datasets: [{
          data: dashboardData.values,
          backgroundColor: [PALETTE.grey, PALETTE.orange, PALETTE.blue],
          borderWidth: 0
        }]
      },
      options: Object.assign({}, baseOptions, { cutout: "65%" })
    });
  }

  // Progress report: per-skill bars and task breakdown doughnut
  var progressData = readJson("progress-chart-data");
  if (progressData) {
    render("skills-chart", {
      type: "bar",
      data: {
        labels: progressData.skills.labels,
        datasets: [{
          label: "Progress (%)",
          data: progressData.skills.values,
          backgroundColor: PALETTE.blueLight,
          borderRadius: 8,
          maxBarThickness: 36
        }]
      },
      options: Object.assign({}, baseOptions, {
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, max: 100, ticks: { callback: function (value) { return value + "%"; } } }
        }
      })
    });

    render("tasks-chart", {
      type: "doughnut",
      data: {
        labels: progressData.tasks.labels,
        datasets: [{
          data: progressData.tasks.values,
          backgroundColor: [PALETTE.green, PALETTE.blueLight, PALETTE.red],
          borderWidth: 0
        }]
      },
      options: Object.assign({}, baseOptions, { cutout: "60%" })
    });
  }
})();
