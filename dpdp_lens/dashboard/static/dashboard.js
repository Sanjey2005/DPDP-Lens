// Draws each <canvas data-chart='{"labels": [...], "values": [...], "label": "..."}'> as a
// bar chart. Loaded as a file (the pages allow no inline script). The numbers are also
// in the tables beside each chart, which are the accessible version.
"use strict";
document.addEventListener("DOMContentLoaded", function () {
  if (typeof Chart === "undefined") return;
  document.querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
    var spec = JSON.parse(canvas.getAttribute("data-chart"));
    new Chart(canvas, {
      type: "bar",
      data: {
        labels: spec.labels,
        datasets: [{ label: spec.label, data: spec.values, backgroundColor: "#3b6ea8" }],
      },
      options: {
        animation: false,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: spec.label } } },
      },
    });
  });
});
