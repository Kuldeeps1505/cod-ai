# CoD AI Gemini integration

CoD AI uses the official Gemini Developer API through the optional `gemini_api` provider. The checkout also supports Hugging Face, local Ollama text and vision, explicit mock fixtures, and an offline image library. Each capability can be selected independently.

## Gemini Web audit

The reverse-engineered `gemini-webapi` package initializes by reading the Gemini consumer app with a browser session. Its documented login uses Google session cookies. CoD AI keeps `gemini_web` unavailable because Google's terms restrict automated access that violates its machine-readable instructions and the Gemini app publishes restrictions on its conversation routes. Single-user use and serialization do not grant permission. The official Gemini Developer API is the programmatic fallback. [Google Terms of Service](https://policies.google.com/terms) · [Gemini app rules snapshot](https://neuralcrawl.com/snapshot/1236) · [Upstream access-token source](https://github.com/HanaokaYuzu/Gemini-API/blob/master/src/gemini_webapi/utils/get_access_token.py) · [Gemini Developer API](https://ai.google.dev/gemini-api/docs)

I installed version 2.1.1 in an isolated Python 3.14 environment to inspect its source. The upstream package advertises Python 3.11 and later. Its async lifecycle uses `GeminiClient.init()` and `close()`. After initialization, `list_models()` exposes account-discovered models. `generate_content()` uses text and optional local image files for multimodal analysis or editing. The response distinguishes `GeneratedImage` from `WebImage`. `GeneratedImage.save()` can download a full-size result. The source defines separate errors for authentication, invalid models, timeouts, usage limits, temporary blocks, and image generation. Browser import is an optional extra. [Upstream documentation and license](https://github.com/HanaokaYuzu/Gemini-API) · [PyPI 2.1.1 metadata](https://pypi.org/project/gemini-webapi/2.1.1/)

The audit wheel depends on `curl-cffi~=0.16.2`, `loguru~=0.7.3`, `orjson~=3.11.9`, and `pydantic~=2.12.5`. Its Pydantic range excludes the 2.14.4 resolved in CoD AI's runtime lock. The wheel is AGPL-3.0 licensed. Any future distribution or network serving of a modified AGPL-covered version would need review of the applicable license terms, including notices and corresponding source obligations. The checkout contains no upstream package code and the audit environment is separate from the application runtime. [AGPL-3.0 text](https://www.gnu.org/licenses/agpl-3.0.en.html) · [PyPI distribution](https://pypi.org/project/gemini-webapi/2.1.1/)

## Capability routing

| Provider | Briefs, A/B concepts and prompt refinement | Image generation | Image review | Reference editing |
| --- | --- | --- | --- | --- |
| `gemini_api` | Text and validated JSON | Configured image-capable model | Configured multimodal model | Configured image-editing model |
| `huggingface` | Existing chat inference | Existing FLUX inference | Existing multimodal chat inference | |
| `ollama` | Installed local model | | Installed local multimodal model | |
| `mock` | Rule-based brief and fixture concepts | Labeled mock image | Labeled mock review | |
| `replay` | | Labeled prerecorded image | | |

The five original `InferenceClient` sites were `brief_parser.py`, `design_review.py`, `ab_test_agent.py`, `refinement_agent.py`, and `flux_client.py`. Only `huggingface_provider.py` now depends on that client. `generate_image_flux(prompt)` still returns a local path. Chat variations, A/B, refinement, trend generation, batch jobs, and approved revisions use capability routing. The campaign pipeline remains deterministic from its source image and uses the existing platform sizing, overlay, and ZIP export functions. Brief extraction can use the existing website brand context and carries the recent conversation and current requirements into each LLM turn.

## Requests, storage, and failures

FastAPI uses worker threads for synchronous inference calls. Official Gemini calls use short-lived HTTP clients and the API key travels in a backend request header. A POSIX file lock serializes all Gemini calls under the same OS user and filesystem namespace, across threads and processes. A provider rate limit shares a cooldown using the same file and honors `Retry-After` when present. Each structured operation gets one correction attempt for invalid JSON. Authentication, timeouts, quotas, and failures from potentially billable image requests surface without automatic inference retries.

Gemini receives explicit model IDs chosen from live discovery. Model discovery lists supported methods. Check the model documentation for image input, output, and editing support. The image transport requests inline generated output and rejects URL-only results. The backend decodes and validates PNG, JPEG, or WebP, checks size and pixel count, normalizes orientation, and writes a unique PNG. Results include original and final dimensions and record aspect-ratio requests and padding when used. Padding preserves proportions. Existing platform export presets handle exact output sizes.

Approved reference edits use project tokens to read the selected version and send only its accepted instructions and authorized image. Text-to-image regeneration uses the project brief and approved instructions. Successful requests create new private assets in the project upload directory and store the source version ID and generation metadata in `version_generations`. Failed requests leave the source and current version in place. The frontend shows the two versions side by side. Reference edits can change surrounding visual details.

Provider errors return a stable classification and a human-readable message using the existing FastAPI `detail` response. Usage logs include provider, model, operation, elapsed time, outcome, attempt count, and error classification. They omit prompts, credentials, token estimates, and pricing. Studio previews and exports use the existing `/outputs` mount, while project and reviewer images require the corresponding access token.

## Checkout scope

This branch contains FastAPI, Next.js, PostgreSQL project storage, and a SQLite test option. Inference is request-scoped. The existing checkout has no Dockerfiles, Compose configuration, durable job queue, Redis, Celery, MinIO, or `ApiError` class. Classroom mode binds to loopback in the setup commands and rejects non-local peers and unrelated browser origins. Run one API worker for conversational state and run any provider callers under the same OS user and local filesystem namespace for shared serialization.
