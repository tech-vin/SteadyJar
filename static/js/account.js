const toast = document.querySelector("#toast");

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("error", Boolean(isError));
  toast.classList.add("show");
  clearTimeout(showToast.timeout);
  showToast.timeout = setTimeout(() => toast.classList.remove("show"), 2600);
}

function showMessage(element, message, type) {
  element.textContent = message;
  element.classList.remove("error", "success");
  element.classList.add(type);
  element.hidden = false;
}

function handleApiError(err, messageEl) {
  if (err.status === 401) {
    window.location.href = "/login";
    return;
  }
  showMessage(messageEl, err.message || "Something went wrong", "error");
}

const profileForm = document.querySelector("#profile-form");
const profileMessage = document.querySelector("#profile-message");

profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submitButton = profileForm.querySelector('button[type="submit"]');
  const name = document.querySelector("#profile-name").value.trim();
  const currency = document.querySelector("#profile-currency").value;

  submitButton.disabled = true;
  try {
    await window.api.put("/api/account", { name, currency });
    showMessage(profileMessage, "Profile updated.", "success");
    showToast("Profile updated");
  } catch (err) {
    handleApiError(err, profileMessage);
  } finally {
    submitButton.disabled = false;
  }
});

const passwordForm = document.querySelector("#password-form");
const passwordMessage = document.querySelector("#password-message");

passwordForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submitButton = passwordForm.querySelector('button[type="submit"]');
  const currentPassword = document.querySelector("#current-password").value;
  const newPassword = document.querySelector("#new-password").value;
  const confirmNewPassword = document.querySelector("#confirm-new-password").value;

  if (newPassword !== confirmNewPassword) {
    showMessage(passwordMessage, "New passwords do not match.", "error");
    return;
  }

  submitButton.disabled = true;
  try {
    await window.api.put("/api/account/password", { currentPassword, newPassword });
    passwordForm.reset();
    showMessage(passwordMessage, "Password updated.", "success");
    showToast("Password updated");
  } catch (err) {
    handleApiError(err, passwordMessage);
  } finally {
    submitButton.disabled = false;
  }
});

const deleteButton = document.querySelector("#delete-account-button");
const deleteMessage = document.querySelector("#delete-message");
const deletePasswordField = document.querySelector("#delete-password-field");
const deletePasswordInput = document.querySelector("#delete-password");

deleteButton.addEventListener("click", async () => {
  if (deletePasswordField.classList.contains("hidden")) {
    deletePasswordField.classList.remove("hidden");
    deletePasswordInput.focus();
    deleteButton.textContent = "Confirm deletion";
    return;
  }

  const password = deletePasswordInput.value;
  if (!password) {
    showMessage(deleteMessage, "Enter your password to confirm.", "error");
    return;
  }

  if (!confirm("Delete your account and all saved funds? This cannot be undone.")) return;

  deleteButton.disabled = true;
  try {
    await window.api.del("/api/account", { password });
    window.location.href = "/";
  } catch (err) {
    handleApiError(err, deleteMessage);
    deleteButton.disabled = false;
  }
});
