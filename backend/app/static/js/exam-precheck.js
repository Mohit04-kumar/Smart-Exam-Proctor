(function () {
    const triggers = Array.from(document.querySelectorAll("#startExamPrecheck, .start-exam-trigger"));
    const primaryButton = document.getElementById("startExamPrecheck") || triggers[0] || null;
    const overlay = document.getElementById("examPrecheckOverlay");
    const title = document.getElementById("examPrecheckTitle");
    const message = document.getElementById("examPrecheckMessage");
    const detail = document.getElementById("examPrecheckDetail");
    const video = document.getElementById("examPrecheckVideo");
    const canvas = document.getElementById("examPrecheckCanvas");
    const statusNodes = {
        camera: document.getElementById("precheckCamera"),
        microphone: document.getElementById("precheckMicrophone"),
        fullscreen: document.getElementById("precheckFullscreen"),
        identity: document.getElementById("precheckIdentity"),
        liveness: document.getElementById("precheckLiveness")
    };

    if (!triggers.length || !overlay || !video || !canvas) return;

    const blockedMessage = "Unable to start exam. Please ensure camera, microphone, and identity verification are successful.";
    let stream = null;
    let activeButton = primaryButton;

    triggers.forEach((btn) => {
        btn.addEventListener("click", () => {
            activeButton = btn;
            runUnifiedPrecheck(btn);
        });
    });

    async function runUnifiedPrecheck(button = activeButton) {
        if (!button) return;
        triggers.forEach((b) => { b.disabled = true; });
        overlay.hidden = false;
        resetStatuses();

        try {
            setCopy("Preparing secure exam environment", "Checking browser compatibility", "Please stay on this screen while setup completes.");
            const browserCompatible = Boolean(
                navigator.mediaDevices?.getUserMedia &&
                document.documentElement.requestFullscreen &&
                window.secureFetch &&
                window.fetch
            );
            if (!browserCompatible) throw new Error(blockedMessage);

            setCopy("Preparing secure exam environment", "Activating fullscreen", "Your browser may ask for fullscreen permission.");
            const fullscreenActive = await requestFullscreen();
            setStatus("fullscreen", fullscreenActive);
            if (!fullscreenActive) throw new Error("Fullscreen permission was blocked. Please click Start Exam and allow fullscreen.");

            setCopy("Preparing secure exam environment", "Checking camera and microphone", "Allow both permissions when the browser asks.");
            try {
                stream = await navigator.mediaDevices.getUserMedia({
                    video: { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: "user" },
                    audio: true
                });
            } catch (mediaErr) {
                throw new Error("Camera or microphone permission was denied. Allow access and try again.");
            }
            const cameraOk = stream.getVideoTracks().some((track) => track.readyState === "live");
            const microphoneOk = stream.getAudioTracks().some((track) => track.readyState === "live");
            setStatus("camera", cameraOk);
            setStatus("microphone", microphoneOk);
            if (!cameraOk || !microphoneOk) throw new Error("Active camera and microphone tracks are required.");
            video.srcObject = stream;
            video.hidden = false;
            await waitForVideo();
            await requestFullscreen();

            // Camera warm-up and auto-exposure stabilization delay
            setCopy("Preparing secure exam environment", "Stabilizing camera feed...", "Center your face in the preview frame.");
            await sleep(900);

            setCopy("Preparing secure exam environment", "Verifying identity & liveness", "Look at the camera and blink naturally or turn your head slightly.");
            await verifyIdentityAndLiveness();

            setCopy("Preparing secure exam environment", "Confirming environment", "Finalizing secure exam session.");
            await requestFullscreen();
            const precheck = await window.secureFetch(button.dataset.precheckUrl, {
                method: "POST",
                headers: { "Accept": "application/json" },
                body: JSON.stringify({
                    webcam_permission: true,
                    microphone_permission: true,
                    browser_compatible: browserCompatible,
                    fullscreen_active: Boolean(document.fullscreenElement),
                    tab_focused: document.visibilityState === "visible" && document.hasFocus()
                })
            });
            const readiness = await precheck.json().catch(() => ({}));
            if (!precheck.ok || !readiness.ready) throw new Error(readiness.message || blockedMessage);

            setCopy("Preparing secure exam environment", "Starting exam", "Secure monitoring will continue on the exam screen.");
            const startBody = button.dataset.templateId
                ? JSON.stringify({ template_id: Number(button.dataset.templateId) })
                : undefined;
            const start = await window.secureFetch(button.dataset.startUrl, {
                method: "POST",
                headers: { "Accept": "application/json" },
                body: startBody
            });
            if (start.redirected && start.url) {
                window.location.href = start.url;
                return;
            }
            const payload = await start.json().catch(() => ({}));
            if (!start.ok || !payload.redirect) throw new Error(payload.message || blockedMessage);
            window.location.href = payload.redirect;
        } catch (error) {
            const reason = error?.message || blockedMessage;
            setCopy("Unable to start exam", reason, "Ensure camera/mic are enabled, lighting is clear, and your face matches your profile photo.");
            markIncompleteStatuses();
            window.showToast?.("Unable to start exam", reason, "warning");
            triggers.forEach((b) => { b.disabled = false; });
            stopStream();
            
            // Wait 4 seconds to let the student see which check failed, then return to the dashboard
            await sleep(4000);
            overlay.hidden = true;
        }
    }

    async function verifyIdentityAndLiveness() {
        let identityMatched = false;
        let livenessConfirmed = false;
        let lastFailureHint = "";
        const deadline = Date.now() + 14000;

        // Stage 1: Fast polling (~200ms) to verify identity match and blink/head-motion liveness
        while (Date.now() < deadline) {
            try {
                const result = await postIdentityFrame({ challenge: "blink", finalize: false });
                if (result.comparison?.matched) {
                    identityMatched = true;
                    setStatus("identity", true);
                    if (!result.liveness_confirmed) {
                        setCopy(
                            "Preparing secure exam environment",
                            "Identity matched! Confirming liveness...",
                            "Blink slowly once or turn your head slightly."
                        );
                    }
                } else {
                    lastFailureHint = result.comparison?.message || result.quality?.guidance || "Face did not match your profile photo.";
                    setCopy("Preparing secure exam environment", "Verifying identity...", lastFailureHint);
                }
                if (result.liveness_confirmed || result.quality?.challenge_passed) {
                    livenessConfirmed = true;
                    setStatus("liveness", true);
                }
            } catch (err) {
                lastFailureHint = err?.message || "Verification request failed.";
                console.warn("Frame verification request failed, retrying...", err);
            }
            if (identityMatched && livenessConfirmed) break;
            await sleep(220);
        }

        if (!identityMatched || !livenessConfirmed) {
            setStatus("identity", identityMatched);
            setStatus("liveness", livenessConfirmed);
            if (!identityMatched) {
                throw new Error(lastFailureHint || "Face did not match your registered profile photo. Check lighting and try again.");
            }
            throw new Error("Liveness check timed out. Blink slowly or turn your head slightly while looking at the camera.");
        }

        // Stage 2: Brief settle pause to look straight before finalizing on a stable, clear frame
        setCopy("Preparing secure exam environment", "Finalizing verification...", "Look directly at the camera with eyes open.");
        await sleep(500);

        let verified = false;
        let lastFinalHint = "";
        const finalizeDeadline = Date.now() + 6000;
        while (Date.now() < finalizeDeadline) {
            try {
                const finalResult = await postIdentityFrame({ finalize: true });
                if (finalResult.verified) {
                    verified = true;
                    break;
                }
                lastFinalHint = finalResult.comparison?.message || finalResult.quality?.message || "";
            } catch (err) {
                lastFinalHint = err?.message || "";
                console.warn("Finalization frame failed, retrying...", err);
            }
            await sleep(400);
        }

        if (!verified) {
            setStatus("identity", false);
            setStatus("liveness", false);
            throw new Error(lastFinalHint || "Could not finalize identity on a clear frame. Hold steady and try again.");
        }

        setStatus("identity", true);
        setStatus("liveness", true);
    }

    async function postIdentityFrame(payload) {
        const response = await window.secureFetch("/api/identity/verify", {
            method: "POST",
            headers: { "Accept": "application/json" },
            body: JSON.stringify({ image: snapshot(), ...payload })
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.error || blockedMessage);
        return result;
    }

    async function requestFullscreen() {
        try {
            if (document.fullscreenElement) return true;
            await document.documentElement.requestFullscreen();
            return Boolean(document.fullscreenElement);
        } catch (error) {
            return false;
        }
    }

    function snapshot() {
        const width = 640;
        const height = Math.round((video.videoHeight / video.videoWidth) * width) || 480;
        canvas.width = width;
        canvas.height = height;
        canvas.getContext("2d").drawImage(video, 0, 0, width, height);
        return canvas.toDataURL("image/jpeg", 0.82);
    }

    function waitForVideo() {
        if (video.videoWidth) return Promise.resolve();
        return new Promise((resolve) => {
            const done = () => {
                video.removeEventListener("loadedmetadata", done);
                resolve();
            };
            video.addEventListener("loadedmetadata", done);
            window.setTimeout(done, 1500);
        });
    }

    function setCopy(nextTitle, nextMessage, nextDetail) {
        title.textContent = nextTitle;
        message.textContent = nextMessage;
        detail.textContent = nextDetail;
    }

    function setStatus(key, passed) {
        const node = statusNodes[key];
        if (!node) return;
        node.classList.toggle("ok", Boolean(passed));
        node.classList.toggle("warn", passed === false);
    }

    function resetStatuses() {
        Object.values(statusNodes).forEach((node) => {
            node?.classList.remove("ok", "warn");
        });
    }

    function markIncompleteStatuses() {
        Object.values(statusNodes).forEach((node) => {
            if (node && !node.classList.contains("ok")) node.classList.add("warn");
        });
    }

    function stopStream() {
        stream?.getTracks().forEach((track) => track.stop());
        stream = null;
        if (video) {
            video.srcObject = null;
            video.hidden = true;
        }
    }

    function sleep(ms) {
        return new Promise((resolve) => window.setTimeout(resolve, ms));
    }
})();
