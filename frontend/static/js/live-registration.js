(function () {
    const guide = document.getElementById("registerFaceGuide");
    const confidence = document.getElementById("faceCaptureConfidence");
    const captureButton = document.getElementById("captureLiveFace");
    const hiddenImage = document.getElementById("capturedFaceImage");
    const submitButton = document.getElementById("createAccountBtn");
    const form = document.getElementById("liveRegisterForm");
    const photoInput = document.getElementById("profilePhotoInput");
    const photoState = document.getElementById("profilePhotoState");
    const previewContainer = document.getElementById("profilePhotoPreviewContainer");
    const previewImage = document.getElementById("profilePhotoPreview");
    const rules = {
        one: document.getElementById("faceRuleOne"),
        visible: document.getElementById("faceRuleCenter"),
        light: document.getElementById("faceRuleLight"),
        blur: document.getElementById("faceRuleBlur")
    };

    if (!form || !photoInput || !hiddenImage) return;

    photoInput.addEventListener("change", handlePhotoUpload);
    form.addEventListener("submit", (event) => {
        const passwordInput = document.getElementById("passwordInput");
        const confirmPasswordInput = document.getElementById("confirmPasswordInput");
        if (passwordInput && confirmPasswordInput && passwordInput.value !== confirmPasswordInput.value) {
            event.preventDefault();
            window.showToast?.("Passwords mismatch", "Please make sure your password and confirm password fields match exactly.", "warning");
            return;
        }
        if (!hiddenImage.value) {
            event.preventDefault();
            window.showToast?.("Profile photo required", "Upload a clear profile photo with one visible face before creating the account.", "warning");
        }
    });

    async function handlePhotoUpload(event) {
        const file = event.target.files?.[0];
        resetValidation();
        if (!file) return;

        try {
            const imageData = await fileToDataUrl(file);
            previewContainer.hidden = false;
            previewImage.src = imageData;
            if (photoState) photoState.textContent = "Validating photo";
            guide.textContent = "Validating profile photo";
            captureButton.disabled = true;

            const response = await window.secureFetch("/api/auth/face-validate", {
                method: "POST",
                body: JSON.stringify({ image: imageData })
            });
            const result = await response.json().catch(() => ({ error: "Invalid JSON response from server." }));
            console.debug("Face validation response:", response.status, result);
            if (!response.ok) throw new Error(result.error || result.message || "Face validation failed");

            renderValidation(result);
            if (!result.valid) {
                if (photoState) photoState.textContent = result.message || "Photo validation failed";
                throw new Error(result.message || "Please upload a clearer profile photo.");
            }

            hiddenImage.value = imageData;
            submitButton.disabled = false;
            captureButton.disabled = false;
            captureButton.classList.remove("btn-ghost");
            captureButton.classList.add("btn-success");
            guide.textContent = "Profile photo validated";
            if (photoState) photoState.textContent = "Photo validated";
        } catch (error) {
            console.error("Face validation error:", error);
            hiddenImage.value = "";
            submitButton.disabled = true;
            captureButton.disabled = true;
            guide.textContent = "Upload a clear profile photo";
            if (photoState) photoState.textContent = "Photo not accepted";
            window.showToast?.("Invalid profile photo", error.message || "Please upload a clear image with one visible face.", "warning");
        }
    }

    function renderValidation(result) {
        const metrics = result.metrics || {};
        const visibility = Number(metrics.visibility || 0);
        const brightness = Number(metrics.brightness || 0);
        const blurScore = Number(metrics.blur_score || metrics.blur || 0);
        confidence.textContent = `${Math.round(Number(result.confidence || 0))}%`;
        setRule(rules.one, metrics.face_count === 1);
        setRule(rules.visible, visibility >= 65);
        setRule(rules.light, brightness >= 35);
        setRule(rules.blur, blurScore >= 25);
    }

    function resetValidation() {
        hiddenImage.value = "";
        submitButton.disabled = true;
        captureButton.disabled = true;
        if (previewContainer) previewContainer.hidden = true;
        if (previewImage) previewImage.removeAttribute("src");
        if (photoState) photoState.textContent = "Validating photo";
        captureButton.classList.add("btn-ghost");
        captureButton.classList.remove("btn-success");
        confidence.textContent = "0%";
        Object.values(rules).forEach((node) => node?.classList.remove("ok", "warn"));
    }

    function setRule(node, passed) {
        if (!node) return;
        node.classList.toggle("ok", Boolean(passed));
        node.classList.toggle("warn", !passed);
    }

    function fileToDataUrl(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = () => reject(new Error("Unable to read the selected image."));
            reader.readAsDataURL(file);
        });
    }
})();
