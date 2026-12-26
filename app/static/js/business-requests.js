// Check who asks for a business: make a code, approve or reject.

/** Return the answer, or throw an error with a text for the admin. */
const send = async (article, step, values) => {
  let response;

  try {
    response = await fetch(
      `/api/v1/admin/business-requests/${article.dataset.request}/${step}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // The version makes sure that this is the request that was read.
        body: JSON.stringify({
          ...values,
          version: Number(article.dataset.version),
        }),
        signal: AbortSignal.timeout(10_000),
      }
    );
  } catch {
    throw new Error("Check your connection and try again.");
  }

  const result = await response.json().catch(() => null);

  if (!response.ok) {
    throw new Error(result?.error?.message || "This didn’t work. Try again.");
  }

  return result;
};

const readForm = (form) =>
  Object.fromEntries(
    [...new FormData(form)].map(([name, value]) => [
      name,
      ["latitude", "longitude"].includes(name) ? Number(value) : value,
    ])
  );

const showCode = (article, { code, version }) => {
  const line = article.querySelector("[data-code]");
  const strong = document.createElement("strong");

  // It can't be shown again, so the page stays as it is.
  article.dataset.version = version;
  strong.textContent = code;
  line.replaceChildren(
    "Tell the owner this code: ",
    strong,
    ". It is shown only now, and works for 7 days."
  );
  article.querySelector("[data-state]").textContent = "The business has a code";
  article.querySelector("[data-step=code] button").textContent =
    "Make a new code";
};

for (const article of document.querySelectorAll("[data-request]")) {
  const problem = article.querySelector("[role=alert]");
  const buttons = article.querySelectorAll("button");

  for (const form of article.querySelectorAll("form")) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      problem.textContent = "";
      buttons.forEach((button) => (button.disabled = true));

      try {
        const { step } = form.dataset;
        const result = await send(article, step, readForm(form));

        if (step === "code") {
          showCode(article, result);
        } else {
          window.location.reload();
          return;
        }
      } catch (error) {
        problem.textContent = error.message;
      }

      buttons.forEach((button) => (button.disabled = false));
    });
  }
}
