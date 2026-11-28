# Initial audit

Baseline revision: `5613d84`. The tracked working tree was clean before implementation. The ignored backend environment file was left in place and its values were neither printed nor used for live service testing. The repository included 33 tracked output files and 30 tracked bytecode files.

| Priority | Confirmed finding | Source at baseline |
| --- | --- | --- |
| P0 | The API served the whole outputs directory anonymously. Processing and Drive accepted caller-chosen file paths. | `backend/main.py`, `backend/src/api_routes.py` |
| P0 | Projects used a bearer capability stored by the browser. Creation, AI and image operations, and Drive authorization had no account identity. | `backend/src/project_store.py`, `frontend/src/components/Chat.tsx`, `backend/src/api_routes.py` |
| P0 | Drive loaded a shared plaintext token file. The OAuth callback exchanged a code without validating state. | `backend/src/drive_service.py` |
| P0 | Brand scraping trusted URL resolution and redirects and read unbounded response content. | `backend/src/brand_scraper.py` |
| P0 | Credentialed CORS permitted all origins. Several API responses exposed raw exception messages. Request and upload controls varied by action. | `backend/main.py`, `backend/src/api_routes.py` |
| P0 | Image generation returned mock success on missing credentials or provider errors. Brief updates preserved old values even after a user explicitly changed them. | `backend/src/flux_client.py`, `backend/src/brief_parser.py`, `backend/src/prompt_enricher.py` |
| P0 | Version numbering read the maximum and then wrote it without serializing concurrent writers. Public review links could be revoked and lacked expiration. | `backend/src/project_store.py` |
| P0/P1 | Project access repeatedly initialized tables, opened direct PostgreSQL connections, and called synchronous work from asynchronous handlers. Conversations were process-local. | `backend/src/project_store.py`, `backend/src/api_routes.py` |
| P1 | AI and image operations ran inside requests. Refinement critiqued prompts and selected the final iteration. Trend provenance was absent. | `backend/src/api_routes.py`, `backend/src/refinement_agent.py`, `backend/src/trend_agent.py` |
| P1 | No container stack, CI, infrastructure definitions, operational telemetry, or frontend tests existed. | Tracked tree and configuration |

## Recorded baseline

| Check | Outcome |
| --- | --- |
| Python dependencies | System Python lacked pytest, Ruff and mypy. Installed into `/tmp/cod-ai-venv` after sandbox DNS blocked registry access. |
| Ruff lint and format | 105 lint findings with effective host defaults. Format check reported 21 files. |
| mypy | 18 errors in 8 files. |
| ESLint | 14 errors and 12 warnings. |
| TypeScript | Standalone `tsc` failed because generated Next.js route types were absent. |
| Next.js build | Failed to fetch Geist and Geist Mono from Google Fonts. |
| npm installation audit | 12 advisories, including 7 moderate, 4 high, and 1 critical. |
| Pytest | 13 passed in an isolated Git archive with provider credentials unset. |
| Docker | Client present. The sandbox could not access the Docker daemon socket. |
