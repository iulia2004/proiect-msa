// Flauna front-end helpers: service worker registration + Web Push subscription
const PHOTO_MAX_SIDE = 2048;
const PHOTO_COMPRESSION_THRESHOLD = 1_500_000;

function resizePhoto(bitmap) {
  const scale = Math.min(1, PHOTO_MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const width = Math.round(bitmap.width * scale);
  const height = Math.round(bitmap.height * scale);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) {
    bitmap.close();
    return Promise.reject(new Error("Could not prepare the photo."));
  }
  try {
    context.drawImage(bitmap, 0, 0, width, height);
  } finally {
    bitmap.close();
  }

  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Could not prepare the photo."));
    }, "image/jpeg", 0.85);
  });
}

function formatFileSize(bytes) {
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

document.querySelectorAll('input[type="file"][accept*="image"]').forEach((input) => {
  const status = document.createElement("p");
  status.className = "photo-status";
  status.setAttribute("aria-live", "polite");
  input.insertAdjacentElement("afterend", status);

  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) {
      status.textContent = "";
      input.setCustomValidity("");
      return;
    }

    input.setCustomValidity("Please wait while the photo is being prepared.");
    status.classList.remove("photo-status--error");
    status.textContent = "Preparing the photo for upload…";
    try {
      const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
      const needsResize = file.size > PHOTO_COMPRESSION_THRESHOLD
        || Math.max(bitmap.width, bitmap.height) > PHOTO_MAX_SIDE
        || file.type !== "image/jpeg";
      if (!needsResize) {
        bitmap.close();
        status.textContent = "The photo is ready to upload.";
        input.setCustomValidity("");
        return;
      }

      const blob = await resizePhoto(bitmap);
      const compressed = new File([blob], `${file.name.replace(/\.[^.]+$/, "")}.jpg`, {
        type: "image/jpeg",
        lastModified: Date.now(),
      });
      const files = new DataTransfer();
      files.items.add(compressed);
      input.files = files.files;
      status.textContent = `Photo optimized: ${formatFileSize(file.size)} → ${formatFileSize(compressed.size)}.`;
      input.setCustomValidity("");
    } catch (error) {
      console.error("Photo preparation failed", error);
      status.classList.add("photo-status--error");
      status.textContent = "Could not read this photo. Try a JPG, PNG or WebP.";
      input.setCustomValidity("Choose a JPG, PNG or WebP photo that can be opened.");
    }
  });
});

// Show / hide password: an eye button inside every password field.
const EYE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c4.36 0 8.07 2.73 9.94 6.65a1 1 0 0 1 0 .7 10.8 10.8 0 0 1-1.44 2.49"/><path d="M14.08 14.16a3 3 0 0 1-4.24-4.24"/><path d="M17.48 17.5A10.75 10.75 0 0 1 2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 4.45-5.14"/><path d="m2 2 20 20"/></svg>';

document.querySelectorAll('input[type="password"]').forEach((input) => {
  const wrap = document.createElement("span");
  wrap.className = "password-field";
  input.parentNode.insertBefore(wrap, input);
  wrap.appendChild(input);

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "password-toggle";
  const render = (visible) => {
    toggle.innerHTML = visible ? EYE_OFF : EYE;
    toggle.setAttribute("aria-label", visible ? "Hide password" : "Show password");
    toggle.title = visible ? "Hide password" : "Show password";
    toggle.setAttribute("aria-pressed", String(visible));
  };
  render(false);
  toggle.addEventListener("click", () => {
    const visible = input.type === "password";
    input.type = visible ? "text" : "password";
    render(visible);
    input.focus({ preventScroll: true });
  });
  wrap.appendChild(toggle);
  // Hide it again on submit, so the browser treats it as a password (e.g. when offering to save it).
  if (input.form) input.form.addEventListener("submit", () => { input.type = "password"; render(false); });
});

function urlBase64ToUint8Array(b64) {
  const padding = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + padding).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

async function enablePush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    alert("This browser does not support push notifications. On iPhone, first add the app to your Home Screen (Share → Add to Home Screen) and open it from there.");
    return;
  }
  const key = document.body.dataset.vapid;
  if (!key) {
    alert("The VAPID keys are not set in the .env file (see README, step 3).");
    return;
  }
  const perm = await Notification.requestPermission();
  if (perm !== "granted") {
    alert("You blocked notifications. You can allow them in your browser settings for this site.");
    return;
  }
  try {
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(key),
      });
    }
    const r = await fetch("/push/subscribe/", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": document.body.dataset.csrf },
      body: JSON.stringify(sub.toJSON()),
    });
    alert(r.ok ? "Notifications are now enabled on this device." : "Error while saving the subscription.");
  } catch (e) {
    alert("Could not enable notifications: " + e);
  }
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch((e) => console.warn("SW registration failed", e));
}
