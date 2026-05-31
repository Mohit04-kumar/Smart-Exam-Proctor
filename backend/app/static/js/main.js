(function () {
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

    window.secureFetch = function secureFetch(url, options = {}) {
        const headers = new Headers(options.headers || {});
        if (csrfToken && !headers.has("X-CSRFToken")) {
            headers.set("X-CSRFToken", csrfToken);
        }
        if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
            headers.set("Content-Type", "application/json");
        }
        return fetch(url, { ...options, headers });
    };

    window.showToast = function showToast(title, message, variant = "info") {
        const toastArea = document.getElementById("toastArea");
        if (!toastArea || !window.bootstrap) {
            return;
        }
        const iconMap = {
            success: "bi-check-circle",
            danger: "bi-exclamation-octagon",
            warning: "bi-exclamation-triangle",
            info: "bi-info-circle"
        };
        const toast = document.createElement("div");
        toast.className = "toast";
        toast.setAttribute("role", "alert");
        toast.setAttribute("aria-live", "assertive");
        toast.setAttribute("aria-atomic", "true");
        toast.innerHTML = `
            <div class="toast-header">
                <i class="bi ${iconMap[variant] || iconMap.info} me-2"></i>
                <strong class="me-auto">${escapeHtml(title)}</strong>
                <button type="button" class="btn-close btn-close-white" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
            <div class="toast-body">${escapeHtml(message)}</div>
        `;
        toastArea.appendChild(toast);
        const instance = new bootstrap.Toast(toast, { delay: 4200 });
        toast.addEventListener("hidden.bs.toast", () => toast.remove());
        instance.show();
    };

    window.postActivity = async function postActivity(activity, examId = null, metadata = {}) {
        try {
            await window.secureFetch("/api/activity", {
                method: "POST",
                body: JSON.stringify({ activity, exam_id: examId, metadata })
            });
        } catch (error) {
            console.warn("Activity logging failed", error);
        }
    };

    window.togglePasswordVisibility = function togglePasswordVisibility(inputId, eyeIconId) {
        const input = document.getElementById(inputId);
        const icon = document.getElementById(eyeIconId);
        if (!input || !icon) return;
        if (input.type === "password") {
            input.type = "text";
            icon.classList.remove("bi-eye");
            icon.classList.add("bi-eye-slash");
        } else {
            input.type = "password";
            icon.classList.remove("bi-eye-slash");
            icon.classList.add("bi-eye");
        }
    };

    window.escapeHtml = escapeHtml;

    function applyTheme(theme) {
        if (!theme) {
            return;
        }
        document.documentElement.dataset.theme = theme;
        localStorage.setItem("theme", theme);
        syncThemeFormState(theme);
    }

    function getOppositeTheme(theme) {
        return theme === "dark" ? "light" : "dark";
    }

    function syncThemeFormState(theme) {
        const nextTheme = getOppositeTheme(theme);
        const label = nextTheme === "dark" ? "Switch to Dark Mode" : "Switch to Light Mode";
        document.querySelectorAll(".theme-form").forEach((form) => {
            const themeInput = form.querySelector('input[name="theme"]');
            const button = form.querySelector(".sidebar-action");
            if (themeInput) {
                themeInput.value = nextTheme;
            }
            if (button) {
                button.innerHTML = `<i class="bi bi-circle-half"></i> ${label}`;
            }
        });
    }

    function bindThemeForms() {
        document.querySelectorAll(".theme-form").forEach((form) => {
            form.addEventListener("submit", async (event) => {
                event.preventDefault();
                const currentTheme = document.documentElement.dataset.theme || "dark";
                const requestedTheme = getOppositeTheme(currentTheme);
                const formData = new FormData(form);
                formData.set("theme", requestedTheme);
                applyTheme(requestedTheme);
                try {
                    await fetch(form.action, {
                        method: "POST",
                        body: formData,
                    });
                } catch (error) {
                    console.warn("Theme update failed", error);
                }
            });
        });
    }

    function animateProgressBars() {
        document.querySelectorAll('.progress-fill[data-progress]').forEach((bar) => {
            const value = Number(bar.dataset.progress) || 0;
            bar.style.width = `${Math.min(Math.max(value, 0), 100)}%`;
        });
    }

    function initTheme() {
        const initialTheme = document.documentElement.dataset.theme || "dark";
        const storedTheme = localStorage.getItem("theme");
        if (storedTheme && storedTheme !== initialTheme) {
            applyTheme(storedTheme);
        } else {
            syncThemeFormState(initialTheme);
        }
        bindThemeForms();
    }

    document.addEventListener('DOMContentLoaded', () => {
        animateProgressBars();
        initTheme();
    });

    function escapeHtml(value) {
        return String(value)
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;");
    }
})();
