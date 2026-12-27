# Business portal

React and TypeScript, built with Vite. Flask serves the built files at `/business` and checks who may open them. The rest of the app runs without this folder and without Node.

Build it once, with Node 24, and again after a change:

```bash
cd portal
npm ci --ignore-scripts
npm run build
```

The files go to `app/static/portal`, which Git ignores. The Docker image builds them by itself.

While you work on it, run Flask on port 5000, sign in at http://127.0.0.1:5000, and start this. Then open http://127.0.0.1:5173/business/

```bash
npm run dev -- --host 127.0.0.1
```

Check a change as GitHub does:

```bash
npm run lint
npm run types
npm test
```

- The browser decides nothing about access. `/api/v1/businesses` checks each request.
- `src/api.ts` describes the answers. The tests use the examples in `src/testing`, and `tests/test_portal.py` compares them with real answers.
- `src/BusinessData.tsx` loads the needs, demand, catalog and offers of a business once, and its pages share them.
- `src/styles/tokens.css` holds the colors, sizes and spaces. They are those of the dashboard, so both look like one product.
- Versions are exact in `package.json`, and `package-lock.json` holds a checksum for each package.
