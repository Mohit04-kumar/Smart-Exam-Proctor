(function () {
    const video = document.getElementById("verifyFaceVideo");
    const canvas = document.getElementById("verifyFaceCanvas");
    const guide = document.getElementById("verifyGuide");
    const faceBox = document.getElementById("verifyFaceBox");
    const status = document.getElementById("verificationStatus");
    const confidence = document.getElementById("matchConfidence");
    const progress = document.getElementById("challengeProgress");
    const instruction = document.getElementById("challengeInstruction");
    const detail = document.getElementById("challengeDetail");
    const continueButton = document.getElementById("continueAfterVerification");
    const rules = {
        face: document.getElementById("verifyRuleFace"),
        match: document.getElementById("verifyRuleMatch"),
        live: document.getElementById("verifyRuleLive"),
        quality: document.getElementById("verifyRuleQuality")
    };

    if (!video || !canvas) return;

    const challenges = [
        { key: "blink", label: "Blink twice", target: 2 },
        { key: "turn_left", label: "Turn your head left", target: 1 },
        { key: "turn_right", label: "Turn your head right", target: 1 },
        { key: "look_up", label: "Look up", target: 1 }
    ].sort(() => Math.random() - 0.5);

    let challengeIndex = 0;
    let currentHits = 0;
    let previousBlink = false;
    let stream = null;
    let busy = false;
    let verified = false;

    document.addEventListener("DOMContentLoaded", startVerification);

    async function startVerification() {
        try {
            stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: "user" },
                audio: false
            });
            video.srcObject = stream;
            status.textContent = "AI active";
            setChallengeText();
            window.setInterval(tick, 650);
        } catch (error) {
            status.textContent = "Camera blocked";
            guide.textContent = "Camera permission required";
            window.showToast?.("Camera blocked", "Allow webcam access to verify identity.", "danger");
        }
    }

    async function tick() {
        if (busy || verified || !video.videoWidth) return;
        busy = true;
        const image = snapshot();
        const challenge = challenges[challengeIndex];
        try {
            const response = await window.secureFetch("/api/identity/verify", {
                method: "POST",
                body: JSON.stringify({ image, challenge: challenge.key, finalize: false })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Verification failed");
            renderResult(result, challenge);
            if (challengeComplete(result, challenge)) {
                challengeIndex += 1;
                currentHits = 0;
                previousBlink = false;
                if (challengeIndex >= challenges.length) {
                    await finalizeVerification();
                } else {
                    setChallengeText();
                }
            }
        } catch (error) {
            guide.textContent = error.message || "Verification issue";
        } finally {
            busy = false;
        }
    }

    async function finalizeVerification() {
        const image = snapshot();
        const response = await window.secureFetch("/api/identity/verify", {
            method: "POST",
            body: JSON.stringify({ image, finalize: true })
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Final verification failed");
        renderResult(result, null);
        if (!result.verified) {
            instruction.textContent = "Verification failed";
            detail.textContent = result.comparison?.message || "Registered face did not match.";
            status.textContent = "Blocked";
            setRule(rules.match, false);
            return;
        }
        verified = true;
        status.textContent = "Identity verified";
        instruction.textContent = "Identity verified";
        detail.textContent = "You may continue to device check before the exam.";
        continueButton.classList.remove("disabled");
        continueButton.removeAttribute("aria-disabled");
        stream?.getTracks().forEach((track) => track.stop());
        if (window.FACE_VERIFICATION_REDIRECT) {
            window.setTimeout(() => {
                window.location.href = window.FACE_VERIFICATION_REDIRECT;
            }, 1400);
        }
    }

    function snapshot() {
        const width = 640;
        const height = Math.round((video.videoHeight / video.videoWidth) * width) || 480;
        canvas.width = width;
        canvas.height = height;
        canvas.getContext("2d").drawImage(video, 0, 0, width, height);
        return canvas.toDataURL("image/jpeg", 0.8);
    }

    function renderResult(result, challenge) {
        const quality = result.quality || {};
        const metrics = quality.metrics || {};
        const matchConfidence = Number(result.confidence || result.comparison?.confidence || 0);
        guide.textContent = quality.guidance || quality.message || "Hold steady";
        confidence.textContent = `${Math.round(matchConfidence)}%`;
        progress.textContent = `${Math.min(challengeIndex, challenges.length)}/${challenges.length}`;
        setRule(rules.face, metrics.face_count === 1);
        setRule(rules.match, Boolean(result.comparison?.matched));
        setRule(rules.live, challenge ? currentHits >= challenge.target : Boolean(result.verified));
        setRule(rules.quality, Number(quality.confidence || 0) >= 70);
        drawFaceBox(quality.face_box);
    }

    function challengeComplete(result, challenge) {
        const passed = Boolean(result.quality?.challenge_passed);
        if (challenge.key === "blink") {
            if (passed && !previousBlink) currentHits += 1;
            previousBlink = passed;
        } else if (passed) {
            currentHits += 1;
        }
        progress.textContent = `${challengeIndex}/${challenges.length}`;
        detail.textContent = `${Math.min(currentHits, challenge.target)}/${challenge.target} confirmed`;
        return currentHits >= challenge.target && Boolean(result.comparison?.matched);
    }

    function setChallengeText() {
        const challenge = challenges[challengeIndex];
        instruction.textContent = challenge.label;
        detail.textContent = "Keep your face visible while completing the action.";
        progress.textContent = `${challengeIndex}/${challenges.length}`;
        setRule(rules.live, false);
    }

    function setRule(node, passed) {
        if (!node) return;
        node.classList.toggle("ok", Boolean(passed));
        node.classList.toggle("warn", !passed);
    }

    function drawFaceBox(box) {
        if (!box || !video.videoWidth) {
            faceBox.style.opacity = "0";
            return;
        }
        const scaleX = video.clientWidth / canvas.width;
        const scaleY = video.clientHeight / canvas.height;
        faceBox.style.opacity = "1";
        faceBox.style.left = `${video.clientWidth - ((box.x + box.width) * scaleX)}px`;
        faceBox.style.top = `${box.y * scaleY}px`;
        faceBox.style.width = `${box.width * scaleX}px`;
        faceBox.style.height = `${box.height * scaleY}px`;
    }
})();
