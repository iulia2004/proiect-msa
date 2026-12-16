// Flauna camera: live viewfinder, gallery picker, preview and upload for plant scans / pet identification.
(() => {
  const MAX_SIDE = 2048;
  const $ = (id) => document.getElementById(id);
  const root = $("cam");
  const video = $("cam-video");
  const preview = $("cam-preview");
  const shutter = $("cam-shutter");
  const flip = $("cam-flip");
  const toast = $("cam-toast");

  const MODES = {
    plant: { url: root.dataset.plantUrl, hint: "Center the plant in the frame", send: "Analyze plant", title: "Scan a plant" },
    pet: { url: root.dataset.petUrl, hint: "Center the pet in the frame", send: "Identify pet", title: "Identify a pet" },
  };

  let mode = root.dataset.mode === "pet" ? "pet" : "plant";
  let facing = "environment";
  let stream = null;
  let photo = null; // Blob waiting to be sent
  let previewUrl = null;
  let toastTimer = null;

  // ---------- helpers ----------
  function showToast(text) {
    toast.textContent = text;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 6000);
  }
  if (!toast.hidden) toastTimer = setTimeout(() => { toast.hidden = true; }, 6000);

  function toJpeg(source, width, height) {
    const scale = Math.min(1, MAX_SIDE / Math.max(width, height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
    return new Promise((resolve, reject) => {
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("toBlob failed"))), "image/jpeg", 0.85);
    });
  }

  // ---------- mode (plant / pet) ----------
  function setMode(next) {
    mode = next;
    root.dataset.mode = mode;
    document.querySelectorAll(".cam__mode").forEach((b) => {
      const active = b.dataset.mode === mode;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", active);
    });
    $("cam-hint").textContent = MODES[mode].hint;
    $("cam-send-label").textContent = MODES[mode].send;
    $("cam-where").hidden = mode !== "plant";
    document.title = `${MODES[mode].title} · Flauna`;
    try { history.replaceState(null, "", MODES[mode].url); } catch (_) { /* e.g. opened from file:// */ }
  }
  document.querySelectorAll(".cam__mode").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));

  // ---------- live camera ----------
  function stopCamera() {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null;
    shutter.disabled = true;
  }

  function showFallback(text) {
    $("cam-fallback-text").textContent = text;
    $("cam-fallback").hidden = false;
    $("cam-guide").hidden = true;
  }

  async function startCamera() {
    stopCamera();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showFallback(window.isSecureContext
        ? "This browser cannot open the camera here."
        : "The live camera needs a secure (https) connection.");
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facing }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
    } catch (err) {
      console.warn("Camera unavailable", err);
      showFallback(err && err.name === "NotAllowedError"
        ? "Camera access was blocked. Allow it in your browser settings, or use the options below."
        : "No camera was found on this device.");
      return;
    }
    $("cam-fallback").hidden = true;
    $("cam-guide").hidden = false;
    video.srcObject = stream;
    const settings = stream.getVideoTracks()[0].getSettings();
    video.classList.toggle("is-mirrored", settings.facingMode === "user");
    try { await video.play(); } catch (_) { /* autoplay is allowed for muted video */ }
    shutter.disabled = false;
    const devices = await navigator.mediaDevices.enumerateDevices();
    const cameras = devices.filter((d) => d.kind === "videoinput").length;
    flip.hidden = cameras < 2;
    $("cam-flip-spacer").hidden = cameras >= 2;
  }

  flip.addEventListener("click", () => {
    facing = facing === "environment" ? "user" : "environment";
    startCamera();
  });

  shutter.addEventListener("click", async () => {
    if (!stream || !video.videoWidth) return;
    try {
      showPreview(await toJpeg(video, video.videoWidth, video.videoHeight));
    } catch (err) {
      console.error(err);
      showToast("Could not take the photo. Please try again.");
    }
  });

  // ---------- gallery / native camera ----------
  async function useFile(input) {
    const file = input.files && input.files[0];
    input.value = "";
    if (!file) return;
    try {
      const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
      try {
        showPreview(await toJpeg(bitmap, bitmap.width, bitmap.height));
      } finally {
        bitmap.close();
      }
    } catch (err) {
      console.error(err);
      showToast("Could not read this photo. Try a JPG, PNG or WebP image.");
    }
  }
  $("cam-file").addEventListener("change", (e) => useFile(e.target));
  $("cam-native").addEventListener("change", (e) => useFile(e.target));

  // ---------- review ----------
  function showPreview(blob) {
    photo = blob;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = URL.createObjectURL(blob);
    preview.src = previewUrl;
    preview.hidden = false;
    video.hidden = true;
    $("cam-guide").hidden = true;
    $("cam-fallback").hidden = true;
    $("cam-shoot").hidden = true;
    $("cam-review").hidden = false;
    $("cam-where").hidden = mode !== "plant";
    $("cam-hint").hidden = true;
    stopCamera();
  }

  $("cam-retake").addEventListener("click", () => {
    photo = null;
    preview.hidden = true;
    video.hidden = false;
    $("cam-review").hidden = true;
    $("cam-shoot").hidden = false;
    $("cam-hint").hidden = false;
    startCamera();
  });

  $("cam-send").addEventListener("click", async () => {
    if (!photo) return;
    const data = new FormData();
    data.append("photo", photo, "photo.jpg");
    if (mode === "plant") {
      data.append("name", "");
      data.append("location", document.querySelector('input[name="location"]:checked').value);
    }
    $("cam-busy").hidden = false;
    $("cam-send").disabled = true;
    $("cam-retake").disabled = true;
    try {
      const res = await fetch(MODES[mode].url, {
        method: "POST",
        body: data,
        credentials: "same-origin",
        headers: { "X-CSRFToken": root.dataset.csrf, "X-Camera": "1" },
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok && json.url) {
        window.location.href = json.url;
        return;
      }
      showToast(json.error || "Something went wrong. Please try again.");
    } catch (err) {
      console.error(err);
      showToast("Connection problem. Check your internet and try again.");
    }
    $("cam-busy").hidden = true;
    $("cam-send").disabled = false;
    $("cam-retake").disabled = false;
  });

  // ---------- close ----------
  $("cam-close").addEventListener("click", (e) => {
    const ref = document.referrer;
    if (ref && new URL(ref).origin === location.origin && history.length > 1) {
      e.preventDefault();
      history.back();
    }
  });

  // Release the camera when the page is hidden (tab switch, app in background) and resume after.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stopCamera();
    else if (!photo) startCamera();
  });
  window.addEventListener("pagehide", stopCamera);
  window.addEventListener("pageshow", (e) => { if (e.persisted && !photo) startCamera(); });

  setMode(mode);
  startCamera();
})();
