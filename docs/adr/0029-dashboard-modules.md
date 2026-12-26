# 29. The dashboard in modules

**Status:** Accepted, December 2026.

## Problem
`dashboard.js` had 6,900 lines and 27 variables that anything could change. Five newer files used its names, and it used theirs, without saying so. Nobody could change the filters without reading the map.

## Decision
**Modules of the browser, without a build step.** Each file in `app/static/js/dashboard/` does one job, says so in its first line, and names what it needs from others. React would have meant writing a working page again, for no gain that a visitor sees.

**Parts do not call each other back.** Before, choosing a location called the search, the map, the categories, the saved places and the requests. Now a part offers a place to listen, and `main.js` connects them in one function. So no module needs itself through others.

**First free the parts, then move them.** One pull request cut the ties inside the old file. The next one only moved lines: each line of the old files is in exactly one module, and only imports, exports and first lines are new.

## What was checked
- The browser tests of the change before passed without a change to them, on a laptop and a phone.
- Pictures of six pages in both sizes, before and after, are the same. Of 60 pairs from five runs, two differed. Each was the same in the four other runs, and the one we looked at differed by two shades in a strip of three pixels.
- A test follows the imports and fails if a module is not used, or if they form a circle.

## What it costs
The browser now asks for 26 more files. On a development machine the page was ready after about 150 ms instead of 70 ms, because Flask answers for each file. Announcing all modules early (`modulepreload`) did not make it faster, so it is not used. A web server or CDN in front that keeps the files would remove most of it.

## What is not covered
- Some modules are still long: `saved-places.js` has 840 lines and `review.js` 750.
- Older functions keep their style. Only what tied the parts together was rewritten.
