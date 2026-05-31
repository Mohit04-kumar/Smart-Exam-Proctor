(function () {
    const button = document.getElementById("startExamPrecheck");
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

    if (!button || !overlay || !video || !canvas) return;

    const blockedMessage = "Unable to start exam. Please ensure camera, microphone, and identity verification are successful.";
    let stream = null;

    button.addEventListener("click", runUnifiedPrecheck);

    async function runUnifiedPrecheck() {
        button.disabled = true;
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
            if (!fullscreenActive) throw new Error(blockedMessage);

            setCopy("Preparing secure exam environment", "Checking camera and microphone", "Allow both permissions when the browser asks.");
            stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: "user" },
                audio: true
            });
            const cameraOk = stream.getVideoTracks().some((track) => track.readyState === "live");
            const microphoneOk = stream.getAudioTracks().some((track) => track.readyState === "live");
            setStatus("camera", cameraOk);
            setStatus("microphone", microphoneOk);
            if (!cameraOk || !microphoneOk) throw new Error(blockedMessage);
            video.srcObject = stream;
            await waitForVideo();

            // Explicit 1.2s camera warm-up and auto-exposure stabilization delay
            setCopy("Preparing secure exam environment", "Stabilizing camera feed...", "Adjusting auto-exposure and lighting balance.");
            await sleep(1200);

            setCopy("Preparing secure exam environment", "Verifying identity", "Keep your face visible and blink once naturally.");
            await verifyIdentityAndLiveness();

            setCopy("Preparing secure exam environment", "Confirming liveness", "Finalizing secure exam session.");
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
            const readiness = await precheck.json();
            if (!precheck.ok || !readiness.ready) throw new Error(readiness.message || blockedMessage);

            setCopy("Preparing secure exam environment", "Starting exam", "Secure monitoring will continue on the exam screen.");
            const start = await window.secureFetch(button.dataset.startUrl, {
                method: "POST",
                headers: { "Accept": "application/json" }
            });
            const payload = await start.json();
            if (!start.ok || !payload.redirect) throw new Error(payload.message || blockedMessage);
            window.location.href = payload.redirect;
        } catch (error) {
            setCopy("Unable to start exam", blockedMessage, "Check camera, microphone, lighting, and your registered profile photo, then try again.");
            markIncompleteStatuses();
            window.showToast?.("Unable to start exam", blockedMessage, "warning");
            button.disabled = false;
            stopStream();
            
            // Wait 4 seconds to let the student see which check failed, then return to the dashboard
            await sleep(4000);
            overlay.hidden = true;
        }
    }

    async function verifyIdentityAndLiveness() {
        let identityMatched = false;
        let livenessConfirmed = false;
        const deadline = Date.now() + 10000;

        // Stage 1: Active loop to verify identity match and liveness (blink)
        while (Date.now() < deadline) {
            try {
                const result = await postIdentityFrame({ challenge: "blink", finalize: false });
                if (result.comparison?.matched) {
                    identityMatched = true;
                    setStatus("identity", true);
                }
                if (result.liveness_confirmed || result.quality?.challenge_passed) {
                    livenessConfirmed = true;
                    setStatus("liveness", true);
                }
            } catch (err) {
                console.warn("Frame verification request failed, retrying...", err);
            }
            if (identityMatched && livenessConfirmed) break;
            await sleep(750);
        }

        if (!identityMatched || !livenessConfirmed) {
            setStatus("identity", false);
            setStatus("liveness", false);
            throw new Error(blockedMessage);
        }

        // Stage 2: Wait 800ms for user to open eyes and look straight before finalizing on a stable, clear frame
        setCopy("Preparing secure exam environment", "Finalizing verification...", "Please look directly at the camera with eyes open.");
        await sleep(800);

        let verified = false;
        const finalizeDeadline = Date.now() + 5000; // Retry up to 5 seconds if final frame quality check fails
        while (Date.now() < finalizeDeadline) {
            try {
                const finalResult = await postIdentityFrame({ finalize: true });
                if (finalResult.verified) {
                    verified = true;
                    break;
                }
            } catch (err) {
                console.warn("Finalization frame failed, retrying...", err);
            }
            await sleep(800);
        }

        if (!verified) {
            setStatus("identity", false);
            setStatus("liveness", false);
            throw new Error(blockedMessage);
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
        const result = await response.json();
        if (!response.ok) throw new Error(blockedMessage);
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
    }

    function sleep(ms) {
        return new Promise((resolve) => window.setTimeout(resolve, ms));
    }
})();
