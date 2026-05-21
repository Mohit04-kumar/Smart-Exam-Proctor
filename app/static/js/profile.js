(function () {
    const input = document.getElementById("profileImageInput");
    const preview = document.getElementById("profilePreview");
    if (!input || !preview) return;
    input.addEventListener("change", () => {
        const file = input.files?.[0];
        if (!file) return;
        const url = URL.createObjectURL(file);
        if (preview.tagName === "IMG") {
            preview.src = url;
        } else {
            const image = document.createElement("img");
            image.id = "profilePreview";
            image.src = url;
            image.alt = "";
            preview.replaceWith(image);
        }
    });
})();
