// Historical theory-ratio chart. Data comes from the server as JSON and is drawn read-only.
(function () {
  var canvas = document.getElementById('skill-trend');
  var dataEl = document.getElementById('skill-series');
  if (!canvas || !dataEl || typeof Chart === 'undefined') return;
  var series = JSON.parse(dataEl.textContent);
  var palette = ['#0c1d3d', '#4f46e5', '#7c83a6', '#a5b4fc', '#5b6680'];
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var styles = getComputedStyle(document.documentElement);
  var text = styles.getPropertyValue('--muted').trim() || '#5b6680';
  var grid = styles.getPropertyValue('--line').trim() || '#e4e8f2';
  var datasets = Object.keys(series).map(function (name, i) {
    return {
      label: name,
      data: series[name].map(function (p) { return { x: p.x, y: Math.round(p.y * 10) / 10 }; }),
      borderColor: palette[i % palette.length],
      backgroundColor: palette[i % palette.length],
      tension: 0.25, pointRadius: 3, borderWidth: 2
    };
  });
  new Chart(canvas, {
    type: 'line',
    data: { datasets: datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      animation: reduce ? false : { duration: 900 },
      parsing: { xAxisKey: 'x', yAxisKey: 'y' },
      scales: {
        x: { type: 'category', ticks: { color: text }, grid: { color: grid } },
        y: { min: 0, max: 100, ticks: { color: text, callback: function (v) { return v + '%'; } }, grid: { color: grid } }
      },
      plugins: { legend: { labels: { color: text, boxWidth: 12 } } }
    }
  });
})();
