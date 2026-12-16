class ProctorClient {
    constructor(config) {
        this.config = config;
        this.video = document.getElementById("webcamVideo");
        this.canvas = document.getElementById("captureCanvas");
        this.overlay = document.getElementById("webcamOverlay");
        this.timerBadge = document.getElementById("timerBadge");
        this.riskBadge = document.getElementById("riskBadge");
        this.warningList = document.getElementById("examWarningList");
        this.warningCount = document.getElementById("warningCount");
        this.detectorStatus = document.getElementById("detectorStatus");
        this.faceSignal = document.getElementById("faceSignal");
        this.headSignal = document.getElementById("headSignal");
        this.eyeSignal = document.getElementById("eyeSignal");
        this.audioSignal = document.getElementById("audioSignal");
        this.objectSignal = document.getElementById("objectSignal");
        this.identitySignal = document.getElementById("identitySignal");
        this.fullscreenBtn = document.getElementById("fullscreenBtn");
        this.submitBtn = document.getElementById("submitExam");
        this.launchOverlay = document.getElementById("secureLaunchOverlay");
        this.launchButton = document.getElementById("secureStartExam");
        this.launchStatus = document.getElementById("secureLaunchStatus");
        this.violationOverlay = document.getElementById("securityViolationOverlay");
        this.violationTitle = document.getElementById("securityViolationTitle");
        this.violationMessage = document.getElementById("securityViolationMessage");
        this.violationCountdown = document.getElementById("securityCountdown");
        this.resumeButton = document.getElementById("resumeSecureExam");
        this.remainingSeconds = Number(config.durationSeconds || 1800);
        this.warningLimit = Number(config.warningLimit || 5);
        this.isMobile = /Mobi|Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
        if (this.isMobile) {
            this.warningLimit = Math.max(this.warningLimit, 10);
        }
        this.seriousWarningCount = 0;
        this.tabSwitchCount = 0;
        this.warnings = [];
        this.captureInterval = null;
        this.timerInterval = null;
        this.violationInterval = null;
        this.healthInterval = null;
        this.lastSuccessfulAnalysisTime = Date.now();
        this.audioLevel = 0;
        this.submitting = false;
        this.started = false;
        this.paused = false;
        this.violationSeconds = 0;
        this.mediaStream = null;
        this.lastSecurityEventAt = {};
        this.fullscreenGraceTimer = null;
        this.awaitingFullscreenRearm = false;
    }

    prepare() {
        this.bindActions();
        this.bindBrowserGuards();
        this.updateTimer();
        this.detectorStatus.textContent = "Standby";
        this.overlay.innerHTML = "<span>Secure launch required</span>";
        if (this.isMobile) {
            window.setTimeout(() => {
                window.showToast?.("Mobile Mode Active", "Proctoring checks are relaxed to accommodate mobile screens and notification interruptions.", "info");
            }, 1000);
        }
        if (this.config.autoStart) {
            this.launchStatus.textContent = "Click Start Secure Exam to begin";
            window.setTimeout(() => this.startSecureExam({ silentFullscreenFail: true }), 300);
        }
    }

    bindActions() {
        this.launchButton?.addEventListener("click", () => this.startSecureExam());
        this.resumeButton?.addEventListener("click", () => this.resumeAfterViolation());
        this.fullscreenBtn.addEventListener("click", () => {
            if (this.paused) {
                this.resumeAfterViolation();
                return;
            }
            this.requestFullscreen();
        });
        this.submitBtn.addEventListener("click", () => this.submitExam(false));
        document.addEventListener("contextmenu", (event) => event.preventDefault());
        document.addEventListener("copy", (event) => event.preventDefault());
        document.addEventListener("cut", (event) => event.preventDefault());
        document.addEventListener("paste", (event) => event.preventDefault());
        document.addEventListener("keydown", (event) => this.guardKeyboard(event), true);
    }

    bindBrowserGuards() {
        document.addEventListener("visibilitychange", () => {
            if (!this.started || this.submitting || this.paused) return;
            if (document.visibilityState !== "visible") {
                this.tabSwitchCount += 1;
                this.handleSecurityViolation(
                    "page_hidden",
                    "Exam Tab Switched / Hidden",
                    "You switched tabs or minimized the exam. This violation has been recorded. Return focus immediately.",
                    6
                );
            }
        });

        window.addEventListener("blur", () => {
            if (!this.started || this.submitting || this.paused) return;
            if (!this.shouldProcessSecurityEvent("window_blur", 1500)) return;
            this.tabSwitchCount += 1;
            this.handleSecurityViolation(
                "tab_switch",
                "Window Focus Lost",
                "You clicked away or left the active exam window. This violation has been recorded. Return focus immediately.",
                6
            );
        });

        document.addEventListener("fullscreenchange", () => {
            if (!this.started || this.submitting) return;
            window.clearTimeout(this.fullscreenGraceTimer);
            if (document.fullscreenElement) {
                this.awaitingFullscreenRearm = false;
                return;
            }
            if (this.awaitingFullscreenRearm) return;
            if (!document.fullscreenElement) {
                this.handleSecurityViolation(
                    "fullscreen_exit",
                    "Fullscreen mode exited",
                    "Return to fullscreen immediately to continue exam.",
                    6
                );
            }
        });

        window.addEventListener("focus", () => {
            if (!this.started || this.submitting || this.paused || this.awaitingFullscreenRearm) return;
            if (!document.fullscreenElement) {
                this.handleSecurityViolation(
                    "fullscreen_exit",
                    "Fullscreen mode exited",
                    "Return to fullscreen immediately to continue exam.",
                    6
                );
            }
        });

        window.addEventListener("beforeunload", () => {
            if (!this.started || this.submitting) return;
            window.postActivity?.("exam_page_unload_attempt", this.config.examId);
        });
    }

    async startSecureExam(options = {}) {
        if (this.started) return;
        this.launchButton.disabled = true;
        this.launchStatus.textContent = "Requesting fullscreen";

        const fullscreenOk = await this.requestFullscreen();
        if (!fullscreenOk) {
            this.launchButton.disabled = false;
            this.launchStatus.textContent = options.silentFullscreenFail
                ? "Click Start Secure Exam to enter fullscreen"
                : "Fullscreen is required";
            if (!options.silentFullscreenFail) {
                window.showToast?.("Fullscreen required", "Use Start Secure Exam to enter fullscreen and begin monitoring.", "warning");
            }
            return;
        }

        try {
            this.launchStatus.textContent = "Starting webcam";
            await this.startMedia();
            this.started = true;
            this.paused = false;
            document.body.classList.remove("secure-locked", "security-paused");
            this.launchOverlay.hidden = true;
            this.detectorStatus.textContent = "Active";
            this.startTimer();
            
            this.lastSuccessfulAnalysisTime = Date.now();
            window.clearInterval(this.healthInterval);
            this.healthInterval = window.setInterval(() => this.runHealthCheck(), 4000);

            this.captureInterval = window.setInterval(
                () => this.captureAndAnalyze(),
                Number(this.config.frameIntervalMs || 1300)
            );
            this.captureAndAnalyze();
            window.postActivity?.("secure_exam_started", this.config.examId, {
                fullscreen: Boolean(document.fullscreenElement),
                visibility_state: document.visibilityState
            });
        } catch (error) {
            this.launchButton.disabled = false;
            this.launchStatus.textContent = "Camera and microphone required";
            console.warn(error);
        }
    }

    runHealthCheck() {
        if (!this.started || this.paused || this.submitting) return;

        // 1. Camera track validation & auto-recovery
        const videoTrack = this.mediaStream?.getVideoTracks()[0];
        const cameraActive = videoTrack && videoTrack.enabled && videoTrack.readyState === "live";

        if (!cameraActive) {
            console.warn("Proctor Health Check: Camera stream inactive. Recovering...");
            window.postActivity?.("proctor_camera_health_failed", this.config.examId, {
                track_state: videoTrack ? videoTrack.readyState : "missing"
            });
            this.recoverWebcamStream();
            return;
        }

        // 2. Frame processing loop heartbeat check
        const timeSinceLast = Date.now() - this.lastSuccessfulAnalysisTime;
        const alertThreshold = Number(this.config.frameIntervalMs || 1300) * 3.5;

        if (timeSinceLast > alertThreshold) {
            console.warn(`Proctor Heartbeat Alert: Delay of ${timeSinceLast}ms. Re-capturing frame...`);
            window.postActivity?.("proctor_analysis_heartbeat_failed", this.config.examId, {
                delay_ms: timeSinceLast
            });
            this.captureAndAnalyze();
        }
    }

    async recoverWebcamStream() {
        try {
            if (this.mediaStream) {
                this.mediaStream.getTracks().forEach((track) => track.stop());
                this.mediaStream = null;
            }
            await this.startMedia();
            window.showToast?.("Webcam Active", "Camera connection recovered successfully.", "success");
            window.postActivity?.("proctor_camera_health_recovered", this.config.examId);
        } catch (error) {
            console.error("Webcam stream recovery failed", error);
            window.showToast?.("Camera Offline", "Camera signal lost. Check hardware connection.", "danger");
        }
    }

    async startMedia() {
        if (this.mediaStream) return;
        if (!window.isSecureContext) {
            this.overlay.classList.add("alerting");
            const httpsWarning = "Webcam access requires a secure HTTPS connection. Please access this website using a secure HTTPS URL.";
            this.overlay.innerHTML = `<span>HTTPS Required</span><span style="font-size: 0.8rem; margin-top: 5px; max-width: 80%; display: block; text-align: center;">${httpsWarning}</span>`;
            window.showToast?.("HTTPS Connection Required", httpsWarning, "danger");
            throw new Error("Secure context required for camera access.");
        }
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: "user" },
                audio: true
            });
            this.mediaStream = stream;
            this.video.srcObject = stream;
            this.overlay.innerHTML = "<span>Camera active</span>";
            this.startAudioMeter(stream);
        } catch (error) {
            this.overlay.classList.add("alerting");
            this.overlay.innerHTML = "<span>Camera and microphone permissions required</span>";
            window.showToast?.("Permissions blocked", "Allow webcam and microphone access and refresh the exam page.", "danger");
            throw error;
        }
    }

    startAudioMeter(stream) {
        try {
            const audioContext = new (window.AudioContext || window.webkitAudioContext)();
            const source = audioContext.createMediaStreamSource(stream);
            const analyser = audioContext.createAnalyser();
            analyser.fftSize = 512;
            source.connect(analyser);
            const data = new Uint8Array(analyser.frequencyBinCount);
            const tick = () => {
                analyser.getByteFrequencyData(data);
                const avg = data.reduce((sum, value) => sum + value, 0) / data.length;
                this.audioLevel = Math.min(1, avg / 128);
                window.requestAnimationFrame(tick);
            };
            tick();
        } catch (error) {
            console.warn("Audio meter unavailable", error);
        }
    }

    async requestFullscreen() {
        try {
            if (document.fullscreenElement) return true;
            if (!document.documentElement.requestFullscreen) return false;
            await document.documentElement.requestFullscreen();
            return Boolean(document.fullscreenElement);
        } catch (error) {
            console.warn("Fullscreen unavailable", error);
            return false;
        }
    }

    startTimer() {
        this.updateTimer();
        this.timerInterval = window.setInterval(() => {
            if (this.paused) return;
            this.remainingSeconds -= 1;
            this.updateTimer();
            if (this.remainingSeconds <= 0) this.submitExam(true);
        }, 1000);
    }

    updateTimer() {
        const minutes = Math.max(0, Math.floor(this.remainingSeconds / 60));
        const seconds = Math.max(0, this.remainingSeconds % 60);
        this.timerBadge.textContent = `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
        if (this.remainingSeconds < 120) this.timerBadge.style.color = "#ff5c7a";
    }

    async captureAndAnalyze() {
        if (!this.started || !this.video.videoWidth || this.submitting) return;
        const width = 640;
        const height = Math.round((this.video.videoHeight / this.video.videoWidth) * width) || 480;
        this.canvas.width = width;
        this.canvas.height = height;
        this.canvas.getContext("2d").drawImage(this.video, 0, 0, width, height);
        const image = this.canvas.toDataURL("image/jpeg", 0.78);

        try {
            const response = await window.secureFetch(this.config.frameUrl, {
                method: "POST",
                body: JSON.stringify({
                    exam_id: this.config.examId,
                    image,
                    fullscreen: Boolean(document.fullscreenElement),
                    visibility_state: document.visibilityState,
                    tab_switch_count: this.tabSwitchCount,
                    audio_noise_level: this.audioLevel,
                    monitoring_active: this.started
                })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Frame analysis failed");
            this.lastSuccessfulAnalysisTime = Date.now();
            this.renderAnalysis(result);
        } catch (error) {
            this.detectorStatus.textContent = "Connection issue";
            console.warn(error);
        }
    }

    renderAnalysis(result) {
        this.renderRisk(result);

        const face = result.face || {};
        const eyes = result.eyes || {};
        const identity = result.identity || {};
        const audio = result.audio || {};
        this.faceSignal.textContent = face.present ? `${face.count || 1} face` : "Missing";
        this.headSignal.textContent = String(face.head_direction || "unknown").replaceAll("_", " ");
        this.eyeSignal.textContent = String(eyes.gaze_direction || "unknown").replaceAll("_", " ");
        this.audioSignal.textContent = `${Math.round((audio.noise_level || 0) * 100)}%`;
        const prohibited = Array.isArray(result.prohibited_objects)
            ? result.prohibited_objects
            : (Array.isArray(result.objects) ? result.objects.filter((o) => o.label !== "person") : []);
        this.objectSignal.textContent = prohibited.length
            ? `${prohibited.length} (${prohibited[0].label})`
            : "0";
        this.identitySignal.textContent = identity.verified === true ? "Verified" : identity.verified === false ? "Mismatch" : "Learning";
        this.detectorStatus.textContent = result.detectors?.yolo ? "Active" : "AI partial";

        if (Array.isArray(result.logged_events) && result.logged_events.length) {
            result.logged_events.forEach((event) => {
                this.addWarning(event.message, event.event_type, event.severity, Math.round(event.confidence * 100), event.warning_level, event.score_delta);
            });
            this.playAlert();
        }

        const risk = Number(result.cheating_score || 0);
        if (risk >= 65) {
            this.overlay.classList.add("alerting");
            this.overlay.innerHTML = `<span>High risk detected</span><span>${risk.toFixed(0)}%</span>`;
        } else {
            this.overlay.classList.remove("alerting");
            this.overlay.innerHTML = `<span>${face.present ? "Face tracked" : "Face missing"}</span><span>${risk.toFixed(0)}%</span>`;
        }
    }

    renderRisk(result) {
        const risk = Number(result.cheating_score || 0);
        this.riskBadge.textContent = `Risk ${risk.toFixed(0)}%`;
        this.riskBadge.classList.toggle("warning", risk >= 35 && risk < 65);
        this.riskBadge.classList.toggle("danger", risk >= 65);
    }

    handleSecurityViolation(eventType, title, message, seconds) {
        if (this.submitting) return;
        const alreadyActive = this.paused && this.violationOverlay && !this.violationOverlay.hidden;
        this.paused = true;
        document.body.classList.add("security-paused");
        this.violationOverlay.hidden = false;
        this.violationTitle.textContent = title;
        this.violationMessage.textContent = message;
        if (!alreadyActive) {
            this.addLocalWarning(title, message, "medium");
        }
        this.logBrowserEvent(eventType, { message });
        this.captureAndAnalyze();
        this.startViolationCountdown(seconds);
    }

    startViolationCountdown(seconds) {
        this.violationSeconds = Math.max(this.violationSeconds, seconds);
        this.resumeButton.disabled = true;
        this.updateViolationCountdown();
        window.clearInterval(this.violationInterval);
        this.violationInterval = window.setInterval(() => {
            this.violationSeconds = Math.max(0, this.violationSeconds - 1);
            this.updateViolationCountdown();
            if (this.violationSeconds <= 0) {
                window.clearInterval(this.violationInterval);
                this.resumeButton.disabled = false;
                this.resumeAfterViolation(true);
            }
        }, 1000);
    }

    updateViolationCountdown() {
        this.violationCountdown.textContent = String(Math.max(0, this.violationSeconds));
    }

    armFullscreenOnNextGesture() {
        if (this.awaitingFullscreenRearm) return;
        this.awaitingFullscreenRearm = true;
        const rearm = async () => {
            if (this.submitting || document.fullscreenElement) {
                this.awaitingFullscreenRearm = false;
                return;
            }
            const ok = await this.requestFullscreen();
            if (ok) {
                this.awaitingFullscreenRearm = false;
                document.removeEventListener("pointerdown", rearm, true);
                document.removeEventListener("keydown", rearm, true);
            }
        };
        document.addEventListener("pointerdown", rearm, true);
        document.addEventListener("keydown", rearm, true);
    }

    async resumeAfterViolation(autoFromCountdown = false) {
        if (this.violationSeconds > 0 || this.submitting) return;
        this.resumeButton.disabled = true;
        const fullscreenOk = await this.requestFullscreen();
        if (!fullscreenOk && !autoFromCountdown) {
            this.resumeButton.disabled = false;
            window.showToast?.("Secure mode required", "Return to fullscreen to resume the exam.", "warning");
            return;
        }
        if (document.visibilityState !== "visible") {
            this.resumeButton.disabled = false;
            return;
        }
        if (!fullscreenOk && autoFromCountdown) {
            // Browser blocked timer-initiated fullscreen; return directly to exam and re-enter fullscreen on next gesture
            this.armFullscreenOnNextGesture();
        } else {
            this.awaitingFullscreenRearm = false;
        }
        this.paused = false;
        this.violationSeconds = 0;
        this.violationOverlay.hidden = true;
        document.body.classList.remove("security-paused");
        window.postActivity?.("secure_exam_resumed", this.config.examId, {
            fullscreen: Boolean(document.fullscreenElement),
            visibility_state: document.visibilityState
        });
        this.captureAndAnalyze();
    }

    async logBrowserEvent(eventType, metadata = {}) {
        const normalizedType = eventType === "window_blur" ? "tab_switch" : eventType;
        if (!this.shouldProcessSecurityEvent(normalizedType, 1200)) return;
        try {
            const response = await window.secureFetch(this.config.browserEventUrl, {
                method: "POST",
                keepalive: true,
                body: JSON.stringify({
                    exam_id: this.config.examId,
                    event_type: eventType,
                    fullscreen: Boolean(document.fullscreenElement),
                    visibility_state: document.visibilityState,
                    tab_switch_count: this.tabSwitchCount,
                    metadata
                })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Browser event logging failed");
            this.renderRisk(result);
            if (Array.isArray(result.logged_events) && result.logged_events.length) {
                result.logged_events.forEach((event) => {
                    this.addWarning(event.message, event.event_type, event.severity, Math.round(event.confidence * 100), event.warning_level, event.score_delta);
                });
            }
        } catch (error) {
            console.warn("Browser event logging failed", error);
        }
    }

    recordSoftBrowserEvent(eventType, message) {
        this.logBrowserEvent(eventType, { message });
        if (document.visibilityState === "visible" && this.shouldProcessSecurityEvent(`${eventType}_toast`, 6000)) {
            window.showToast?.("Exam focus", message, "warning");
        }
    }

    shouldProcessSecurityEvent(eventType, gapMs) {
        const now = Date.now();
        const last = this.lastSecurityEventAt[eventType] || 0;
        if (now - last < gapMs) return false;
        this.lastSecurityEventAt[eventType] = now;
        return true;
    }

    guardKeyboard(event) {
        const key = String(event.key || "").toLowerCase();
        const ctrlOrMeta = event.ctrlKey || event.metaKey;
        const blockedShortcut =
            event.key === "F12" ||
            (ctrlOrMeta && event.shiftKey && ["i", "j", "c"].includes(key)) ||
            (ctrlOrMeta && ["a", "c", "p", "s", "u", "v", "x"].includes(key));

        if ((this.paused && event.target !== this.resumeButton) || blockedShortcut) {
            event.preventDefault();
            event.stopPropagation();
            if (this.started && blockedShortcut) {
                window.postActivity?.("blocked_exam_shortcut", this.config.examId, { key: event.key });
            }
        }
    }

    addLocalWarning(title, message, severity) {
        window.showToast?.(title, message, severity === "critical" ? "danger" : "warning");
        this.addWarning(message, title, severity, 100, severity === "critical" ? 3 : 1, 0);
        this.playAlert();
    }

    addWarning(message, type, severity, confidence, warningLevel = 1, scoreDelta = 0) {
        const entry = {
            message,
            type,
            severity,
            confidence,
            warningLevel,
            scoreDelta,
            time: new Date().toLocaleTimeString()
        };
        this.warnings.unshift(entry);
        this.warnings = this.warnings.slice(0, 20);
        this.warningCount.textContent = `${this.warnings.length} events`;

        const emptyNode = this.warningList.querySelector(".empty-state");
        if (emptyNode) emptyNode.remove();

        const prevScrollTop = this.warningList.scrollTop;
        const prevScrollHeight = this.warningList.scrollHeight;
        const itemHtml = `
            <div class="log-item severity-${window.escapeHtml(entry.severity)}">
                <div>
                    <strong>${window.escapeHtml(String(entry.type).replaceAll("_", " "))}</strong>
                    <p>${window.escapeHtml(entry.message)}</p>
                    <small>${window.escapeHtml(entry.time)} | Level ${Number(entry.warningLevel || 1)} | +${Number(entry.scoreDelta || 0).toFixed(0)}</small>
                </div>
                <span>${entry.confidence}%</span>
            </div>
        `;
        this.warningList.insertAdjacentHTML("afterbegin", itemHtml);
        while (this.warningList.children.length > 20) {
            this.warningList.lastElementChild?.remove();
        }
        if (prevScrollTop > 8) {
            const addedHeight = this.warningList.scrollHeight - prevScrollHeight;
            this.warningList.scrollTop = prevScrollTop + Math.max(0, addedHeight);
        }

        if (Number(warningLevel || 1) >= 2) {
            this.seriousWarningCount += 1;
        }
        if (!this.submitting && this.seriousWarningCount >= this.warningLimit) {
            window.showToast?.("Warning limit reached", "The exam will be submitted automatically.", "danger");
            this.submitExam(true);
        }
    }

    playAlert() {
        try {
            const audioContext = new (window.AudioContext || window.webkitAudioContext)();
            const oscillator = audioContext.createOscillator();
            const gain = audioContext.createGain();
            oscillator.frequency.value = 880;
            gain.gain.setValueAtTime(0.03, audioContext.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + 0.18);
            oscillator.connect(gain);
            gain.connect(audioContext.destination);
            oscillator.start();
            oscillator.stop(audioContext.currentTime + 0.18);
        } catch (error) {
            console.warn("Sound alert unavailable", error);
        }
    }

    async submitExam(autoSubmit) {
        if (this.submitting) return;
        if (this.paused && !autoSubmit) {
            window.showToast?.("Secure mode active", "Resume the exam before submitting.", "warning");
            return;
        }
        if (!autoSubmit && !window.confirm("Submit your exam now?")) return;
        this.submitting = true;
        try {
            const response = await window.secureFetch(this.config.submitUrl, {
                method: "POST",
                body: JSON.stringify({ exam_id: this.config.examId, answers: window.examController.getAnswers() })
            });
            const payload = await response.json().catch(() => ({}));
            if (!response.ok || !payload.redirect) {
                throw new Error(payload.error || payload.message || "Please try submitting again.");
            }
            window.clearInterval(this.captureInterval);
            window.clearInterval(this.timerInterval);
            window.clearInterval(this.violationInterval);
            window.clearInterval(this.healthInterval);
            localStorage.removeItem(`exam_answers_${this.config.examId}`);
            window.location.href = payload.redirect;
        } catch (error) {
            this.submitting = false;
            window.showToast?.("Submit failed", error.message || "Please try submitting again.", "danger");
        }
    }
}

window.addEventListener("DOMContentLoaded", () => {
    const client = new ProctorClient(window.EXAM_CONFIG || {});
    client.prepare();
    window.proctorClient = client;
});
