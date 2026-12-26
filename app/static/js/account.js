// Deletes the account, after a second question.

const initializeAccountDeletion = () => {
  const dialog = document.querySelector("[data-delete-account-dialog]");

  if (!dialog) {
    return;
  }

  const message = dialog.querySelector("[data-dialog-message]");
  const [keep, confirm] = dialog.querySelectorAll("button");

  document
    .querySelector("[data-delete-account]")
    .addEventListener("click", () => {
      message.textContent = "";
      dialog.showModal();
    });
  keep.addEventListener("click", () => dialog.close());
  confirm.addEventListener("click", async () => {
    message.textContent = "";
    keep.disabled = confirm.disabled = true;

    try {
      const response = await fetch("/api/v1/account", {
        method: "DELETE",
        signal: AbortSignal.timeout(30_000),
      });

      // 401 means that an earlier try worked and its answer was lost.
      if (response.ok || response.status === 401) {
        // The location, and places that were saved only in this browser.
        window.localStorage.clear();
        window.location.assign("/");
        return;
      }

      const result = await response.json().catch(() => null);

      message.textContent =
        result?.error?.message || "This didn’t work. Try again.";
    } catch {
      message.textContent = "Check your connection and try again.";
    }

    keep.disabled = confirm.disabled = false;
    confirm.focus();
  });
};

initializeAccountDeletion();
