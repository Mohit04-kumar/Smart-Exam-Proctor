(function () {
    const metrics = window.DASHBOARD_METRICS || { severity: [], scores: [], events: [] };
    const rootStyles = getComputedStyle(document.documentElement);
    const themeText = rootStyles.getPropertyValue("--text").trim() || "#f5f8fc";
    const themeMuted = rootStyles.getPropertyValue("--muted").trim() || "#9ba9bd";

    function renderSeverityChart() {
        const canvas = document.getElementById("severityChart");
        if (!canvas || !window.Chart) return;
        new Chart(canvas, {
            type: "doughnut",
            data: {
                labels: metrics.severity.map((row) => row.severity || "unknown"),
                datasets: [{
                    data: metrics.severity.map((row) => row.count || 0),
                    backgroundColor: ["#69a8ff", "#f7c948", "#ff5c7a", "#52d273"],
                    borderColor: "rgba(255,255,255,0.12)",
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { labels: { color: themeText } } }
            }
        });
    }

    function renderScoreChart() {
        const canvas = document.getElementById("scoreChart");
        if (!canvas || !window.Chart) return;
        new Chart(canvas, {
            type: "line",
            data: {
                labels: metrics.scores.map((row) => (row.started_at || "").slice(5, 16)),
                datasets: [
                    {
                        label: "Score",
                        data: metrics.scores.map((row) => row.score_percent || 0),
                        borderColor: "#37d2c5",
                        backgroundColor: "rgba(55,210,197,0.18)",
                        tension: 0.35,
                        fill: true
                    },
                    {
                        label: "Risk",
                        data: metrics.scores.map((row) => row.cheating_score || 0),
                        borderColor: "#ff5c7a",
                        backgroundColor: "rgba(255,92,122,0.12)",
                        tension: 0.35,
                        fill: true
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { ticks: { color: themeMuted }, grid: { color: "rgba(255,255,255,0.06)" } },
                    y: { ticks: { color: themeMuted }, grid: { color: "rgba(255,255,255,0.06)" }, suggestedMax: 100 }
                },
                plugins: { legend: { labels: { color: themeText } } }
            }
        });
    }

    function renderEventChart() {
        const canvas = document.getElementById("eventChart");
        if (!canvas || !window.Chart) return;
        new Chart(canvas, {
            type: "bar",
            data: {
                labels: metrics.events.map((row) => String(row.event_type || "unknown").replaceAll("_", " ")),
                datasets: [{
                    label: "Events",
                    data: metrics.events.map((row) => row.count || 0),
                    backgroundColor: "rgba(55,210,197,0.6)",
                    borderColor: "#37d2c5",
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { ticks: { color: themeMuted }, grid: { color: "rgba(255,255,255,0.05)" } },
                    y: { ticks: { color: themeMuted }, grid: { color: "rgba(255,255,255,0.05)" } }
                },
                plugins: { legend: { labels: { color: themeText } } }
            }
        });
    }

    function bindAdminFeed() {
        const button = document.getElementById("startAdminFeed");
        const image = document.getElementById("adminVideoFeed");
        if (!button || !image) return;
        button.addEventListener("click", () => {
            image.src = button.dataset.src;
            image.closest(".admin-feed").classList.add("streaming");
            button.innerHTML = '<i class="bi bi-broadcast"></i> Live';
        });
    }

    function escapeHtml(value) {
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    async function refreshLogs() {
        const list = document.getElementById("liveLogList");
        if (!list) return;
        try {
            const response = await fetch("/api/dashboard/stats");
            const payload = await response.json();
            if (!Array.isArray(payload.logs)) return;
            if (!payload.logs.length) {
                list.innerHTML = '<p class="empty-state">No warnings logged yet.</p>';
                return;
            }
            list.innerHTML = payload.logs.map((log) => `
                <div class="log-item severity-${escapeHtml(log.severity)}">
                    <div>
                        <strong>${escapeHtml(String(log.event_type).replaceAll("_", " "))}</strong>
                        <p>${escapeHtml(log.message)}</p>
                        <small>${escapeHtml(log.full_name)} - ${escapeHtml(log.timestamp)}</small>
                    </div>
                    <span>${Math.round((log.confidence || 0) * 100)}%</span>
                </div>
            `).join("");
        } catch (error) {
            console.warn("Dashboard refresh failed", error);
        }
    }

    renderSeverityChart();
    renderScoreChart();
    renderEventChart();
    bindAdminFeed();
    window.setInterval(refreshLogs, 10000);
})();
