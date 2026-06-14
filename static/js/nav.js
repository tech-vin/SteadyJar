const userMenuTrigger = document.querySelector("#user-menu-trigger");
const userMenuDropdown = document.querySelector("#user-menu-dropdown");
const logoutButton = document.querySelector("#logout-button");

if (userMenuTrigger && userMenuDropdown) {
  userMenuTrigger.addEventListener("click", () => {
    const isOpen = !userMenuDropdown.hidden;
    userMenuDropdown.hidden = isOpen;
    userMenuTrigger.setAttribute("aria-expanded", String(!isOpen));
  });

  document.addEventListener("click", (event) => {
    if (!event.target.closest(".user-menu")) {
      userMenuDropdown.hidden = true;
      userMenuTrigger.setAttribute("aria-expanded", "false");
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      userMenuDropdown.hidden = true;
      userMenuTrigger.setAttribute("aria-expanded", "false");
    }
  });
}

if (logoutButton) {
  logoutButton.addEventListener("click", async () => {
    logoutButton.disabled = true;
    try {
      await window.api.post("/api/auth/logout");
    } catch {
      // Ignore errors here — redirect to the login page regardless.
    }
    window.location.href = "/login";
  });
}
