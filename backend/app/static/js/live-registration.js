(function () {
    const video = document.getElementById("registerFaceVideo");
    const canvas = document.getElementById("registerFaceCanvas");
    const guide = document.getElementById("registerFaceGuide");
    const confidence = document.getElementById("faceCaptureConfidence");
    const captureButton = document.getElementById("captureLiveFace");
    const hiddenImage = document.getElementById("capturedFaceImage");
    const submitButton = document.getElementById("createAccountBtn");
    const form = document.getElementById("liveRegisterForm");
    const photoInput = document.getElementById("profilePhotoInput");
    const previewContainer = document.getElementById("profilePhotoPreviewContainer");
    const previewImage = document.getElementById("profilePhotoPreview");
    const faceBox = document.getElementById("registerFaceBox");
    const rules = {
        one: document.getElementById("faceRuleOne"),
        center: document.getElementById("faceRuleCenter"),
        light: document.getElementById("faceRuleLight"),
        blur: document.getElementById("faceRuleBlur")
    };

    if (!video || !canvas || !form) return;

    let stream = null;
    let latestImage = "";
    let latestValid = false;
    let locked = false;

    document.addEventListener("DOMContentLoaded", startCamera);
    captureButton.addEventListener("click", captureFace);
    photoInput?.addEventListener("change", handlePhotoUpload);
    form.addEventListener("submit", (event) => {
        if (!hiddenImage.value) {
            event.preventDefault();
            window.showToast?.("Live face required", "Upload or capture a valid profile photo before creating the account.", "warning");
        }
    });

    async function startCamera() {
        try {
            stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: "user" },
                audio: false
            });
            video.srcObject = stream;
            guide.textContent = "Center your face";
            window.setInterval(validateFrame, 900);
        } catch (error) {
            guide.textContent = "Camera permission required";
            window.showToast?.("Camera blocked", "Allow webcam access to register.", "danger");
        }
    }

    async function handlePhotoUpload(event) {
        const file = event.target.files?.[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = async () => {
            if (!reader.result) return;
            previewContainer.hidden = false;
            previewImage.src = reader.result;
            latestImage = reader.result;
            await validateUploadedImage(latestImage);
        };
        reader.readAsDataURL(file);
    }

    async function validateUploadedImage(imageData) {
        locked = false;
        hiddenImage.value = "";
        submitButton.disabled = true;
        captureButton.disabled = true;
        try {
            const response = await window.secureFetch("/api/auth/face-validate", {
                method: "POST",
                body: JSON.stringify({ image: imageData })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Face validation failed");
            latestValid = Boolean(result.valid);
            renderValidation(result);
            if (latestValid) {
                hiddenImage.value = imageData;
                submitButton.disabled = false;
                guide.textContent = "Uploaded photo is valid. Ready to submit.";
            }
        } catch (error) {
            latestValid = false;
            guide.textContent = "Upload a clear profile photo.";
            window.showToast?.("Invalid upload", "Please pick a clear image with one visible face.", "warning");
        }
    }

    async function validateFrame() {
        if (locked || !video.videoWidth) return;
        latestImage = snapshot();
        try {
            const response = await window.secureFetch("/api/auth/face-validate", {
                method: "POST",
                body: JSON.stringify({ image: latestImage })
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Face validation failed");
            latestValid = Boolean(result.valid);
            renderValidation(result);
        } catch (error) {
            latestValid = false;
            guide.textContent = "AI validation unavailable";
            captureButton.disabled = true;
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

    function renderValidation(result) {
        const metrics = result.metrics || {};
        guide.textContent = result.valid ? "Ready to capture" : (result.guidance || result.message || "Align your face");
        confidence.textContent = `${Math.round(Number(result.confidence || 0))}%`;
        captureButton.disabled = !result.valid;
        setRule(rules.one, metrics.face_count === 1);
        setRule(rules.center, Number(metrics.center_offset || 1) <= 0.18);
        setRule(rules.light, Number(metrics.brightness || 0) >= 55);
        setRule(rules.blur, Number(metrics.blur_score || 0) >= 45);
        drawFaceBox(result.face_box);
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

    function captureFace() {
        if (!latestValid || !latestImage) return;
        locked = true;
        hiddenImage.value = latestImage;
        submitButton.disabled = false;
        captureButton.innerHTML = '<i class="bi bi-check2-circle"></i> Face Captured';
        captureButton.classList.remove("btn-ghost");
        captureButton.classList.add("btn-success");
        guide.textContent = "Live face locked";
        stream?.getTracks().forEach((track) => track.stop());
    }
})();
