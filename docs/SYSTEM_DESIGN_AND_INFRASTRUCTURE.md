# CoD AI system design and infrastructure proposal

**Recommendation.** Start with a branding-focused pilot. Make the design workflow easy to use, improve how the app turns a brief into a prompt, and run the pilot on a CPU server with hosted AI models. Use pilot results to size production and decide whether self-hosted GPUs are worth the cost.

## 1. Server hardware configuration

These are starting configurations for budgeting and testing. The pilot assumes 5–10 active users, up to two hosted AI jobs running at once across the pilot, and one concurrent local image-processing job. One generation job can request two images, so provider request concurrency must be capped separately.

| Environment | CPU and RAM | Storage | GPU |
| --- | --- | --- | --- |
| Developer or demo | 4 CPU cores and 8–16 GB RAM | 30–50 GB free SSD | Zero with hosted inference |
| Private pilot | 1 Linux application VM with 4 vCPU and 8 GB RAM. Start managed PostgreSQL at 2 vCPU and 4 GB RAM. | 80–100 GB application SSD for OS, builds, and temporary files. Start PostgreSQL at 20–50 GB. Use a persistent upload volume or private object storage for assets. | Zero on the application VM |
| Production starting point | 2 web/API replicas at 2–4 vCPU and 4–8 GB RAM each. Start a separate CPU worker at 4–8 vCPU and 8–16 GB RAM. Size the database from pilot measurements. | Managed PostgreSQL with backups, private object storage for assets, and bounded temporary disk per worker. | Zero while inference stays hosted |
| Optional self-hosted inference trial | Separate worker with 8–16 vCPU and 64–128 GB RAM | 250–500 GB NVMe SSD for model weights, cache, and temporary files | Benchmark an NVIDIA L4 (24 GB) with a quantized or offloaded pipeline, or an L40S (48 GB) with more headroom. Consider an 80 GB class card for a full-precision trial. |

Hugging Face’s Diffusers guide estimates about 50 GB of RAM/VRAM to load all FLUX components before memory optimizations. Treat the 24 GB and 48 GB cards as test configurations. Start with one image in flight and measure peak VRAM, latency, quality, and cost per accepted image. Size the text and vision models separately if they also move on premises. For a physical server, confirm the GPU slots, power supply, cooling, driver and CUDA compatibility before ordering. [FLUX memory guidance](https://huggingface.co/docs/diffusers/en/api/pipelines/flux#optimize) · [Black Forest Labs model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell) · [NVIDIA L4](https://www.nvidia.com/en-us/data-center/l4/) · [NVIDIA L40S](https://www.nvidia.com/en-us/data-center/l40s/)

**Storage and budget example.** At 1,000 generation jobs per month with two 3 MB outputs each, generated images use about 6 GB per month. Another 500 uploads averaging 5 MB bring that to about 8.5 GB per month. Ninety days of the same volume is about 26 GB before exports, backup copies, and extra versions. Budget for app and database hosting, storage and transfer, monitoring, and billed image, text, and vision usage. Include retries and rejected generations when calculating cost per approved asset. Obtain regional prices once traffic, retention, and provider choice are agreed. [Hugging Face pricing and billing](https://huggingface.co/docs/inference-providers/en/pricing)

## 2. Multi-integration and multitask usage

The checked-in app is a Next.js frontend with a FastAPI backend. It already has design chat, project briefs and versions, shared review and revision tracking, image editing and exports, and refinement, A/B, trends, and batch agents. It calls hosted Hugging Face services for generation (FLUX.1-schnell), brief parsing (Qwen), and visual review (configurable through `HF_VISION_MODEL`). The trends agent and brand URL import supplement the brief. Google Drive export is optional. The current chat session lives in API process memory, generated files are written to local disk, and Drive uses a single server-side token file. [Frontend API client](frontend/src/lib/api.ts) · [Backend routes](backend/src/api_routes.py) · [Model client](backend/src/flux_client.py) · [Visual review](backend/src/design_review.py) · [Drive integration](backend/src/drive_service.py)

**Proposed workflow.** A designer should be able to edit a brief while generation runs, submit another design for review, and return to the job list after closing the tab. Use a durable job record and a queue for generation, AI review, batch processing, and large exports. Give interactive jobs priority over bulk CSV jobs. Show queued, running, succeeded, failed, and cancelled states. Cancellation of work already sent to a provider is best effort.

- Separate hosted AI tasks from local resize, background removal, and ZIP work so an export cannot consume all API capacity.
- Apply per-workspace limits and a global concurrency cap. Bound retries for transient failures. Use an idempotency key so double clicks and client retries cannot create duplicate jobs. If a provider response is lost after submission, reconcile the request before retrying billed work.
- Store the project, brand-kit version, prompt version, job status, and resulting asset IDs so the team can trace and rerun work with the same inputs.
- Enable Drive for a shared deployment once credentials are encrypted and isolated per user or workspace, with the correct production redirect and a disconnect action. [Google OAuth for web servers](https://developers.google.com/identity/protocols/oauth2/web-server)

## 3. Infrastructure and server management

| Area | Pilot setup | Production requirement |
| --- | --- | --- |
| Entry point | One HTTPS hostname, reverse proxy, and authenticated pilot access | Public traffic reaches the proxy or load balancer. Keep API, worker, queue, and database on private networks. |
| Runtime | Production builds of Next.js and FastAPI on supported Linux. Use containers or supervised services with restart policies. | Versioned releases in separate staging and production environments. Add replicas after session, job, and asset state is shared. |
| Database and queue | Managed PostgreSQL for projects and metadata. Add a durable queue when async work is introduced. | Persist conversations and jobs centrally, pool database connections, and size workers by queue wait, provider limits, and memory. |
| Files | Use persistent, backed-up paths for existing uploads and generated outputs during the private pilot. | Move uploads and deliverables to private object storage before scaling replicas. Authorize asset requests. Use short-lived signed URLs where suitable. Serve guest assets through a review-token check when immediate revocation is required. |
| Credentials | Store database credentials, `HF_TOKEN`, and optional Drive credentials in a secret store. Use separate staging and production credentials. | Set least-privilege service accounts, rotate keys, set provider budgets, and redact tokens, private URLs, and raw briefs from logs. |
| Monitoring | Use request and job IDs. Track errors, p95 API latency, queue wait, job failures, provider spend, and disk usage. | Assign alert owners and record recovery steps. Track database connections and GPU memory if relevant. |
| Backups and retention | Back up the database and file storage daily. Agree on retention and perform a restore before onboarding users. | Enable PostgreSQL point-in-time recovery and asset versioning. Restore both data stores in a drill and verify that asset references resolve. |

Propose a pilot recovery point of 24 hours and a recovery time of 4 hours, subject to a restore drill. Test a p95 target of 500 ms for ordinary metadata reads and 1 second for job acknowledgement. Measure queue wait and actual model generation separately before committing to any generation SLA. [Next.js self-hosting](https://nextjs.org/docs/app/guides/self-hosting) · [FastAPI deployment](https://fastapi.tiangolo.com/deployment/concepts/) · [PostgreSQL recovery](https://www.postgresql.org/docs/current/continuous-archiving.html) · [Example of time-limited object access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)

**Network and configuration.** Use public HTTPS on port 443. Keep Next.js and FastAPI on internal service ports such as 3000 and 8000, and restrict PostgreSQL access to application and worker identities. Route the browser’s `/api` requests through the public hostname. Configure `NEXT_PUBLIC_API_URL` at frontend build time, `DATABASE_URL` and `HF_TOKEN` at API runtime, and `CODAI_UPLOAD_DIR` on a persistent volume while local-file storage is in use. Allow outbound connections to configured model endpoints and optional integrations. Give each environment a DNS name, certificate, service identities, and a named operations owner. [Frontend configuration](frontend/src/lib/api.ts) · [Backend environment template](backend/.env.example)

**Release runbook.** Build and test a pinned frontend and API release in CI. Apply database migrations with a backup and a rollback plan. Deploy to staging, then smoke-test chat, generation, upload, private review, and downloads against a real provider. Promote the same release to production and check health and error metrics. Confirm database migration compatibility before rolling back the application. Review provider usage and capacity weekly during the pilot.

**Before wider access.** Replace hard-coded localhost asset URLs and OAuth redirects with environment-specific URLs. Store chat state before adding API replicas. Enforce workspace access for assets, set request and upload limits, use same-origin routing or explicit CORS origins, and make mocks explicit in demo mode. Restrict brand URL imports to approved public HTTP(S) resources, block private-network destinations, and treat imported content as reference material. Agree on the provider, data retention, and access rules before sending confidential brand material to a hosted service. [Application entry point](backend/main.py) · [Chat and asset routes](backend/src/api_routes.py) · [Asset URL usage](frontend/src/components/Chat.tsx) · [Current upload configuration](backend/.env.example)

## 4. Branding-oriented work

The first use case should be **a campaign kit for one brand**. An owner creates a brand kit, a designer turns a campaign brief into concepts, a reviewer approves a specific version, and the designer exports the approved assets in the requested formats.

| Requirement | Acceptance example |
| --- | --- |
| Reusable brand kit | Save approved logos, color values, licensed font references, tone of voice, audience, reference assets, and usage rules. New jobs record the kit version used. |
| Guided creative brief | Capture the campaign goal, offer, audience, channel, dimensions, exact copy, required assets, and content to avoid. Show an editable brief before generation. |
| Consistent campaign assets | Generate two visual directions, select one, and produce a square post, story, and LinkedIn version. Show safe areas and add final logos and text with deterministic overlays. |
| Review and approval | Share a version-specific review link. Record who approved the design, retain the version history, and let the owner revoke the link. |
| Exports | Download the approved channel sizes and a ZIP. Include a basic manifest with campaign, format, and version. Keep Drive export optional. |

The existing project and version flows, platform packs, text overlays, and review links are a starting point. Brand kits, formal approvals, and workspace roles are proposed additions. [Existing image tools](frontend/src/components/ActionPanel.tsx) · [Version and review routes](backend/src/api_routes.py)

## 5. System design and business requirements

### Proposed system design

```mermaid
flowchart LR
    U[Designers and reviewers] --> P[HTTPS reverse proxy]
    P --> W[Next.js UI]
    P --> A[FastAPI]
    A --> D[(PostgreSQL)]
    A --> S[(Private asset storage)]
    A --> Q[Job queue]
    Q --> AI[AI workers]
    Q --> IM[Image and export workers]
    AI --> H[Hosted AI provider]
    AI --> D
    AI --> S
    IM --> D
    IM --> S
    IM -.-> G[Optional Google Drive export]
```

PostgreSQL holds workspace membership, brand kits, briefs, versions, comments, approvals, and job status. Asset storage holds media files. FastAPI checks access for private project data and share links. The frontend submits work, displays progress, and loads the resulting assets after the worker records completion.

### Business requirements

| Priority | Requirement |
| --- | --- |
| Must have | A designer can go from a brand brief to approved downloadable campaign assets on desktop and mobile. |
| Must have | Owners manage brand kits and sharing, designers create versions, and guest reviewers can see only the shared version and submit feedback. |
| Must have | Users can recover job progress after reload, find approved assets, and understand failures and retry options. |
| Must have | The team can track provider spend, back up project assets and metadata, and revoke external access. |
| Later | Bulk campaigns, richer export presets, multiple AI providers, and self-hosted inference if the pilot justifies it. |

Measure time from brief to first usable draft, time to approved export, first-pass brand fit, task completion, job success rate, and cost per approved asset. Capture a baseline from the current manual process before setting improvement targets.

## 6. Delivery order, prompting, and API design

### First, make the UI excellent

Build on the responsive studio already in the checkout. Prioritize the branding flow from brief through export. Make the brand, active version, next action, and job state visible as their supporting features become available. Test intake, generation, comparison, review, revision, and export with designers on desktop and mobile. Include keyboard-only navigation and clear empty, loading, provider failure, and upload error states. Do the first UI pass against the existing API contracts. [Studio frontend](frontend/src/components/Chat.tsx) · [Shared review page](frontend/src/app/review/%5Btoken%5D/page.tsx)

### Next, improve prompts and review quality

1. Capture a structured brief with brand, objective, audience, channel, visual style, palette, dimensions, exact copy, references, and constraints. Ask a follow-up only when the answer would affect the output. Let the designer edit the brief before submitting a paid generation request.
2. Version templates for campaign visuals, poster layouts, and brand exploration. Turn the brief into visual instructions. Pass exact copy, fonts, and logos to the rendering step. Evaluate brief extraction, image generation, and visual review separately.
3. Use a review rubric covering brand fit, hierarchy, readability, dimension accuracy, and required assets. Score outputs from an initial 20–30 representative briefs with designers before switching prompt or model versions.

**Example brief.** Create a 1080 × 1080 Instagram launch post for a specialty coffee brand. Use a cream background and deep green accents. Place the product on the right and leave clear space on the left for the approved headline “Meet the Morning Blend”. Add the headline and supplied logo during export so the text and mark stay exact.

### Then, formalize the API and release process

| Area | Existing API surface | Proposed addition |
| --- | --- | --- |
| Chat and briefs | `POST /api/chat` and project brief update | Persist conversation state and version the structured brief and prompt templates. |
| Projects and review | `/api/projects`, version uploads and reviews, and `/api/reviews/{token}` | Add workspace membership, version approval, and review-link expiry. Preserve existing clients during migration. |
| Jobs and exports | `/api/agent/*` and `/api/action/*` | `POST /api/v1/jobs` returns `202 Accepted` with a job ID. `GET /api/v1/jobs/{id}` returns status and result asset IDs. Add a cancel operation for eligible jobs. |
| Brand kits and assets | Brand category, generated outputs, and project version images | Add workspace-scoped brand-kit and asset endpoints with permissions and audit history. |
| Operations | Basic FastAPI root response | Add liveness and readiness endpoints. Document the OpenAPI contract and test permissions, errors, timeouts, retries, and version compatibility. |

**Decision requested.** Approve the branding-first pilot and confirm the first brand, pilot users, preferred hosting region or on-premises requirement, expected monthly job volume, retention needs, and maximum provider spend. These inputs determine the hosting quote and load-test targets. Reserve GPU evaluation for a demonstrated data-residency, latency, utilization, or cost requirement.
