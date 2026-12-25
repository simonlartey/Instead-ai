# 13. Build the business portal with React, and serve it from Flask

**Status:** Accepted, December 2026

## Problem
The dashboard for students is made of Jinja templates and one large JavaScript file. The portal has filters, pages of results and several states for each page. More forms follow with offers and claims.

## Decision
- **React and TypeScript, built with Vite**, in the folder `portal/`. The types are strict, and it has its own tests. The dashboard stays as it is.
- **Flask serves the built files at `/business`.** So there is one address, one sign-in and one session cookie, and no rules for other origins. The page itself holds no data. `/api/v1/businesses` checks each request, see [ADR 12](0012-business-access.md).
- **The built files are not in Git.** The Docker image and GitHub build them from the lockfile. Without them, only `/business` is missing, and it says so.
- **Few packages.** Only React and its router reach the browser. Install scripts of packages don't run, versions are exact, and GitHub looks for known vulnerabilities.
- **Both sides are compared.** The tests of the portal use saved answers, and a Python test compares them with real ones.

## What was not chosen?
- **Jinja and plain JavaScript, as before.** It needs no build, but nothing checks the types, and the dashboard shows how such a file grows.
- **Next.js, or a server of its own for the portal.** It would add a second server with its own sign-in, for pages that nobody can find with a search engine.
