// Approve an offer of a real business, or send it back with a note.

const reviewOffer = async (article, action, note) => {
  const response = await fetch(
    `/api/v1/admin/offers/${article.dataset.offer}/${action}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // The version makes sure that this is the text that was read.
      body: JSON.stringify({ version: Number(article.dataset.version), note }),
      signal: AbortSignal.timeout(10_000),
    }
  );

  if (!response.ok) {
    const result = await response.json().catch(() => null);

    return result?.error?.message || "This didn’t work. Try again.";
  }

  return null;
};

for (const article of document.querySelectorAll("[data-offer]")) {
  const form = article.querySelector("form");
  const problem = article.querySelector("[role=alert]");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const action = event.submitter?.value ?? "send-back";
    const note = form.elements.note.value.trim();

    if (action === "send-back" && !note) {
      problem.textContent = "Say what they should change.";
      form.elements.note.focus();
      return;
    }

    for (const button of form.querySelectorAll("button")) {
      button.disabled = true;
    }

    problem.textContent = await reviewOffer(article, action, note).catch(
      () => "Check your connection and try again."
    );

    if (!problem.textContent) {
      window.location.reload();
      return;
    }

    for (const button of form.querySelectorAll("button")) {
      button.disabled = false;
    }
  });
}
