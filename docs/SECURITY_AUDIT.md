# Security audit

| Area | Control | Verification |
| --- | --- | --- |
| Account identity | Argon2id, opaque digests in PostgreSQL, HttpOnly cookies, session expiry and revocation. | Authorization and session regressions, browser login/logout. |
| Request origin | Exact CORS values and required custom header for mutations. TLS and Secure cookies in staging and production. | Allowed and denied origin tests. |
| Workspace and projects | Per-action role checks and account scope. Original secret required for explicit legacy claim. | Member role changes, cross-workspace reads and edits, claim attempt and replay. |
| Assets and path access | Opaque validated IDs, owned metadata, private S3/local storage and canonical internal filenames. | Anonymous and cross-account access tests, real MinIO, browser protected download. |
| Review links | Cryptographic capabilities scoped to the exact version with expiry and manual revocation. | Guest image, unrelated project/version and expiry tests. |
| Drive OAuth | Session-bound one-time state, PKCE, Drive file scope, encrypted per-user tokens, revocation. | Mocked callback, wrong session, replay, encryption and disconnect coverage. |
| SSRF and prompt context | HTTP(S), validated DNS records, pinned peer, redirect revalidation, bounded fetches and validated theme color only. | Regression checks rejecting private resolution. |
| Request and quota controls | Pydantic and upload sizes; Redis counters with TTL, Retry-After and bounded job admission. | Malformed upload and CSV tests, Redis outage behavior and measured queue saturation. |
| Error and log hygiene | Stable error envelopes and correlation IDs. Route templates protect review tokens and OAuth parameters. | Request tests and inspection of structured integration logs. |
| Supply chain | Hash-locked Python dependencies, npm lock, CI advisory and image-scan jobs. | See the test report for the scans that ran locally. |

Application deployments must protect database credentials, bucket policies and encryption keys. Grant the runtime only the relevant object prefixes. Retain encryption key rotation material for existing Drive grants. Frontend review pages use a no-referrer policy. Infrastructure and proxy logs should exclude raw review paths and OAuth query strings.

The application-wide admin field grants no workspace access. Optional Google login, account recovery, invite verification, and step-up authentication are future changes. Live Drive connectivity and provider calls require their corresponding credentials. The restrictions and logging choices follow the [Google OAuth web-server guidance](https://developers.google.com/identity/protocols/oauth2/web-server) and [token storage practices](https://developers.google.com/identity/protocols/oauth2/resources/best-practices).
