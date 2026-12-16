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
                button.innerHTML = `<i class="bi bi-circle-half"></i> <span class="theme-toggle-label">${label}</span>`;
                button.setAttribute("aria-label", label);
                button.setAttribute("title", label);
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
                const actionUrl = form.getAttribute("action");
                if (!actionUrl) return;
                try {
                    await fetch(actionUrl, {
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

    function animateStatCounters() {
        const stats = document.querySelectorAll(".stat-number[data-count]");
        if (!stats.length) return;
        const runCounter = (target) => {
            if (target.dataset.animated === "true") return;
            target.dataset.animated = "true";
            const countTo = parseInt(target.getAttribute("data-count") || "0", 10);
            if (!countTo || countTo <= 0) {
                target.textContent = "0";
                return;
            }
            const suffix = countTo === 100 ? "%" : "";
            let current = 0;
            const step = Math.max(1, Math.ceil(countTo / 30));
            const stepTime = Math.max(Math.floor(1000 / Math.ceil(countTo / step)), 20);
            const timer = window.setInterval(() => {
                current += step;
                if (current >= countTo) {
                    target.textContent = `${countTo}${suffix}`;
                    window.clearInterval(timer);
                } else {
                    target.textContent = String(current);
                }
            }, stepTime);
        };
        if (!("IntersectionObserver" in window)) {
            stats.forEach(runCounter);
            return;
        }
        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    runCounter(entry.target);
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.1 });
        stats.forEach((stat) => observer.observe(stat));
    }

    function initAutoHideSidebar() {
        const layout = document.querySelector(".dashboard-layout");
        const sidebar = layout?.querySelector(":scope > .sidebar");
        if (!layout || !sidebar) return;

        layout.classList.add("has-autohide-sidebar");

        let handle = layout.querySelector(":scope > .sidebar-edge-handle");
        if (!handle) {
            handle = document.createElement("button");
            handle.type = "button";
            handle.className = "sidebar-edge-handle";
            handle.setAttribute("aria-label", "Toggle navigation sidebar");
            handle.setAttribute("aria-expanded", "false");
            handle.innerHTML = '<i class="bi bi-chevron-right" aria-hidden="true"></i><span>Menu</span>';
            layout.prepend(handle);
        }

        let hideTimer = null;
        const desktopMq = window.matchMedia("(min-width: 961px)");
        const pointerFineMq = window.matchMedia("(hover: hover) and (pointer: fine)");

        const openSidebar = () => {
            window.clearTimeout(hideTimer);
            hideTimer = null;
            if (!layout.classList.contains("sidebar-open")) {
                layout.classList.add("sidebar-open");
                handle.setAttribute("aria-expanded", "true");
            }
        };

        const scheduleHide = (delay = 140) => {
            window.clearTimeout(hideTimer);
            hideTimer = window.setTimeout(() => {
                if (sidebar.contains(document.activeElement) && document.activeElement !== document.body) {
                    return;
                }
                layout.classList.remove("sidebar-open");
                handle.setAttribute("aria-expanded", "false");
            }, delay);
        };

        handle.addEventListener("click", () => {
            if (layout.classList.contains("sidebar-open")) {
                layout.classList.remove("sidebar-open");
                handle.setAttribute("aria-expanded", "false");
            } else {
                openSidebar();
            }
        });

        handle.addEventListener("mouseenter", () => {
            if (desktopMq.matches && pointerFineMq.matches) openSidebar();
        });

        sidebar.addEventListener("mouseenter", () => {
            if (desktopMq.matches && pointerFineMq.matches) openSidebar();
        });

        sidebar.addEventListener("mouseleave", (event) => {
            if (!desktopMq.matches || !pointerFineMq.matches) return;
            if (event.clientX <= 22) return;
            scheduleHide(150);
        });

        document.addEventListener("mousemove", (event) => {
            if (!desktopMq.matches || !pointerFineMq.matches) return;
            if (event.clientX <= 22) {
                openSidebar();
                return;
            }
            if (!layout.classList.contains("sidebar-open")) return;
            const rect = sidebar.getBoundingClientRect();
            const insideSidebar =
                event.clientX >= rect.left - 8 &&
                event.clientX <= rect.right + 28 &&
                event.clientY >= rect.top - 12 &&
                event.clientY <= rect.bottom + 12;
            if (!insideSidebar && !hideTimer) {
                scheduleHide(140);
            } else if (insideSidebar && hideTimer) {
                window.clearTimeout(hideTimer);
                hideTimer = null;
            }
        });

        document.addEventListener("mouseleave", () => {
            if (desktopMq.matches && pointerFineMq.matches) {
                scheduleHide(120);
            }
        });

        sidebar.addEventListener("focusin", openSidebar);
        sidebar.addEventListener("focusout", () => {
            if (desktopMq.matches) scheduleHide(160);
        });

        document.addEventListener("click", (event) => {
            if (!layout.classList.contains("sidebar-open")) return;
            if (sidebar.contains(event.target) || handle.contains(event.target)) return;
            layout.classList.remove("sidebar-open");
            handle.setAttribute("aria-expanded", "false");
        });

        sidebar.querySelectorAll("a").forEach((link) => {
            link.addEventListener("click", () => {
                if (!desktopMq.matches) {
                    layout.classList.remove("sidebar-open");
                    handle.setAttribute("aria-expanded", "false");
                }
            });
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && layout.classList.contains("sidebar-open")) {
                layout.classList.remove("sidebar-open");
                handle.setAttribute("aria-expanded", "false");
            }
        });
    }

    function animateDashboardMetrics() {
        const counters = document.querySelectorAll(".metric-count[data-target]");
        if (!counters.length) return;
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        counters.forEach((el) => {
            const target = parseFloat(el.dataset.target || "0");
            const decimals = parseInt(el.dataset.decimals || "0", 10);
            const suffix = el.dataset.suffix || "";
            if (reduceMotion || Number.isNaN(target)) {
                el.textContent = `${target.toFixed(decimals)}${suffix}`;
                return;
            }
            const duration = 560;
            const start = performance.now();
            const tick = (now) => {
                const progress = Math.min(1, (now - start) / duration);
                const eased = 1 - Math.pow(1 - progress, 3);
                const value = target * eased;
                el.textContent = `${value.toFixed(decimals)}${suffix}`;
                if (progress < 1) {
                    window.requestAnimationFrame(tick);
                } else {
                    el.textContent = `${target.toFixed(decimals)}${suffix}`;
                }
            };
            window.requestAnimationFrame(tick);
        });
    }

    function initLandingScrollEffects() {
        const nav = document.getElementById("landingNav") || document.querySelector(".landing-nav");
        if (nav) {
            const syncNav = () => {
                nav.classList.toggle("is-scrolled", window.scrollY > 24);
            };
            syncNav();
            window.addEventListener("scroll", syncNav, { passive: true });
        }

        const revealNodes = document.querySelectorAll(".reveal-item");
        if (!revealNodes.length) return;
        if (!("IntersectionObserver" in window)) {
            revealNodes.forEach((node) => node.classList.add("is-visible"));
            return;
        }
        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-visible");
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08, rootMargin: "0px 0px -30px 0px" });
        revealNodes.forEach((node) => observer.observe(node));
    }

    function initHeroPreviewTilt() {
        const stages = new Set([
            ...document.querySelectorAll("[data-tilt-stage]"),
            ...document.querySelectorAll("#heroPreviewStage"),
        ]);
        if (!stages.size) return;
        const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (!finePointer || reduceMotion) return;

        stages.forEach((stage) => {
            const card = stage.querySelector("[data-tilt-card]") || stage.querySelector("#heroPreviewCard");
            if (!card) return;

            const topPill = stage.querySelector(".hero-float-pill.pill-top");
            const bottomPill = stage.querySelector(".hero-float-pill.pill-bottom");
            const sheen = card.querySelector(".preview-sheen");

            let targetRx = 0;
            let targetRy = 0;
            let currentRx = 0;
            let currentRy = 0;
            let hovering = false;
            let rafId = null;

            const step = () => {
                currentRx += (targetRx - currentRx) * 0.14;
                currentRy += (targetRy - currentRy) * 0.14;

                const scale = hovering ? 1.015 : 1;
                card.style.transform = `perspective(1200px) rotateX(${currentRx.toFixed(2)}deg) rotateY(${currentRy.toFixed(2)}deg) scale3d(${scale}, ${scale}, 1)`;

                if (topPill) {
                    topPill.style.transform = `translate3d(${(currentRy * 1.15).toFixed(1)}px, ${(-currentRx * 1.15).toFixed(1)}px, 0)`;
                }
                if (bottomPill) {
                    bottomPill.style.transform = `translate3d(${(-currentRy * 1.15).toFixed(1)}px, ${(currentRx * 1.15).toFixed(1)}px, 0)`;
                }

                if (hovering || Math.abs(targetRx - currentRx) > 0.02 || Math.abs(targetRy - currentRy) > 0.02) {
                    rafId = window.requestAnimationFrame(step);
                } else {
                    card.style.transform = "";
                    if (topPill) topPill.style.transform = "";
                    if (bottomPill) bottomPill.style.transform = "";
                    rafId = null;
                }
            };

            const ensureLoop = () => {
                if (!rafId) rafId = window.requestAnimationFrame(step);
            };

            stage.addEventListener("pointerenter", () => {
                hovering = true;
                stage.classList.add("is-tilting");
                if (topPill) topPill.style.animation = "none";
                if (bottomPill) bottomPill.style.animation = "none";
                ensureLoop();
            });

            stage.addEventListener("pointermove", (event) => {
                const rect = stage.getBoundingClientRect();
                const nx = Math.max(-1, Math.min(1, ((event.clientX - rect.left) / rect.width) * 2 - 1));
                const ny = Math.max(-1, Math.min(1, ((event.clientY - rect.top) / rect.height) * 2 - 1));
                targetRy = nx * 9.5;
                targetRx = -ny * 9.5;
                if (sheen) {
                    const px = ((event.clientX - rect.left) / rect.width) * 100;
                    const py = ((event.clientY - rect.top) / rect.height) * 100;
                    sheen.style.setProperty("--mx", `${px.toFixed(1)}%`);
                    sheen.style.setProperty("--my", `${py.toFixed(1)}%`);
                }
                ensureLoop();
            });

            stage.addEventListener("pointerleave", () => {
                hovering = false;
                stage.classList.remove("is-tilting");
                targetRx = 0;
                targetRy = 0;
                if (topPill) topPill.style.animation = "";
                if (bottomPill) bottomPill.style.animation = "";
                ensureLoop();
            });
        });
    }

    function initCursorGlowElements() {
        const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (!finePointer || reduceMotion) return;

        const selector = ".btn, .gp-feature-card, .landing-cap-card, .pipeline-node, .role-card, .auth-feature-tile, .pro-command-card, .tool-card";
        document.addEventListener("pointermove", (event) => {
            const target = event.target?.closest?.(selector);
            if (!target) return;
            const rect = target.getBoundingClientRect();
            const x = ((event.clientX - rect.left) / Math.max(rect.width, 1)) * 100;
            const y = ((event.clientY - rect.top) / Math.max(rect.height, 1)) * 100;
            target.style.setProperty("--bx", `${x.toFixed(1)}%`);
            target.style.setProperty("--by", `${y.toFixed(1)}%`);
        }, { passive: true });
    }

    document.addEventListener('DOMContentLoaded', () => {
        animateProgressBars();
        animateStatCounters();
        animateDashboardMetrics();
        initAutoHideSidebar();
        initLandingScrollEffects();
        initHeroPreviewTilt();
        initCursorGlowElements();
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
