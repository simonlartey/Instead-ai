// Owners and guests who use the app at the same time. "python3 -m loadtest"
// starts it. Each person has an account and asks for something every 0.6
// seconds, which is close to the most that the limits of the app allow.
import http from "k6/http";
import { sleep } from "k6";
import exec from "k6/execution";

const URL = __ENV.APP_URL;
const PEOPLE = Number(__ENV.PEOPLE);
const SECONDS = Number(__ENV.SECONDS);
const PAUSE = Number(__ENV.PAUSE || 0.6);
const WARM_UP = 5;
// "python3 -m loadtest" puts them above this script.
const { owners, guests } = WHO;

// The pages of the business portal, for which there is a goal.
const OWNER = [
  ["opportunities", (me) => `/api/v1/businesses/${me.business}/opportunities`],
  ["opportunity", (me) => `/api/v1/businesses/${me.business}/opportunities/${me.need}`],
  ["offers", (me) => `/api/v1/businesses/${me.business}/offers`],
  ["catalog", (me) => `/api/v1/businesses/${me.business}/catalog`],
  ["team", (me) => `/api/v1/businesses/${me.business}/members`],
];
const GUEST = [
  ["dashboard", () => "/dashboard"],
  ["my_needs", () => "/api/v1/me/needs"],
  ["my_offers", () => "/api/v1/me/offers"],
  ["claim", (me) => `/api/v1/me/offers/${me.offer}/claims`],
  ["my_messages", () => "/api/v1/me/messages"],
  ["dashboard", () => "/dashboard"],
  ["my_needs", () => "/api/v1/me/needs"],
  ["my_offers", () => "/api/v1/me/offers"],
  ["claim", (me) => `/api/v1/me/offers/${me.offer}/claims`],
  ["my_messages", () => "/api/v1/me/messages"],
  // The app allows 10 a minute. The places are invented and Google is not
  // asked, so this measures only our part of a search.
  ["search", () => "/api/v1/search"],
];

const run = (phase, startTime, duration) => ({
  executor: "constant-vus",
  vus: PEOPLE,
  startTime,
  duration,
  gracefulStop: "10s",
  tags: { phase },
});

// k6 shows the numbers of a group only if there is a limit for it.
const thresholds = {};
const watch = (tags) => {
  thresholds[`http_req_duration{${tags}}`] = ["max>=0"];
  thresholds[`http_req_failed{${tags}}`] = ["rate>=0"];
};

watch("phase:measured");
["portal", "people"].forEach((part) => watch(`phase:measured,part:${part}`));
[...OWNER, ...GUEST].forEach(([page]) => watch(`phase:measured,page:${page}`));

export const options = {
  scenarios: {
    warm_up: run("warm_up", "0s", `${WARM_UP}s`),
    measured: run("measured", `${WARM_UP + 1}s`, `${SECONDS}s`),
  },
  thresholds,
  summaryTrendStats: ["count", "avg", "p(50)", "p(95)", "p(99)", "max"],
  // A connection for each person, as browsers have.
  noConnectionReuse: false,
};

export default function () {
  const number = (exec.vu.idInTest - 1) % PEOPLE;
  const isOwner = number % 2 === 0;
  const me = (isOwner ? owners : guests)[Math.floor(number / 2)];
  const pages = isOwner ? OWNER : GUEST;
  const [page, path] = pages[(exec.vu.iterationInScenario + number) % pages.length];
  const params = {
    headers: { Cookie: me.cookie, "Content-Type": "application/json" },
    tags: { page, part: isOwner ? "portal" : "people", name: page },
    timeout: "30s",
  };

  // Not everybody starts in the same moment.
  if (exec.vu.iterationInScenario === 0) {
    sleep(Math.random() * PAUSE);
  }

  const started = Date.now();

  if (page === "claim") {
    // The first one takes a place. The others get the same place again.
    http.post(URL + path(me), JSON.stringify({ request_id: crypto.randomUUID() }), params);
  } else if (page === "search") {
    http.post(URL + path(me), JSON.stringify({ query: "a quiet cafe with wifi" }), params);
  } else {
    http.get(URL + path(me), params);
  }

  sleep(Math.max(0, PAUSE - (Date.now() - started) / 1000));
}

export function handleSummary(data) {
  return { stdout: JSON.stringify(data.metrics) };
}
