(() => {
  "use strict";
  const previews = new WeakMap();
  const maxBytes = 8 * 1024 * 1024;
  const imageTypes = new Set(["image/jpeg", "image/png", "image/webp"]);

  document.addEventListener("change", (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.matches("[data-catalog-photo-upload]")) return;
    const scope = input.closest(".inline-related") || input.closest("form");
    const preview = scope?.querySelector("[data-photo-preview]");
    const image = preview?.querySelector("img");
    const status = preview?.querySelector("[data-photo-status]");
    if (!preview || !image || !status) return;
    const previous = previews.get(input);
    if (previous) URL.revokeObjectURL(previous);
    previews.delete(input);
    const saved = image.dataset.savedSrc;
    const reset = () => {
      if (saved) image.src = saved;
      else image.removeAttribute("src");
      image.hidden = !saved;
      preview.classList.toggle("is-empty", !saved);
      preview.classList.remove("has-error");
      status.textContent = saved ? "Foto guardada" : "Elegí una foto para ver la vista previa.";
    };
    reset();
    const file = input.files?.[0];
    if (!file) return;
    if (file.size > maxBytes || (file.type && !imageTypes.has(file.type))) {
      preview.classList.add("has-error");
      status.textContent = "Seleccioná un JPG, PNG o WebP de hasta 8 MB.";
      return;
    }
    const url = URL.createObjectURL(file);
    previews.set(input, url);
    image.src = url;
    image.hidden = false;
    preview.classList.remove("is-empty");
    status.textContent = "Vista previa sin guardar · " + file.name;
  });
})();
