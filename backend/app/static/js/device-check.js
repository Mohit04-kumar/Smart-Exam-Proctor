(function () {
    const runButton = document.getElementById("runDeviceCheck");
    const completeButton = document.getElementById("completeDeviceCheck");
    const startCalibButton = document.getElementById("startCalibrationBtn");
    const status = document.getElementById("deviceStatus");
    const video = document.getElementById("deviceVideo");
    const overlay = document.getElementById("deviceOverlay");

    // Calibration elements
    const calibOverlay = document.getElementById("calibrationOverlay");
    const calibVideo = document.getElementById("calibVideo");
    const calibCanvas = document.getElementById("calibCanvas");
    const calibDot = document.getElementById("calibDot");
    const calibInstruction = document.getElementById("calibrationInstruction");
    const calibProgress = document.getElementById("calibrationProgress");
    const cancelCalibBtn = document.getElementById("cancelCalibrationBtn");

    const checks = {
        camera: document.getElementById("cameraCheck"),
        mic: document.getElementById("micCheck"),
        fullscreen: document.getElementById("fullscreenCheck"),
        browser: document.getElementById("browserCheck"),
        calibration: document.getElementById("calibrationCheck")
    };

    let stream = null;
    let calibrationPassed = false;
    let calibrationPoints = {
        center: [],
        left: [],
        right: [],
        up: [],
        down: []
    };
    let pointSequence = ["center", "left", "right", "up", "down"];
    let currentPointIndex = 0;
    let stabilizeTimeout = null;
    let isWaitingForInput = false;

    if (!runButton) return;

    // 1. Basic hardware verification
    runButton.addEventListener("click", async () => {
        status.textContent = "Running";
        setCheck("browser", Boolean(navigator.mediaDevices && document.documentElement.requestFullscreen));
        try {
            stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
            video.srcObject = stream;
            overlay.textContent = "Camera and microphone available";
            setCheck("camera", true);
            setCheck("mic", true);
            startCalibButton.classList.remove("d-none");
        } catch (error) {
            overlay.textContent = "Permission blocked";
            setCheck("camera", false);
            setCheck("mic", false);
            window.showToast?.("Permissions blocked", "Allow webcam and microphone access before the exam.", "danger");
        }
        try {
            await document.documentElement.requestFullscreen();
            setCheck("fullscreen", Boolean(document.fullscreenElement));
            if (document.fullscreenElement) await document.exitFullscreen();
        } catch (error) {
            setCheck("fullscreen", false);
        }

        updateFinalStatus();
    });

    function setCheck(name, passed) {
        const node = checks[name];
        if (!node) return;
        node.classList.toggle("ok", passed);
        node.classList.toggle("warn", !passed);
        node.querySelector("strong").textContent = passed ? "Ready" : "Pending";
    }

    function updateFinalStatus() {
        const hardwareGood = ["camera", "mic", "fullscreen", "browser"].every((key) => checks[key].classList.contains("ok"));
        status.textContent = hardwareGood ? (calibrationPassed ? "Ready" : "Calibration required") : "Needs attention";
        completeButton.disabled = !(hardwareGood && calibrationPassed);
    }

    // 2. Eye gaze calibration loop
    startCalibButton.addEventListener("click", () => {
        if (!stream) return;
        calibVideo.srcObject = stream;
        calibOverlay.classList.remove("d-none");
        currentPointIndex = 0;
        calibrationPoints = { center: [], left: [], right: [], up: [], down: [] };
        runButton.classList.add("d-none");
        setupNextCalibrationPoint();
    });

    cancelCalibBtn.addEventListener("click", () => {
        calibOverlay.classList.add("d-none");
        calibVideo.srcObject = null;
        if (stabilizeTimeout) clearTimeout(stabilizeTimeout);
        isWaitingForInput = false;
        runButton.classList.remove("d-none");
    });

    const positions = {
        center: { top: "50%", left: "50%" },
        left: { top: "50%", left: "8%" },
        right: { top: "50%", left: "92%" },
        up: { top: "12%", left: "50%" },
        down: { top: "88%", left: "50%" }
    };

    function setupNextCalibrationPoint() {
        if (currentPointIndex >= pointSequence.length) {
            finishCalibration();
            return;
        }

        isWaitingForInput = false;
        calibDot.classList.remove("ready");
        const pointName = pointSequence[currentPointIndex];
        const pos = positions[pointName];
        calibDot.style.top = pos.top;
        calibDot.style.left = pos.left;

        calibInstruction.innerHTML = `Stare directly at the red target dot. Keeping your head still, follow the dot with your eyes.`;
        
        calibProgress.style.width = `${(currentPointIndex / pointSequence.length) * 100}%`;

        // Wait 1200ms for user's eyes to stabilize on the dot before enabling click/press
        if (stabilizeTimeout) clearTimeout(stabilizeTimeout);
        stabilizeTimeout = setTimeout(() => {
            calibDot.classList.add("ready");
            calibInstruction.innerHTML = `Now look directly at the green target dot and <strong>CLICK IT</strong> (or press <strong>SPACEBAR</strong>) to capture your eye alignment.`;
            isWaitingForInput = true;
        }, 1200);
    }

    // Capture point logic
    async function capturePoint() {
        if (!isWaitingForInput) return;
        isWaitingForInput = false;

        const pointName = pointSequence[currentPointIndex];
        const width = 640;
        const height = Math.round((calibVideo.videoHeight / calibVideo.videoWidth) * width) || 480;
        calibCanvas.width = width;
        calibCanvas.height = height;
        
        const ctx = calibCanvas.getContext("2d");
        ctx.drawImage(calibVideo, 0, 0, width, height);
        const image = calibCanvas.toDataURL("image/jpeg", 0.75);

        calibInstruction.innerHTML = `<span style="color: #00b0ff;"><i class="bi bi-cpu spinner"></i> Analyzing coordinates...</span>`;

        try {
            const response = await window.secureFetch("/api/proctor/calibrate", {
                method: "POST",
                body: JSON.stringify({ image, point: pointName })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Calibration analysis failed");

            calibrationPoints[pointName].push(result);
            currentPointIndex++;
            setupNextCalibrationPoint();
        } catch (error) {
            window.showToast?.("Detection issue", error.message || "Failed to parse face coordinates. Retrying point.", "warning");
            isWaitingForInput = true;
            calibDot.classList.add("ready");
            calibInstruction.innerHTML = `<span style="color: #ff5c7a;">No face detected. Adjust lighting or align your face squarely and click again.</span>`;
        }
    }

    // Bind triggers for capture
    calibDot.addEventListener("click", capturePoint);
    window.addEventListener("keydown", (event) => {
        if (event.code === "Space" && calibOverlay && !calibOverlay.classList.contains("d-none")) {
            event.preventDefault();
            capturePoint();
        }
    });

    // Save final calibration calculations to backend
    async function finishCalibration() {
        calibProgress.style.width = "100%";
        calibInstruction.innerHTML = `<span style="color: #00e676;"><i class="bi bi-check2-circle"></i> Complete! Computing gaze limits...</span>`;
        
        // Retrieve ratios
        const c_h = calibrationPoints.center[0].horizontal;
        const c_v = calibrationPoints.center[0].vertical;
        const l_h = calibrationPoints.left[0].horizontal;
        const r_h = calibrationPoints.right[0].horizontal;
        const u_v = calibrationPoints.up[0].vertical;
        const d_v = calibrationPoints.down[0].vertical;

        // Apply margins
        let left_limit = l_h + 0.04;
        let right_limit = r_h - 0.04;
        let up_limit = u_v + 0.035;
        let down_limit = d_v - 0.035;

        // Cap to safe logical ranges (prevents edge errors)
        left_limit = Math.max(0.18, Math.min(0.43, left_limit));
        right_limit = Math.max(0.57, Math.min(0.82, right_limit));
        up_limit = Math.max(0.15, Math.min(0.39, up_limit));
        down_limit = Math.max(0.61, Math.min(0.85, down_limit));

        const finalCalibration = {
            center_h: c_h,
            center_v: c_v,
            left_limit: Number(left_limit.toFixed(4)),
            right_limit: Number(right_limit.toFixed(4)),
            up_limit: Number(up_limit.toFixed(4)),
            down_limit: Number(down_limit.toFixed(4))
        };

        try {
            const response = await window.secureFetch("/api/proctor/calibrate/save", {
                method: "POST",
                body: JSON.stringify({ calibration: finalCalibration })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Failed to save eye tracking baselines");

            calibrationPassed = true;
            setCheck("calibration", true);
            calibOverlay.classList.add("d-none");
            calibVideo.srcObject = null;
            
            // Switch button to a premium success look
            startCalibButton.innerHTML = `<i class="bi bi-check-lg"></i> Recalibrate`;
            startCalibButton.className = "btn btn-success-glow ml-2";
            runButton.classList.remove("d-none");

            window.showToast?.("Calibration Success", "Personalized eye gaze tracking baselines locked.", "success");
            updateFinalStatus();
        } catch (error) {
            window.showToast?.("Save issue", error.message || "Failed to persist calibration profile.", "danger");
            calibInstruction.innerHTML = `<span style="color: #ff5c7a;">Connection error. Click dot to retry final save.</span>`;
            isWaitingForInput = true;
        }
    }
})();
