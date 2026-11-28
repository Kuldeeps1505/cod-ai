# Threat model

## Boundaries and interests

Protected interests include private designs, collaborators' identities, model and Drive access, retained project history, and queue availability. The trust boundaries are the browser-to-edge connection, account and project scopes, the public guest capability path, external URLs and AI responses, and private stores and broker credentials.

```mermaid
sequenceDiagram
  actor Browser
  participant API
  participant DB
  Browser->>API: Account login from allowed origin
  API->>DB: Read account and audit session issue
  API->>API: Verify Argon2id and generate random secret
  API->>DB: Store token digest and expiry
  API-->>Browser: HttpOnly session cookie
  Browser->>API: Protected request with cookie
  API->>DB: Validate session, workspace role and resource
  API-->>Browser: Authorized data or scoped error
```

```mermaid
flowchart TD
  R[Private request] --> S{Valid session}
  S -- no --> D[401]
  S -- yes --> O{Owner or permitted workspace role}
  O -- no --> X[404 for private resource]
  O -- yes --> Y[Read or authorized mutation]
  G[Guest review capability] --> L{Valid and unexpired for this version}
  L -- no --> X
  L -- yes --> H[Read shared version and submit bounded feedback]
```

| Risk | Mitigations | Residual concerns |
| --- | --- | --- |
| Account misuse or privilege changes | Password hashing, revocation, rate limits and scoped role checks. | Email verification, MFA, password recovery and organization identity are unavailable. |
| Asset or guest link disclosure | Private buckets, database access checks, expiry, no-store responses and no-referrer headers. | A guest can redistribute a valid capability. Short presigned URLs remain usable through their expiry. |
| Resource exhaustion | Request sizes, bounded image sizes, concurrency, quotas, job caps and controlled retries. | Capacity planning in the target deployment is still required. |
| Untrusted websites and model output | SSRF-aware transport, timeouts, typed extraction and data-only color ingestion. | Network-level egress ACLs and independent penetration testing remain deployment concerns. |
| Credentials and provider secrets | Environment injection and encrypted OAuth storage. App logs avoid raw request targets and provider exception values. | Rotate keys and audit upstream proxy logs. Validate the secret source and TLS configuration before staging. |
| Multi-tenant leaks | Owner or membership predicates and narrowly scoped results. | Workspace-owned generated assets and shared editable canvases need their own authorization design. |
