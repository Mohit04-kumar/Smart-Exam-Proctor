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
        const rawScores = Array.isArray(metrics.scores) ? metrics.scores : [];
        const hasScores = rawScores.length > 0;
        const labels = hasScores
            ? rawScores.map((row) => (row.started_at || "").slice(5, 16))
            : ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"];
        const scoreValues = hasScores
            ? rawScores.map((row) => Math.max(8, Number(row.score_percent || 0)))
            : [65, 48, 82, 42, 70, 58, 74];
        const riskValues = hasScores
            ? rawScores.map((row) => Number(row.cheating_score || 0))
            : [18, 22, 12, 26, 15, 20, 14];

        const peakIndex = scoreValues.indexOf(Math.max(...scoreValues));
        const ctx = canvas.getContext("2d");
        const peakGradient = ctx.createLinearGradient(0, 0, 0, 220);
        peakGradient.addColorStop(0, "#6366f1");
        peakGradient.addColorStop(1, "rgba(99, 102, 241, 0.28)");
        const mutedBar = document.documentElement.dataset.theme === "dark"
            ? "rgba(148, 163, 184, 0.16)"
            : "rgba(99, 102, 241, 0.11)";

        new Chart(ctx, {
            data: {
                labels,
                datasets: [
                    {
                        type: "bar",
                        label: "Score %",
                        data: scoreValues,
                        backgroundColor: scoreValues.map((_, idx) => (idx === peakIndex ? peakGradient : mutedBar)),
                        borderRadius: 999,
                        borderSkipped: false,
                        barPercentage: 0.48,
                        categoryPercentage: 0.78,
                        order: 2
                    },
                    {
                        type: "line",
                        label: "Risk %",
                        data: riskValues,
                        borderColor: "#8b5cf6",
                        borderWidth: 2.2,
                        tension: 0.44,
                        fill: false,
                        pointRadius: riskValues.map((_, idx) => (idx === peakIndex ? 5 : 0)),
                        pointBackgroundColor: "#4f46e5",
                        pointBorderColor: "#ffffff",
                        pointBorderWidth: 2,
                        order: 1
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { ticks: { color: themeMuted, font: { weight: "700" } }, grid: { display: false }, border: { display: false } },
                    y: { display: false, suggestedMin: 0, suggestedMax: 105 }
                },
                plugins: { legend: { labels: { color: themeText, usePointStyle: true } } }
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
                    backgroundColor: "rgba(99, 102, 241, 0.72)",
                    borderRadius: 999,
                    borderSkipped: false,
                    barPercentage: 0.55
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { ticks: { color: themeMuted }, grid: { display: false }, border: { display: false } },
                    y: { ticks: { color: themeMuted }, grid: { color: "rgba(148,163,184,0.10)" }, border: { display: false } }
                },
                plugins: { legend: { display: false } }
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
                list.innerHTML = '<div class="gp-activity-card"><div class="gp-activity-icon gp-soft-green"><i class="bi bi-shield-check"></i></div><div><strong>All Clear</strong><small>No warnings logged yet</small></div></div>';
                return;
            }
            const tints = ["gp-soft-orange", "gp-soft-purple", "gp-soft-green", "gp-soft-indigo"];
            list.innerHTML = payload.logs.slice(0, 4).map((log, idx) => `
                <div class="gp-activity-card">
                    <div class="gp-activity-icon ${tints[idx % tints.length]}">
                        <i class="bi bi-${["high", "critical"].includes(log.severity) ? "exclamation-triangle" : "activity"}"></i>
                    </div>
                    <div style="min-width: 0; flex: 1;">
                        <strong>${escapeHtml(String(log.event_type).replaceAll("_", " "))}</strong>
                        <small>
                            ${log.user_id ? `<a class="text-primary fw-bold" href="/admin/students/${encodeURIComponent(log.user_id)}">${escapeHtml(log.full_name || "Student")}</a>` : escapeHtml(log.full_name || "Unknown User")}
                            · ${escapeHtml(log.timestamp)}
                            ${log.exam_id ? `· <a href="/report/${encodeURIComponent(log.exam_id)}">Report</a>` : ""}
                        </small>
                    </div>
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
