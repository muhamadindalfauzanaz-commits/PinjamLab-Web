"use strict";

const form = document.getElementById("auth-form");
const errorBox = document.getElementById("auth-error");
const successBox = document.getElementById("auth-success");
const submitButton = form.querySelector('button[type="submit"]');

if (successBox && new URLSearchParams(location.search).has("registered")) {
  successBox.hidden = false;
  history.replaceState(null, "", location.pathname);
}

document.getElementById("show-password").addEventListener("change", (event) => {
  for (const field of form.querySelectorAll('[name="password"], [name="confirmation"]')) {
    field.type = event.target.checked ? "text" : "password";
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submitButton.disabled) return;

  const mode = form.dataset.mode;
  const body = Object.fromEntries(new FormData(form));
  errorBox.hidden = true;
  submitButton.disabled = true;

  try {
    const response = await fetch('/api/auth/' + mode, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) {
      errorBox.textContent = result.error || "Permintaan gagal.";
      errorBox.hidden = false;
      return;
    }
    location.assign(mode === "register" ? "/login?registered=1" : "/");
  } catch {
    errorBox.textContent = "Server tidak dapat dihubungi. Silakan coba lagi.";
    errorBox.hidden = false;
  } finally {
    submitButton.disabled = false;
  }
});
