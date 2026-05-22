(function () {
    const metrics = window.STUDENT_ANALYTICS || { exam_series: [], severity_counts: {} };
    const rootStyles = getComputedStyle(document.documentElement);
    const themeText = rootStyles.getPropertyValue("--text").trim() || "#f4f7fb";
    const themeMuted = rootStyles.getPropertyValue("--muted").trim() || "#9aa7bd";

    function renderStudentScoreChart() {
        const canvas = document.getElementById("studentScoreChart");
        if (!canvas || !window.Chart) {
            return;
        }
        const labels = metrics.exam_series.map((row) => (row.started_at || "").slice(5, 16));
        new Chart(canvas, {
            type: "line",
            data: {
                labels,
                datasets: [
                    {
                        label: "Score",
                        data: metrics.exam_series.map((row) => row.score_percent || 0),
                        borderColor: "#3dd6c6",
                        backgroundColor: "rgba(61,214,198,0.18)",
                        tension: 0.32,
                        fill: true,
                        pointRadius: 4,
                    },
                    {
                        label: "Risk",
                        data: metrics.exam_series.map((row) => row.cheating_score || 0),
                        borderColor: "#ff5c7a",
                        backgroundColor: "rgba(255,92,122,0.14)",
                        tension: 0.32,
                        fill: true,
                        pointRadius: 4,
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { labels: { color: themeText } },
                    tooltip: { mode: "index", intersect: false }
                },
                scales: {
                    x: { ticks: { color: themeMuted }, grid: { color: "rgba(255,255,255,0.06)" } },
                    y: { ticks: { color: themeMuted }, grid: { color: "rgba(255,255,255,0.06)" }, suggestedMax: 100 }
                }
            }
        });
    }

    function renderStudentSeverityChart() {
        const canvas = document.getElementById("studentSeverityChart");
        if (!canvas || !window.Chart) {
            return;
        }
        const labels = Object.keys(metrics.severity_counts || {});
        const data = labels.map((key) => metrics.severity_counts[key] || 0);
        new Chart(canvas, {
            type: "doughnut",
            data: {
                labels,
                datasets: [{
                    data,
                    backgroundColor: ["#62a8ff", "#f7c948", "#ff5c7a", "#52d273", "#a48cff"],
                    borderColor: "rgba(255,255,255,0.12)",
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        labels: { color: themeText },
                        position: "bottom"
                    }
                }
            }
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        renderStudentScoreChart();
        renderStudentSeverityChart();
    });
})();
