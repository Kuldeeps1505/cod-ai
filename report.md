# CoD AI: Verified Facts and Study Instrumentation Report

## Scope and evidence convention

This report's Phase 1 findings describe the read-only repository snapshot at commit `ec385635525c7d3f8697c1db5dcd8531acdbed12`, branch `master`, examined on 2026-12-04. Phase 1 happened before the study-instrumentation changes on `study-instrumentation`; it is not a description of the current branch's added study-mode code. Git metadata and command output have no source line numbers, so those observations are explicitly identified as command evidence. Source citations refer to the baseline files and line numbers. If an item is not evidenced in those files, it is marked **NOT FOUND** with the files searched.

## 1. Version freeze

- **Commit:** `ec385635525c7d3f8697c1db5dcd8531acdbed12`; **branch:** `master`; **commit timestamp:** `2026-11-29T19:04:09+05:30`. Git command evidence: `git log -1 --format="commit=%H%nbranch=%D%ndate=%cI"`.
- **Phase 1 examination date:** `2026-12-04`. Environment command evidence: `Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'`.
- **Working tree:** not clean at the Phase 1 snapshot because `docs/RESEARCH_PAPER_GENERATION_BRIEF.md` was an untracked deliverable from the preceding request. No Phase 1 source files were changed before its report was printed. Git command evidence: `git status --short`.
- **Backend dependency declarations:** `backend/requirements.txt:1-14`. Relevant Python packages are open lower-bounded ranges, not exact pins: FastAPI `>=0.100.0`, `huggingface_hub>=0.24`, Pillow `>=10.0`, Pydantic `>=2.0`, and `python-multipart>=0.0.9`. **NOT FOUND:** a Python lockfile pinning the runtime versions; `git ls-tree -r --name-only HEAD` showed `backend/requirements.txt` but no Python lockfile.
- **Frontend dependency versions:** `frontend/package.json:1-23` declares Next.js `16.3.5`, React/React DOM `19.2.8`, and Axios `^1.20.0`; the lockfile resolves Axios `1.20.0` (`frontend/package-lock.json:2686-2690`), Next.js `16.3.5` (`frontend/package-lock.json:5390-5394`), and React/React DOM `19.2.8` (`frontend/package-lock.json:5852-5865`).

## 2. Model and provider configuration

| Component | Model / default / override | Provider and settings evidenced in code |
|---|---|---|
| Brief parser | `Qwen/Qwen2.5-72B-Instruct`; no model-ID environment override found. Uses `HF_TOKEN` for provider access. | `huggingface_hub.InferenceClient(token=...)` and `chat_completion`; `max_tokens=512`, `temperature=0.1`. No explicit endpoint, timeout, retry, or seed setting appears in the parser call. `backend/src/brief_parser.py:77-85` |
| Image generator | `black-forest-labs/FLUX.1-schnell`; no model-ID environment override found. Uses `HF_TOKEN`. | `InferenceClient(token=...)` then `text_to_image(prompt=..., model=...)`. No explicit endpoint, image width/height, steps, guidance, seed, timeout, or retry is passed. The ordinary chat route requests two concurrent prompt variants and appends `(Variation i)` to each prompt. `backend/src/flux_client.py:20-27,36-56`; `backend/src/api_routes.py:372-392` |
| Design reviewer | `HF_VISION_MODEL`, default `Qwen/Qwen2.5-VL-7B-Instruct`; uses `HF_TOKEN`. | `InferenceClient(token=...)` and `chat_completion`; `max_tokens=1200`, `temperature=0.2`. No explicit endpoint, timeout, or retry is supplied. `backend/src/design_review.py:69-115` |

`backend/.env.example:1-9` lists the token configuration. The code names Hugging Face's inference client, but does not choose a custom URL or endpoint. SDK/provider defaults therefore apply; their exact runtime timeout/retry behavior is **NOT FOUND** in the repository. No image dimensions or generation controls are configured in the image call.

## 3. Fallback and failure behaviour

- **Keyword parser:** selected immediately when `HF_TOKEN` is absent. It is also used when the response cannot be parsed as JSON and when an exception occurs during the LLM call or response handling. `backend/src/brief_parser.py:44-47,90-98`. The keyword parser itself includes a fallback that can place the full user message into `subject` if no subject was found. `backend/src/brief_parser.py:204-208`.
- **Mock/placeholder image:** returned when `HF_TOKEN` is absent or the `text_to_image` call raises an exception. In the async variation path, unhandled worker exceptions become mock images; if no valid paths remain, another mock is returned. `backend/src/flux_client.py:14-18,22-34,43-54`. The placeholder is a fixed `1024 x 1024` image with “Mock Generation” text. `backend/src/flux_client.py:69-78`.
- **Response/persistence marker:** **NOT FOUND.** Baseline `ChatResponse` includes generated image filename fields but no parser-mode, provider-status, or mock flag (`backend/src/schemas.py:18-25`). The chat route returns image filenames without those flags (`backend/src/api_routes.py:385-392`). The project database schema has project/version/review tables but no generation or trial table (`backend/src/project_store.py:93-159`). Thus the baseline API and saved records do not distinguish a real provider result from a placeholder or record parser fallback.

## 4. Prompt construction audit

`DesignBrief` contains the eight fields subject, use case, style, palette, aspect ratio, medium, mood, and exact text (`backend/src/schemas.py:4-12`).

| Brief field | Used by baseline prompt builder? | Construction |
|---|---|---|
| Subject | Yes | Included in `A {medium} of {subject}` when present. |
| Use case | Yes | Adds `designed as a {use_case}`. |
| Style | Yes | Adds `in a {style} style`. |
| Palette | Yes | Adds `using a {palette} color palette`. |
| Aspect ratio | **No** | Not read by `enrich_prompt`; no dimensions are passed to `text_to_image`. |
| Medium | Yes | Used in the leading phrase, including when subject is absent. |
| Mood | Yes | Adds `with a {mood} mood`. |
| Exact text (`text_to_include`) | **No** | Not read by `enrich_prompt`; there is no dedicated verbatim-copy instruction. |

Evidence: `backend/src/prompt_enricher.py:3-25`; image-call arguments: `backend/src/flux_client.py:20-27`. Aspect ratio and exact text are present in the schema and parser instructions, but the prompt builder omits them. `backend/src/schemas.py:4-12`; `backend/src/brief_parser.py:15-24`. Aspect ratio is **not otherwise applied** to the real provider call. The placeholder generator alone creates a square canvas, as noted above.

## 5. Existing logging and persistence

- **Generated images:** saved as local PNG files under the backend outputs directory; the baseline image client does not write a generation row or metadata record. `backend/src/flux_client.py:58-67`; static serving is mounted by `backend/main.py:12-15`.
- **Chat:** the `sessions` dictionary stores brief and question count in process memory; this state is lost when the backend process restarts. `backend/src/api_routes.py:37,342-358`.
- **Project versions:** `project_versions` persists version id, project id, version number, label, change notes, stored/original filenames, MIME type, size, review JSON, and creation time. `backend/src/project_store.py:103-115`. Uploaded project images are stored through `add_version`. `backend/src/project_store.py:334-390`.
- **Review and feedback:** version review JSON is stored on the project-version record; reviewer feedback has version/project/link IDs, score fields, comment, and creation time. `backend/src/project_store.py:125-136,429-455`.
- **Revision items:** persist version/source references, instruction/reason, decision, final instruction, and created/updated timestamps. `backend/src/project_store.py:138-150`.
- **Persistence boundary:** project records and versions use the configured SQLite/PostgreSQL store; chat session state and uncommitted/generated output files are not durable trial-level records. `backend/src/project_store.py:51-76`; `backend/src/api_routes.py:37,342-358`; `backend/src/flux_client.py:58-67`.

| Target provenance field | Baseline status | Evidence / reason |
|---|---|---|
| `participant_pseudonym` | MISSING | No participant/trial schema or chat request field; `backend/src/schemas.py:14-25, backend/src/project_store.py:93-159`. |
| `session_id` | PARTIAL | Request key and in-memory dictionary key only; not stored with project/version records. `backend/src/schemas.py:14-16, backend/src/api_routes.py:342-358`. |
| `condition` | MISSING | No study condition field in baseline schema or tables; `backend/src/schemas.py:4-25, backend/src/project_store.py:93-159`. |
| `task_id` | MISSING | No task field in baseline schema or tables; same evidence as above. |
| `trial_id` | MISSING | No trial record/table; same evidence as above. |
| `t_start` | MISSING | No trial start timestamp; existing timestamps are project/version/review-related. `backend/src/project_store.py:103-150`. |
| `t_accept` | MISSING | No acceptance timestamp; no study acceptance endpoint or field. `backend/src/api_routes.py:342-392, backend/src/project_store.py:93-159`. |
| `parser_mode` (`llm`/`keyword`) | MISSING | Baseline parser returns only `DesignBrief`, and `ChatResponse` has no mode field. `backend/src/brief_parser.py:35-98, backend/src/schemas.py:18-25`. |
| `prompt_text` | MISSING | Prompt is constructed transiently and returned in chat reply, not persisted as a generation record. `backend/src/api_routes.py:372-392`. |
| `model_id` | MISSING | Model IDs occur in source, not a generation record. `backend/src/flux_client.py:20-27`. |
| `provider_status` | MISSING | No persisted/provider status in baseline output contract. `backend/src/flux_client.py:9-34, backend/src/schemas.py:18-25`. |
| `mock_flag` | MISSING | Mock path returns an image filename without a marker. `backend/src/flux_client.py:14-34, backend/src/schemas.py:18-25`. |
| `attempts` | MISSING | No per-trial attempt count; request launches two concurrent variations. `backend/src/api_routes.py:380-392`. |
| `revision_count` | PARTIAL | Revision items are persisted individually, but no count is associated with a generation or trial. `backend/src/project_store.py:138-150`. |
| `review_json` | PARTIAL | Stored per project version, but not linked to a generation trial. `backend/src/project_store.py:103-115,429-455`. |
| `version_id` | PARTIAL | Persisted version ID exists, but baseline has no link from a generated image/trial to that version. `backend/src/project_store.py:103-115,334-390`. |
| `software_commit` | MISSING | No commit identifier is written to the project/version schema or chat response. `backend/src/project_store.py:93-159, backend/src/schemas.py:18-25`. |

## 6. Treatment boundary

Baseline routes are available without a study-mode configuration gate (`backend/src/api_routes.py:394-498,593-681`).

| Output-affecting feature | Route / UI / agent | Baseline gate and repeatability note |
|---|---|---|
| Brief parsing and external brand context | `/chat`; `brief_parser.py` and `brand_scraper.py` | No study config. If user supplies a URL, the parser can scrape live page content; network content may change. `backend/src/api_routes.py:342-392, backend/src/brief_parser.py:52-69, backend/src/brand_scraper.py:11-26`. |
| Prompt refinement | `/agent/refine`; Agent Studio | No study config; iterative prompts and generation can change outputs. `backend/src/api_routes.py:593-617, backend/src/refinement_agent.py:25-67, frontend/src/components/AgentsPanel.tsx:8,86`. |
| Two-concept generation | `/agent/ab-test`; Agent Studio | No study config; generates two prompt interpretations, not a randomized statistical experiment. `backend/src/api_routes.py:618-642, backend/src/ab_test_agent.py:31-80, frontend/src/components/AgentsPanel.tsx:174`. |
| Trend injection | `/agent/trend-generate`; Agent Studio | No study config. Live Google Trends RSS or curated pools are used; pool order is shuffled and prompt appends hard-coded “contemporary design 2025.” `backend/src/api_routes.py:643-662, backend/src/trend_agent.py:16-46,69-103, frontend/src/components/AgentsPanel.tsx:246-256`. |
| Batch generation | `/agent/batch`; Agent Studio | No study config; CSV input produces images and a ZIP. `backend/src/api_routes.py:663-681, backend/src/batch_agent.py:22-76, frontend/src/components/AgentsPanel.tsx:319`. |
| Image manipulation/export | `/action/platform-pack`, `/action/text-overlay`, `/action/remove-bg`, `/action/campaign-pipeline`; Action Panel | No study config; can create altered images or derivatives. `backend/src/api_routes.py:394-446,498-592, frontend/src/components/ActionPanel.tsx:78-162`. |
| Google Drive | `/drive/status`, `/drive/auth-url`, `/drive/oauth-callback`, `/action/drive-upload`; Action Panel | No study config; upload/export available. `backend/src/api_routes.py:448-497, frontend/src/components/ActionPanel.tsx:391-437`. |
| Shared review / external feedback | Project review-link routes and shared-review page | No study config; creates publicly shareable review access and accepts external feedback. `backend/src/api_routes.py:171-244, frontend/src/components/Chat.tsx:975-982`. |

The regular image route also varies output prompts with deterministic `(Variation i)` suffixes, but provider sampling and hosted-model behavior are not pinned (`backend/src/flux_client.py:36-56`). No source provides a configured seed. Trend and URL-scrape behavior are explicitly non-deterministic/external as noted above.

## 7. Test coverage

- **Baseline command:** `Set-Location backend; Remove-Item Env:HF_TOKEN -ErrorAction SilentlyContinue; python -m pytest -q`.
- **Baseline result:** 13 passed. This is execution evidence from the Phase 1 test run, not a source-code fact.
- **Covered behavior:** parser field extraction and missing-token fallback (`backend/tests/test_parser.py:19-49`); structured review parsing/provider configuration and upload validation (`backend/tests/test_design_review.py:38-100`); project/version persistence, capability-token enforcement, review links/feedback, and SQLite migration (`backend/tests/test_project_store.py:30-255`); image utilities (`backend/tests/test_image_tools.py`).
- **Not covered:** participant outcomes, comparative visual quality, requirement coverage ratings, usability, task time, model/provider reliability over time, study counterbalancing, and provenance completeness. **NOT FOUND:** a human-subject dataset, completed study, preregistration, or benchmark in `backend/tests/`, `docs/`, and repository file searches. Tests validate software behavior only; they do not establish output quality.

## Resolved paper placeholders: verified source map

| Paper dossier placeholder / claim | Verified value | Source |
|---|---|---|
| Frontend/backend stack and generated-file serving | Next.js package, FastAPI app, `/api` router, local `/outputs` static mount | `frontend/package.json:1-23`; `backend/main.py:5-26` |
| Parser model and fallback | `Qwen/Qwen2.5-72B-Instruct`; missing token, invalid JSON, or exception leads to keyword parsing | `backend/src/brief_parser.py:35-98` |
| Image model and mock behavior | `black-forest-labs/FLUX.1-schnell`; mock image on missing token or provider exception | `backend/src/flux_client.py:9-34,58-78` |
| Reviewer default and override | `HF_VISION_MODEL`, default `Qwen/Qwen2.5-VL-7B-Instruct` | `backend/src/design_review.py:69-115` |
| Eight brief fields / prompt omissions | Eight fields in schema; builder reads subject, medium, use case, style, palette, mood; omits aspect ratio and exact text | `backend/src/schemas.py:4-12`; `backend/src/prompt_enricher.py:3-25` |
| Session and project persistence boundary | Chat state is in-memory; project versions/reviews are persisted | `backend/src/api_routes.py:37,342-358`; `backend/src/project_store.py:93-150` |
| Additional agents and confounds | Refinement, two-concept, trend, batch, and export routes exist; trend includes live feed/randomized pool selection and fixed `2025` suffix | `backend/src/api_routes.py:593-681`; `backend/src/trend_agent.py:16-103` |
| Existing evidence boundary | Tests exercise parsing, review, persistence, and image tooling; no study results are reported | `backend/tests/test_parser.py:19-49`; `backend/tests/test_design_review.py:38-100`; `backend/tests/test_project_store.py:30-255` |

## Gaps and risks

1. Baseline trials cannot be reconstructed: generation prompt, parser mode, model/provider status, mock flag, acceptance timing, and source commit are not logged.
2. The baseline prompt builder omitted aspect ratio and requested exact text. A separate patch has since been committed on this study branch as `bf7f85f` (`fix: include aspect ratio and exact text in prompts`); authors should decide whether that change belongs in the frozen build.
3. Missing provider credentials or failed inference can yield placeholder images without an API-visible marker, contaminating an evaluation if not instrumented.
4. The primary chat session state is memory-only and is lost on backend restart; generated files are local and are not linked to project versions automatically.
5. Same provider/model is not enough for reproducibility: no generation dimensions, seed, explicit timeout/retry policy, endpoint version, or hosted model revision is pinned.
6. External brand-page scraping, live trend feeds, randomized trend pools, agent features, image transformations, batch tools, and Drive/share exports can alter or expose study outputs unless disabled at both UI and API layers.
7. Existing tests establish software behavior, not design quality, participant benefit, or causal effects. No study data or results were found.
8. The authors must supply every item explicitly excluded by the request: author details, ethics approval, recruitment, sample size, compensation, session durations, time cap, number of raters, coder assignments, and data-release plan.
