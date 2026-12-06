"use strict";
// Gráfico de tendencia en Métricas (Chart.js, copiado en static/vendor/chartjs).
document.addEventListener("DOMContentLoaded", () => {
    const lienzo = document.getElementById("grafico-tendencia");
    const fuente = document.getElementById("datos-tendencia");
    if (!lienzo || !fuente || !window.Chart) return;
    const datos = JSON.parse(fuente.textContent);
    const quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Paleta por tema (js/tema.js). Oscuro: la validada sobre el fondo oscuro (daltonismo y
    // contraste), morado del tema + ámbar. Claro: los mismos tonos, más profundos sobre papel.
    const PALETAS = {
        oscuro: { tinta: "#a29cb0", rejilla: "rgba(255, 255, 255, .07)", morado: "#8b5cf6", moradoHover: "#7c3aed",
                  ambar: "#b07a2e", fondoPunto: "#16131e", tooltip: "#241f30", bordeTooltip: "#3a3350" },
        claro: { tinta: "#5f5a68", rejilla: "rgba(41, 38, 49, .10)", morado: "#6d3fd0", moradoHover: "#4d306f",
                 ambar: "#9a6620", fondoPunto: "#fffefa", tooltip: "#292631", bordeTooltip: "#292631" },
    };
    const temaActual = () => (window.MTFlowTema && window.MTFlowTema.actual() === "claro" ? "claro" : "oscuro");
    const p = PALETAS[temaActual()];
    const tinta = p.tinta, rejilla = p.rejilla, MORADO = p.morado, AMBAR = p.ambar;
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = tinta;
    const grafico = new Chart(lienzo, {
        data: {
            labels: datos.etiquetas,
            datasets: [
                { type: "bar", label: "Recibidas", data: datos.recibidas, backgroundColor: MORADO, hoverBackgroundColor: p.moradoHover,
                  borderRadius: { topLeft: 4, topRight: 4 }, borderSkipped: "bottom", maxBarThickness: 26, order: 2 },
                { type: "line", label: "Terminados", data: datos.terminados, borderColor: AMBAR, backgroundColor: AMBAR,
                  borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, pointBackgroundColor: AMBAR,
                  pointBorderColor: p.fondoPunto, pointBorderWidth: 2, cubicInterpolationMode: "monotone", order: 1 },
            ],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            animation: quieto ? false : { duration: 700, easing: "easeOutCubic" },
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: { position: "top", align: "end", labels: { usePointStyle: true, boxWidth: 8, boxHeight: 8, padding: 16, sort: (a, b) => a.datasetIndex - b.datasetIndex } },
                tooltip: { backgroundColor: p.tooltip, borderColor: p.bordeTooltip, borderWidth: 1, padding: 10, cornerRadius: 8, boxPadding: 4, usePointStyle: true,
                           callbacks: { title: items => `Semana del ${items[0].label}` } },
            },
            scales: {
                x: { grid: { display: false }, border: { color: rejilla } },
                y: { beginAtZero: true, ticks: { precision: 0, maxTicksLimit: 5 }, grid: { color: rejilla }, border: { display: false } },
            },
        },
    });
    // Al cambiar de tema se repinta con la otra paleta, sin recargar la página.
    document.addEventListener("mtflow:tema", () => {
        const q = PALETAS[temaActual()];
        const [barras, linea] = grafico.data.datasets;
        barras.backgroundColor = q.morado; barras.hoverBackgroundColor = q.moradoHover;
        linea.borderColor = linea.backgroundColor = linea.pointBackgroundColor = q.ambar; linea.pointBorderColor = q.fondoPunto;
        const o = grafico.options;
        o.plugins.tooltip.backgroundColor = q.tooltip; o.plugins.tooltip.borderColor = q.bordeTooltip;
        o.scales.x.border.color = q.rejilla; o.scales.y.grid.color = q.rejilla;
        o.scales.x.ticks.color = o.scales.y.ticks.color = o.plugins.legend.labels.color = q.tinta;
        Chart.defaults.color = q.tinta;
        grafico.update("none");
    });
});
