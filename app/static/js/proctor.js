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
        this.remainingSeconds = Number(config.durationSeconds || 1800);
        this.tabSwitchCount = 0;
        this.warnings = [];
        this.captureInterval = null;
        this.timerInterval = null;
        this.audioLevel = 0;
        this.submitting = false;
    }

    async start() {
        this.bindBrowserGuards();
        this.bindActions();
        await this.startMedia();
        this.startTimer();
        this.captureInterval = window.setInterval(() => this.captureAndAnalyze(), Number(this.config.frameIntervalMs || 1300));
        this.captureAndAnalyze();
    }

    bindActions() {
        this.fullscreenBtn.addEventListener("click", () => this.requestFullscreen());
        this.submitBtn.addEventListener("click", () => this.submitExam(false));
        document.addEventListener("contextmenu", (event) => event.preventDefault());
        document.addEventListener("copy", (event) => event.preventDefault());
        document.addEventListener("cut", (event) => event.preventDefault());
        document.addEventListener("paste", (event) => event.preventDefault());
    }

    bindBrowserGuards() {
        document.addEventListener("visibilitychange", () => {
            if (document.visibilityState !== "visible") {
                this.tabSwitchCount += 1;
                this.addLocalWarning("Tab visibility changed", "The exam tab was hidden.", "critical");
                window.postActivity?.("tab_visibility_changed", this.config.examId, { state: document.visibilityState });
            }
        });
        window.addEventListener("blur", () => {
            this.tabSwitchCount += 1;
            this.addLocalWarning("Window focus lost", "The browser window lost focus.", "critical");
            window.postActivity?.("window_blur", this.config.examId);
        });
        document.addEventListener("fullscreenchange", () => {
            if (!document.fullscreenElement) {
                this.addLocalWarning("Fullscreen exited", "Return to fullscreen to continue monitoring.", "high");
                window.postActivity?.("fullscreen_exit", this.config.examId);
            }
        });
    }

    async startMedia() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: "user" },
                audio: true
            });
            this.video.srcObject = stream;
            this.overlay.innerHTML = "<span>Camera active</span>";
            this.startAudioMeter(stream);
            await this.requestFullscreen();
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
            if (!document.fullscreenElement) await document.documentElement.requestFullscreen();
        } catch (error) {
            window.showToast?.("Fullscreen", "Browser did not enter fullscreen.", "warning");
        }
    }

    startTimer() {
        this.updateTimer();
        this.timerInterval = window.setInterval(() => {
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
        if (!this.video.videoWidth || this.submitting) return;
        const width = 640;
        const height = Math.round((this.video.videoHeight / this.video.videoWidth) * width) || 480;
        this.canvas.width = width;
        this.canvas.height = height;
        this.canvas.getContext("2d").drawImage(this.video, 0, 0, width, height);
        const image = this.canvas.toDataURL("image/jpeg", 0.72);

        try {
            const response = await window.secureFetch(this.config.frameUrl, {
                method: "POST",
                body: JSON.stringify({
                    exam_id: this.config.examId,
                    image,
                    fullscreen: Boolean(document.fullscreenElement),
                    visibility_state: document.visibilityState,
                    tab_switch_count: this.tabSwitchCount,
                    audio_noise_level: this.audioLevel
                })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Frame analysis failed");
            this.renderAnalysis(result);
        } catch (error) {
            this.detectorStatus.textContent = "Connection issue";
            console.warn(error);
        }
    }

    renderAnalysis(result) {
        const risk = Number(result.cheating_score || 0);
        this.riskBadge.textContent = `Risk ${risk.toFixed(0)}%`;
        this.riskBadge.classList.toggle("warning", risk >= 35 && risk < 65);
        this.riskBadge.classList.toggle("danger", risk >= 65);

        const face = result.face || {};
        const eyes = result.eyes || {};
        const identity = result.identity || {};
        const audio = result.audio || {};
        this.faceSignal.textContent = face.present ? `${face.count || 1} face` : "Missing";
        this.headSignal.textContent = String(face.head_direction || "unknown").replaceAll("_", " ");
        this.eyeSignal.textContent = String(eyes.gaze_direction || "unknown").replaceAll("_", " ");
        this.audioSignal.textContent = `${Math.round((audio.noise_level || 0) * 100)}%`;
        this.objectSignal.textContent = Array.isArray(result.objects) ? String(result.objects.length) : "0";
        this.identitySignal.textContent = identity.verified === true ? "Verified" : identity.verified === false ? "Mismatch" : "Learning";
        this.detectorStatus.textContent = result.detectors?.yolo ? "Active" : "AI partial";

        if (Array.isArray(result.logged_events) && result.logged_events.length) {
            result.logged_events.forEach((event) => {
                this.addWarning(event.message, event.event_type, event.severity, Math.round(event.confidence * 100));
            });
            this.playAlert();
        }
        if (risk >= 65) {
            this.overlay.classList.add("alerting");
            this.overlay.innerHTML = `<span>High risk detected</span><span>${risk.toFixed(0)}%</span>`;
        } else {
            this.overlay.classList.remove("alerting");
            this.overlay.innerHTML = `<span>${face.present ? "Face tracked" : "Face missing"}</span><span>${risk.toFixed(0)}%</span>`;
        }
    }

    addLocalWarning(title, message, severity) {
        window.showToast?.(title, message, severity === "critical" ? "danger" : "warning");
        this.addWarning(message, title, severity, 100);
        this.playAlert();
    }

    addWarning(message, type, severity, confidence) {
        this.warnings.unshift({ message, type, severity, confidence, time: new Date().toLocaleTimeString() });
        this.warnings = this.warnings.slice(0, 20);
        this.warningCount.textContent = `${this.warnings.length} events`;
        this.warningList.innerHTML = this.warnings.map((warning) => `
            <div class="log-item severity-${window.escapeHtml(warning.severity)}">
                <div>
                    <strong>${window.escapeHtml(String(warning.type).replaceAll("_", " "))}</strong>
                    <p>${window.escapeHtml(warning.message)}</p>
                    <small>${window.escapeHtml(warning.time)}</small>
                </div>
                <span>${warning.confidence}%</span>
            </div>
        `).join("");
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
        if (!autoSubmit && !window.confirm("Submit your exam now?")) return;
        this.submitting = true;
        window.clearInterval(this.captureInterval);
        window.clearInterval(this.timerInterval);
        try {
            const response = await window.secureFetch(this.config.submitUrl, {
                method: "POST",
                body: JSON.stringify({ exam_id: this.config.examId, answers: window.examController.getAnswers() })
            });
            const payload = await response.json();
            window.location.href = payload.redirect || this.config.reportUrl;
        } catch (error) {
            this.submitting = false;
            window.showToast?.("Submit failed", "Please try submitting again.", "danger");
        }
    }
}

window.addEventListener("DOMContentLoaded", () => {
    const client = new ProctorClient(window.EXAM_CONFIG || {});
    client.start();
});
