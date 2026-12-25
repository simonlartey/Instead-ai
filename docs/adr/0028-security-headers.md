# 28. What a page may load

**Status:** Accepted, December 2026.

## Problem
Pages show text that people wrote: tips, deals, offers and names of lists. All of it is escaped. But one mistake in 9,000 lines of page code would be enough for somebody's text to run as code in the account of somebody else. Also, nothing limited how much a request may send.

## Decision
**Each answer has a Content-Security-Policy.** Scripts, styles and requests may only come from Instead itself. Code inside a page, such as `onclick`, does not run. No other site can show Instead in a frame.

**Only the dashboard gets more,** because it shows photos and a map from Google:

- Photos may come from Google's address for photos.
- If the map is set up, the policy follows [what Google asks for](https://developers.google.com/maps/documentation/javascript/content-security-policy). Each answer has a new random word. Scripts run only with this word, or if a script with the word loads them. We chose this over a list of Google's addresses, because those also host code that can be misused.

**Other headers:** the type of a file is never guessed, other sites learn only the address of the site and not the page, only the location may be asked for, and browsers remember HTTPS for a year once they used it.

**A request can have up to 64 KB.** The largest real one, a full list of 100 saved places, has 26 KB. More is refused before it is read.

## What was checked
Tests look at each page and at all templates. In a real browser, with a stand-in for Google's scripts, no page loaded anything that was refused, and an injected `onerror` did not run.

## What is not covered
- With the map, the dashboard has to allow `eval` and styles inside the page, because Google needs them. So the policy is weaker there than on every other page.
- Google's real scripts were not part of the automated check, because tests never use a real key.
- The policy limits what an injected script could do. Escaping text is still what keeps it out.
