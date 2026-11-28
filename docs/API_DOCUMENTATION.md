# API documentation

The canonical prefix is `/api/v1`. The former `/api` prefix remains available. Development OpenAPI is at `http://localhost:8000/docs`. Mutating requests require `X-CoD-Request: 1` and an allowed origin when an Origin header is present. Account login sets an HttpOnly session cookie. Assets require that cookie, except for review-specific downloads with a valid guest capability.

| Route | Purpose |
| --- | --- |
| POST `/auth/register`, `/auth/login`, `/auth/logout` | Create account, start or revoke session. |
| GET, PATCH `/users/me` | Read and change display name. |
| GET, POST `/workspaces` | List membership or create a workspace. |
| PUT `/workspaces/{id}/members` | Assign a role to a registered account. |
| GET, POST `/projects` | Cursor-based project listing and personal or workspace creation. |
| GET, PUT, DELETE `/projects/{id}` | Read, change or delete a project subject to role checks. |
| POST `/projects/{id}/claim` | Claim an unowned project with its original token in JSON. |
| POST `/projects/{id}/versions`, `/versions/from-asset` | Upload validated media or save a private generated asset as a new version. |
| GET `/projects/{id}/versions/{version}/image` | Download a version through project authorization. |
| POST `/projects/{id}/versions/{version}/review`, `/regenerate`, `/restore` | Run vision review, generate a revision from accepted instructions or restore a version pointer. |
| POST, DELETE `/projects/{id}/review-links` and `/review-links/{link}` | Issue or revoke a version-scoped capability. |
| GET `/reviews/{token}`, `/reviews/{token}/image` and POST `/reviews/{token}/feedback` | Exact guest review scope. |
| GET `/projects/{id}/revision-items`, POST `/revision-items/sync`, PUT `/revision-items/{item}` | List, derive and decide revision suggestions. |
| POST `/chat`, GET `/conversations/{session}` | Update a brief and load persisted conversation history. |
| GET, POST `/assets`; GET `/assets/{id}` | Recent private assets, controlled upload and authorized download. |
| POST `/jobs`; GET `/jobs`, `/jobs/{id}`, `/jobs/{id}/result`, `/jobs/{id}/events` | Admit work, list, poll, fetch the result or stream status. |
| POST `/jobs/{id}/cancel`, `/jobs/{id}/retry` | Cancel waiting work or explicitly retry a failed job. |
| POST `/agent/*`, `/action/*`, `/design/review` | UI-compatible adapters for the same operation dispatcher. Image operations accept `asset_id`. |
| GET `/drive/status`, POST `/drive/auth-url`, GET `/drive/oauth-callback`, DELETE `/drive` | Per-user Drive connection and revocation. Drive upload is an export job. |
| GET, POST `/brand-kits`; PUT `/brand-kits/{id}` | Create reusable brand context and attach it to projects. |
| GET `/variant-groups`; PUT `/variant-groups/{id}/preference` | Saved concept comparisons and subjective preferences. |
| GET, PUT `/projects/{id}/editor` | Load and save a personal project's editable document using an expected revision. |
| GET `/projects/{id}/versions/{version}/collaboration`; POST `/annotations`; PUT `/approval` | Version-specific annotations and reviewer decisions. |

Queued responses are HTTP 202 with a `job` object and `Location` header. `Idempotency-Key` is scoped to the submitting account and normalized job input. A different payload with the same key gets 409. Authentication and private resource checks apply to polling, results and SSE. In explicit development inline mode, compatibility routes return the final result in the request.

An error has an `error` object containing `code`, `message`, `request_id` and `retryable`. Configured limits add `Retry-After`. Callers should use the code for decisions and the message for display.

### Client migration

Replace `X-Project-Token` use on private routes with account login and the session cookie. Keep tokens for explicit legacy project claims and existing version review links. Replace every filesystem path or file name input with an asset ID. Response fields named `generated_image_url`, `new_image_path` and related compatibility fields now contain opaque IDs. Build download URLs through `GET /api/v1/assets/{id}` and follow job status when the server returns 202.
