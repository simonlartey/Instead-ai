// Ask to manage a business, and follow what happens with the request.

const REQUESTS = "/api/v1/me/business-requests";

const NEWS = {
  waiting: "Waiting for us. We will contact the business.",
  checking:
    "We gave a code to the business. Ask for it there and enter it here.",
  confirmed: "The code was right. We are looking at your request.",
  approved: "Approved. You are the owner.",
  rejected: "Not approved.",
  withdrawn: "You took this back.",
};
const OPEN = ["waiting", "checking", "confirmed"];

const page = document.querySelector("main");
const news = page.querySelector("[data-news]");
const found = page.querySelector("[data-found]");
const own = page.querySelector("[data-own]");
const findForm = page.querySelector("[data-find]");
const newForm = page.querySelector("[data-new]");
const matches = page.querySelector("[data-matches]");

/** Return the answer, or throw an error with a text for the person. */
const call = async (path, body) => {
  let response;

  try {
    response = await fetch(`${REQUESTS}${path}`, {
      ...(body && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
      signal: AbortSignal.timeout(10_000),
    });
  } catch {
    throw new Error("Check your connection and try again.");
  }

  const result = await response.json().catch(() => null);

  if (!response.ok) {
    throw new Error(
      response.status === 429
        ? "That was often. Wait a little and try again."
        : result?.error?.message || "This didn’t work. Try again."
    );
  }

  return result;
};

/** Make an element. Text is never read as HTML. */
const make = (tag, values = {}, ...children) => {
  const element = Object.assign(document.createElement(tag), values);
  element.append(...children);

  return element;
};

/** Run once at a time, and say below what went wrong. */
const run = async (button, problem, work) => {
  button.disabled = true;
  problem.textContent = "";

  try {
    await work();
  } catch (error) {
    problem.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};

const makeProblem = () => {
  const problem = make("p", { className: "problem" });
  problem.setAttribute("role", "alert");

  return problem;
};

const makeCodeForm = (item, problem) => {
  const input = make("input", {
    name: "code",
    maxLength: 20,
    required: true,
    autocomplete: "off",
    spellcheck: false,
  });
  const button = make("button", { type: "submit" }, "Confirm");
  const form = make(
    "form",
    { className: "choices" },
    make("label", {}, "Code from the business", input),
    button
  );

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run(button, problem, async () => {
      await call(`/${item.id}/code`, { code: input.value });
      await showRequests(NEWS.confirmed);
    });
  });

  return form;
};

const makeRequest = (item) => {
  const problem = makeProblem();
  const article = make(
    "article",
    { className: "offer" },
    make("h3", {}, item.name)
  );
  const isOver = item.state === "checking" && !item.can_enter_code;

  article.append(
    make(
      "p",
      {},
      isOver
        ? "The code can’t be used any more. We will give the business a new one."
        : NEWS[item.state]
    )
  );

  if (item.reason) {
    article.append(make("p", {}, `Why: ${item.reason}`));
  }

  if (item.state === "approved") {
    article.append(
      make(
        "a",
        { href: `${page.dataset.portal}/${item.business_id}` },
        "Open the business portal"
      )
    );
  }

  if (item.can_enter_code) {
    article.append(makeCodeForm(item, problem));
  }

  if (OPEN.includes(item.state)) {
    const button = make(
      "button",
      { type: "button", className: "second" },
      "Take it back"
    );
    button.setAttribute("aria-label", `Take back the request for ${item.name}`);
    button.addEventListener("click", () =>
      run(button, problem, async () => {
        await call(`/${item.id}/withdraw`, {});
        await showRequests(NEWS.withdrawn);
      })
    );
    article.append(make("div", { className: "choices" }, button));
  }

  article.append(problem);

  return article;
};

const showRequests = async (text = "") => {
  const { requests } = await call("");

  own.hidden = requests.length === 0;
  own
    .querySelector("[data-requests]")
    .replaceChildren(...requests.map(makeRequest));
  news.textContent = text;
};

/** Send a request. The same one twice is one, also after a lost answer. */
const ask = async (values) => {
  const key = JSON.stringify(values);

  if (ask.key !== key) {
    ask.key = key;
    ask.id = crypto.randomUUID();
  }

  await call("", { ...values, request_id: ask.id });
  ask.key = null;
  matches.replaceChildren();
  found.textContent = "";
  newForm.hidden = true;
  newForm.reset();
  findForm.reset();
  await showRequests("We have your request. You can follow it here.");
  own.scrollIntoView();
};

const makeMatch = (business) => {
  const problem = makeProblem();
  const article = make(
    "article",
    { className: "offer" },
    make("h3", {}, business.name)
  );

  if (business.has_owner) {
    article.append(
      make(
        "p",
        {},
        "This business has an owner. Ask them to add you under “Your team”."
      )
    );

    return article;
  }

  const button = make("button", { type: "button" }, "This is my business");
  button.setAttribute("aria-label", `${business.name} is my business`);
  button.addEventListener("click", () =>
    run(button, problem, () => ask({ business_id: business.id }))
  );
  article.append(make("div", { className: "choices" }, button), problem);

  return article;
};

findForm?.addEventListener("submit", (event) => {
  event.preventDefault();
  const problem = page.querySelector("[data-find-problem]");

  run(findForm.querySelector("button"), problem, async () => {
    const { businesses } = await call(
      `/matches?${new URLSearchParams(new FormData(findForm))}`
    );

    matches.replaceChildren(...businesses.map(makeMatch));
    newForm.hidden = false;
    newForm.querySelector("h2").textContent = businesses.length
      ? "Is it not in the list? Add it"
      : "We don’t know it yet. Add it";
    found.textContent =
      businesses.length === 1
        ? "We found 1 business."
        : `We found ${businesses.length} businesses.`;
  });
});

newForm?.addEventListener("submit", (event) => {
  event.preventDefault();

  run(
    newForm.querySelector("button"),
    newForm.querySelector("[role=alert]"),
    () =>
      ask({
        community_id: Number(findForm.elements.community_id.value),
        name: findForm.elements.name.value,
        address: newForm.elements.address.value,
        message: newForm.elements.message.value,
      })
  );
});

showRequests().catch((error) => {
  news.textContent = error.message;
});
