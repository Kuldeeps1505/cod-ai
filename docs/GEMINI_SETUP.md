# Gemini and classroom provider setup

Run the examples from the repository root unless a command changes directories. Use Python 3.11 or later on Linux for the Gemini provider and a Node.js release supported by the locked Next.js version.

## Install and start PostgreSQL

```bash
uv venv --python 3.11 backend/.venv
uv pip install --python backend/.venv/bin/python --require-hashes -r backend/requirements.lock
npm --prefix frontend ci
```

Use your existing PostgreSQL connection or create a loopback-only database for the demo. This example uses a disposable classroom password. Keep the actual connection string in `backend/.env` or the backend process environment.

```bash
docker run -d --name codai-demo-postgres \
  --publish 127.0.0.1:5433:5432 \
  --env POSTGRES_USER=codai \
  --env POSTGRES_PASSWORD=codai-demo-local \
  --env POSTGRES_DB=codai \
  --volume codai-demo-postgres:/var/lib/postgresql/data \
  postgres:16
docker exec codai-demo-postgres pg_isready -U codai -d codai
```

```dotenv
DATABASE_URL=postgresql://codai:codai-demo-local@127.0.0.1:5433/codai
AI_DEMO_MODE=true
MAX_BATCH_ROWS=3
```

For a browser rehearsal that uses a fresh SQLite file instead, launch with the test override `CODAI_PROJECT_DB=/absolute/path/to/codai-demo.db` and an isolated `CODAI_UPLOAD_DIR`. PostgreSQL remains the default project database.

## Configure official Gemini

Create a Gemini Developer API key through Google AI Studio and put it in the backend's authorized environment as `GEMINI_API_KEY`. Keep `backend/.env` private if you use it. Check your project's model and quota availability in AI Studio. [Gemini API keys](https://ai.google.dev/gemini-api/docs/api-key) · [Gemini models and generation methods](https://ai.google.dev/api/models)

Discover your account's models before setting the model variables.

```bash
cd backend
.venv/bin/python -m src.providers.smoke --live --provider gemini_api models
```

Place these settings in `backend/.env`. Replace the model placeholders with discovered model names. Select the image model from the supported image-generation and editing models with the `generateContent` method. `GEMINI_MODEL` is an optional common fallback. The three capability-specific values take precedence.

```dotenv
AI_DEMO_MODE=true
AI_TEXT_PROVIDER=gemini_api
AI_IMAGE_PROVIDER=gemini_api
AI_VISION_PROVIDER=gemini_api
AI_IMAGE_MODE=provider
AI_VISION_MODE=provider
GEMINI_TEXT_MODEL=YOUR_DISCOVERED_TEXT_MODEL
GEMINI_VISION_MODEL=YOUR_DISCOVERED_MULTIMODAL_MODEL
GEMINI_IMAGE_MODEL=YOUR_DISCOVERED_IMAGE_MODEL
GEMINI_TIMEOUT=120
AI_PROVIDER_CONCURRENCY=1
GEMINI_MAX_CONCURRENT_REQUESTS=1
MAX_BATCH_ROWS=3
```

Image generation and editing depend on your model and project's access. [Gemini image generation and editing](https://ai.google.dev/gemini-api/docs/image-generation)

## Launch CoD AI

Run the backend and frontend in separate terminals. Use one backend worker for chat state and open [CoD AI](http://localhost:3000) on the same computer.

```bash
cd backend
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

```bash
cd frontend
npm run build
npm run start -- --hostname 127.0.0.1 --port 3000
```

## Run smoke checks

Run from `backend`. The mock commands run offline. Each Gemini command marked `--live` calls Google and uses your account's access and quota. For vision and edit, point `--reference` at a classroom image you have permission to send. The `image` and `download` commands each generate one image and write it to disk. `download` additionally serves as a standalone check of the decode and save path. Pass `--output-dir /absolute/path` to keep the result in a particular directory.

```bash
.venv/bin/python -m src.providers.smoke init
.venv/bin/python -m src.providers.smoke image
.venv/bin/python -m src.providers.smoke --provider gemini_api --live init
.venv/bin/python -m src.providers.smoke --provider gemini_api --live models
.venv/bin/python -m src.providers.smoke --provider gemini_api --live text
.venv/bin/python -m src.providers.smoke --provider gemini_api --live structured
.venv/bin/python -m src.providers.smoke --provider gemini_api --live image
.venv/bin/python -m src.providers.smoke --provider gemini_api --live download
.venv/bin/python -m src.providers.smoke --provider gemini_api --live --reference /absolute/path/to/poster.png vision
.venv/bin/python -m src.providers.smoke --provider gemini_api --live --reference /absolute/path/to/poster.png edit
```

## Switch providers or recover

Update your backend settings and restart Uvicorn. Remove stale `AI_IMAGE_MODE` or `AI_VISION_MODE` values when switching. They can also be set to the matching `provider`, `mock`, or `replay` mode for the capability.

| Use | `AI_TEXT_PROVIDER` | `AI_IMAGE_PROVIDER` | `AI_VISION_PROVIDER` | Additional settings |
| --- | --- | --- | --- | --- |
| Official Gemini | `gemini_api` | `gemini_api` | `gemini_api` | API key and selected models |
| Cloudflare images with Gemini review | `gemini_api` | `cloudflare` | `gemini_api` | Workers AI account ID and token for images, Gemini key and models for text and vision |
| Existing Hugging Face | `huggingface` | `huggingface` | `huggingface` | `HF_TOKEN` and optional `HF_TEXT_MODEL`, `HF_IMAGE_MODEL`, `HF_VISION_MODEL` |
| Local text and vision with prerecorded images | `ollama` | `replay` | `ollama` | `AI_DEMO_MODE=true`, `AI_REPLAY_DIR`, `OLLAMA_MODEL`, `OLLAMA_VISION_MODEL` |
| Offline classroom | `mock` | `replay` | `mock` | `AI_DEMO_MODE=true`, `AI_REPLAY_DIR` |
| All fixtures | `mock` | `mock` | `mock` | None |

### Cloudflare Workers AI

In the Workers AI dashboard, select **Use REST API**. Copy the account ID and create a Workers AI API token scoped to that account. Cloudflare's free daily allocation is shared across Workers AI models. [Cloudflare REST setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) · [Free allocation and model usage](https://developers.cloudflare.com/workers-ai/platform/pricing/)

Set these values privately in `backend/.env`.

```dotenv
AI_IMAGE_PROVIDER=cloudflare
AI_IMAGE_MODE=provider
CLOUDFLARE_ACCOUNT_ID=
CLOUDFLARE_API_TOKEN=
```

Restart with `./run.sh --configured` from the repository root. Chat variations, agents, and approved revisions route image requests to FLUX.2 Klein 4B. Reference edits send a resized copy of the selected private design and save the result as a new version. [Cloudflare model documentation](https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/)

Run either standalone check from the repository root. The first checks account access and model availability. The second generates and saves one image and counts toward the Workers AI allocation.

```bash
(cd backend && .venv/bin/python -m src.providers.smoke --provider cloudflare --live models)
(cd backend && .venv/bin/python -m src.providers.smoke --provider cloudflare --live image)
```

### Local models and provider errors

For Ollama, start the local server and pick installed models from `ollama list`. Set `OLLAMA_VISION_MODEL` to one with image input support. CoD AI sends requests to `127.0.0.1` on `OLLAMA_PORT` (default 11434). [Ollama chat API](https://docs.ollama.com/api/chat)

```bash
ollama serve
```

```bash
ollama list
cd backend
.venv/bin/python -m src.providers.smoke --provider ollama --live init
```

For authentication or access failures, verify or replace the key in the backend, run `models` once, and check your project's permissions. For an unavailable model, use discovery to update the affected setting. For quota errors, wait for the indicated retry window or switch to replay. For timeouts, check connectivity and then try a small smoke request. Gemini timeout values apply to waiting for the local inference slot and each HTTP timeout phase. For missing images, confirm the image model supports the requested modality. Existing saved project versions remain available after provider failures.

No browser profile or cookie files are needed for these commands. If the backend later runs in a container, install `backend/requirements.lock` in that image, inject the API key at runtime, and share a single inference filesystem namespace and OS user for processes that use the Gemini coordinator. The loopback-only Ollama route expects the local model service in the same network namespace. This checkout has no Compose-managed app or worker services to modify.
