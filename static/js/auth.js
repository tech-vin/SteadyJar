const messageEl = document.querySelector("#form-message");
const loginForm = document.querySelector("#login-form");
const signupForm = document.querySelector("#signup-form");
const forgotPasswordForm = document.querySelector("#forgot-password-form");
const resetPasswordForm = document.querySelector("#reset-password-form");

function showMessage(message, type) {
  if (!messageEl) return;
  messageEl.textContent = message;
  messageEl.classList.remove("error", "success");
  messageEl.classList.add(type);
  messageEl.hidden = false;
}

if (loginForm) {
  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = loginForm.querySelector('button[type="submit"]');
    const email = document.querySelector("#email").value.trim();
    const password = document.querySelector("#password").value;

    submitButton.disabled = true;
    try {
      await window.api.post("/api/auth/login", { email, password });
      window.location.href = "/dashboard";
    } catch (err) {
      showMessage(err.message, "error");
      submitButton.disabled = false;
    }
  });
}

if (signupForm) {
  signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = signupForm.querySelector('button[type="submit"]');
    const name = document.querySelector("#name").value.trim();
    const email = document.querySelector("#email").value.trim();
    const password = document.querySelector("#password").value;
    const confirmPassword = document.querySelector("#confirm-password").value;

    if (password !== confirmPassword) {
      showMessage("Passwords do not match.", "error");
      return;
    }

    submitButton.disabled = true;
    try {
      await window.api.post("/api/auth/signup", { name, email, password });
      window.location.href = "/dashboard";
    } catch (err) {
      showMessage(err.message, "error");
      submitButton.disabled = false;
    }
  });
}

if (forgotPasswordForm) {
  forgotPasswordForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = forgotPasswordForm.querySelector('button[type="submit"]');
    const email = document.querySelector("#email").value.trim();

    submitButton.disabled = true;
    try {
      const result = await window.api.post("/api/auth/forgot-password", { email });
      showMessage(result.message, "success");
      forgotPasswordForm.reset();
    } catch (err) {
      showMessage(err.message, "error");
    } finally {
      submitButton.disabled = false;
    }
  });
}

if (resetPasswordForm) {
  resetPasswordForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = resetPasswordForm.querySelector('button[type="submit"]');
    const token = resetPasswordForm.dataset.token;
    const password = document.querySelector("#password").value;
    const confirmPassword = document.querySelector("#confirm-password").value;

    if (password !== confirmPassword) {
      showMessage("Passwords do not match.", "error");
      return;
    }

    submitButton.disabled = true;
    try {
      await window.api.post("/api/auth/reset-password", { token, password });
      showMessage("Password updated. Redirecting to log in...", "success");
      resetPasswordForm.reset();
      setTimeout(() => {
        window.location.href = "/login";
      }, 1500);
    } catch (err) {
      showMessage(err.message, "error");
      submitButton.disabled = false;
    }
  });
}
