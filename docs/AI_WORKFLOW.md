# AI workflow

```mermaid
sequenceDiagram
  participant User
  participant API
  participant DB as PostgreSQL
  participant Worker
  participant AI as Hugging Face
  participant Store as Private storage
  User->>API: Prompt or reply to a clarification
  API->>API: Extract and validate a brief patch
  API->>DB: Commit conversation turn
  alt a clarification remains
    API-->>User: Next question
  else generate
    API->>DB: Commit generation job and request signature
    API-->>User: 202 and job identifier
    Worker->>AI: Generate variations from an enriched prompt
    Worker->>Worker: Apply exact text overlay where requested
    Worker->>Store: Save private bytes
    Worker->>DB: Publish result and asset metadata
    User->>API: Reopen preview or use it in a project
  end
```

Prompt construction carries subject, use case, style, mood, color, aspect ratio, platform and validated brand context. A finite mapping supplies provider image sizes with a square fallback. Exact wording is typeset with Pillow when requested. Rule-based extraction remains available for incomplete or unavailable text-model output. A generation provider error returns a real failure. Mock images and simulated reviews require explicit development or test flags.

```mermaid
flowchart TD
  A[Generate candidate] --> B[Evaluate actual PNG using vision]
  B --> C[Score structured visual criteria]
  C --> D{Threshold or iteration or time limit}
  D -- continue --> E[Revise using visible findings]
  E --> A
  D -- stop --> F[Select highest scoring candidate]
  F --> H[Save prompts, scores and images in job result]
```

The weighted rubric covers adherence, brand, hierarchy, composition, color, readability, typography, platform fit and accessibility. The score is a model-assisted assessment. The deterministic regression uses three evaluated images and verifies that the first image can win. Human calibration and provider billing data remain unverified.

Brand kits supply project styles, palettes, guidelines and prohibited elements. A brand URL contributes only a validated theme color. Trend output includes its provenance and a retrieval time for external data. Curated suggestions are labeled as such. A/B variant groups record subjective preference and comments without making conversion claims.

```mermaid
flowchart LR
  V[Design version] --> R[AI review]
  V --> H[Guest or workspace feedback]
  R --> Q[Revision candidates]
  H --> Q
  Q --> D[Accept, edit or dismiss]
  D --> G[Generate from accepted instructions]
  G --> P[Preview and save a new version]
  P --> C[Compare or restore]
```

Revision jobs extract visible information from the source image and reuse approved instructions and the project brief. The current generator is text-to-image. It carries preservation instructions in the prompt, and preservation of specific pixels or layers requires the editor or another provider capability.

Sources for the provider contract and input dimensions are in the [Hugging Face inference documentation](https://huggingface.co/docs/huggingface_hub/en/package_reference/inference_client).
