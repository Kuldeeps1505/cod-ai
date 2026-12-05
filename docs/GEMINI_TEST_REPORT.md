# CoD AI provider test report

The backend tests ran on Python 3.11.18 with the hashed runtime lock. The frontend checks ran on Node.js 26.13.1 with the existing npm lock and Next.js 16.3.5. The browser checks used Chrome and an isolated loopback deployment.

| Check | Result |
| --- | --- |
| Hashed backend install and dependency validation | Passed. The runtime environment installed with `--require-hashes` and `uv pip check` reported compatible packages. |
| Upstream web package audit | Version 2.1.1 installed in a separate Python 3.14 environment, its dependency check passed, and its source was inspected. The application selects the official API fallback. |
| Backend pytest | **36 passed**. Coverage includes provider routing, mocked Hugging Face and Ollama requests, Gemini model discovery, JSON validation and correction, vision scores, authentication, timeouts, rate limits, missing images, decode and image validation, thread and process coordination, batch limits, and private version persistence. |
| Offline smoke CLI | Mock initialization, mock generation, mock vision, and prerecorded export passed. A live-provider command without `--live` exited before contacting the provider. |
| Offline feature smoke | A/B concepts, two refinement rounds, trend enrichment, a three-row batch, a platform pack, a text overlay, and a campaign ZIP passed using prerecorded images. |
| PostgreSQL | A temporary PostgreSQL 16.2 instance over a private Unix socket passed SQLite migration with generated version metadata, token-protected reads, reviewer access, and four concurrent version insertions. |
| Frontend ESLint | Passed with zero errors and 11 existing native-image warnings. |
| Frontend TypeScript | Passed after running `next typegen` to generate route types. |
| Next.js production build | Passed with the locked frontend dependencies. The initial sandboxed run could not bind a Turbopack worker port. |
| Playwright | **2 passed** against the production frontend, FastAPI, and isolated SQLite. The checks covered the classroom indicator, prerecorded chat assets, an actionable rate-limit error, image upload and mock review, private reviewer feedback, approval, regeneration, and comparison. |
| `git diff --check` | Passed. |

No authenticated requests were made to the Gemini Developer API, Gemini Web, Hugging Face, or an Ollama model during verification. The Gemini request and image paths used mocked HTTP responses. Live model availability, permissions, output quality, and latency remain unverified. The rembg dependency imported successfully. Background inference requires a cached or separately downloaded model. The temporary PostgreSQL check used local binaries because the Docker daemon socket was unavailable to the test environment.

## Reproduce repository checks

Install the app dependencies and start a loopback replay instance using the [setup guide](GEMINI_SETUP.md) and [classroom guide](CLASSROOM_DEMO_GUIDE.md). Use a throwaway project database and upload directory for the browser tests. From the repository root, run the following commands.

```bash
uv pip install --python backend/.venv/bin/python pytest==9.2.0 playwright==1.65.3
backend/.venv/bin/python -m pytest -q backend/tests
npm --prefix frontend run lint
cd frontend
./node_modules/.bin/next typegen
./node_modules/.bin/tsc --noEmit
npm run build
```

From the repository root, install the Playwright browser and run against the local replay instance. You can also set `CODAI_E2E_CHROME=/absolute/path/to/chrome` to use a local Chrome executable.

```bash
backend/.venv/bin/python -m playwright install chromium
CODAI_E2E_URL=http://localhost:3000 backend/.venv/bin/python -m pytest -q frontend/tests
```

The [Gemini setup guide](GEMINI_SETUP.md) includes individually opt-in live commands for initialization, discovery, text and structured output, generation and download, vision, and image editing.
