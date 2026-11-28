# CoD AI frontend

The Next.js app provides the studio, authenticated dashboard, personal Canvas editor and guest review page.

```bash
npm ci
npm run dev
npm run lint
npm run typecheck
npm run build
```

Browser requests use same-origin `/api/v1` by default. Local development rewrites requests to `API_UPSTREAM`, which defaults to `http://127.0.0.1:8000`. The Docker build supplies the Compose backend hostname. See the [deployment guide](../docs/DEPLOYMENT_GUIDE.md) for backend setup and explicit cross-origin configuration.

Playwright runs a temporary SQLite backend with mock providers by default. Install the locked backend development dependencies and then run:

```bash
npx playwright install chromium
npm test
```

Set `CODAI_TEST_PYTHON` to a different Python interpreter, or set `CODAI_E2E_URL` to test a running local worker stack.
