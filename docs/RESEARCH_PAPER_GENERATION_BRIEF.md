# Research Paper Generation Brief: CoD AI

This document is a reusable, self-contained brief and prompt for generating a rigorous research paper about the CoD AI project. It distinguishes repository-verified facts from research proposals. It is not evidence that a user study or benchmark has already taken place.

## 1. Recommended research direction

**Working title:** *From Natural-Language Briefs to Reviewable Visual Concepts: Design and Evaluation of an LLM-Assisted Creative Workflow*

**Research focus:** Study whether a workflow that structures a user's design brief, generates visual concepts, and supports review and revision helps people complete design tasks more effectively than a direct text-to-image workflow.

**Recommended paper type:** An empirical design-and-evaluation paper, but only after the proposed study has been run and its data analyzed. Before then, write this as a system design and evaluation protocol paper. Do not write an empirical-results paper from repository inspection alone.

**Why this topic fits the project:** CoD AI already implements a connected workflow spanning natural-language brief parsing, prompt construction, image generation, visual review, project versions, reviewer feedback, and revision suggestions. Its repository also contains refinement, concept comparison, trend injection, batch generation, and image-export tools. This makes the project a useful prototype for investigating workflow-level support for creative tasks. The repository does not establish that the workflow improves design quality, speed, usability, or brand fit; those are research questions to test.

## 2. Project dossier: facts supported by the repository

Use the following as implementation facts, not as evidence of user benefit or model quality.

### Product and system

- The project is a web-based AI-assisted design and content-creation application, named CoD AI.
- The frontend is built with Next.js, React, and TypeScript. The backend is a FastAPI application written in Python.
- `backend/main.py` mounts the API under `/api` and serves generated output files from a local `outputs` directory.
- The principal design brief fields include subject, use case, style, palette, aspect ratio, medium, mood, and exact text to include.
- `backend/src/brief_parser.py` asks a hosted instruction-following model to extract brief fields as JSON, with a keyword-based fallback when provider credentials are absent or a call/parsing fails. The configured model string in that module is `Qwen/Qwen2.5-72B-Instruct`.
- `backend/src/prompt_enricher.py` converts brief fields into a short text prompt. The Phase 1 baseline omitted aspect ratio and exact text. A separate, reviewable prompt patch (`bf7f85f`) now includes both as text instructions; the image provider call still does not set image dimensions, so a textual ratio is not a guarantee of output geometry.
- `backend/src/flux_client.py` calls Hugging Face Inference API using `black-forest-labs/FLUX.1-schnell`. It saves results locally and generates a placeholder image when no token is configured or a provider call raises an exception. Such placeholder results must not be treated as model outputs in an evaluation.
- The design-review module sends an image and user brief to a configurable vision model (default `Qwen/Qwen2.5-VL-7B-Instruct`) and validates a structured review response. Its instructions distinguish visible observations from unverified properties and include limitations.
- Additional modules implement prompt refinement, two-concept generation, trend-keyword injection, CSV batch generation, image manipulation/export actions, and optional Google Drive integration.
- Chat session state is held in an in-memory dictionary in `backend/src/api_routes.py`; it is not durable across backend process restarts. Project records, versions, and the new `study_trials` provenance records are stored through `backend/src/project_store.py`, which supports SQLite and PostgreSQL configuration.
- The `study-instrumentation` branch adds an opt-in study mode, a direct-prompt Condition A, Condition B trial linkage, acceptance timing, provider/mock gates, and a save-and-review path that associates the selected generated image with its project version. Enable both `CODAI_STUDY_MODE=true` in the backend and `NEXT_PUBLIC_CODAI_STUDY_MODE=true` in the frontend. The study workflow is instrumentation code only; it has not been run with participants.
- During study mode, the API rejects the refinement, two-concept, trend, batch, Drive, image-transformation, generic upload, and public review-link routes. Review and version operations needed by Condition B remain available through the trial-linked flow.
- The frontend exposes the creative chat, project workflow, study controls, and a shared review page (the latter is disabled in study mode). Backend routes include project/version operations, shared review links, reviewer feedback, design review, generation, agent actions, and study trial operations.

### Existing tests and evidence

- Baseline tests in `backend/tests` cover brief parsing and fallback behavior, prompt enrichment, image tools, design-review response validation and upload handling, project/version persistence, review links, feedback, revision items, and SQLite-to-PostgreSQL migration behavior. New instrumentation tests cover synthetic trial gates, the Condition A and B record paths, study-mode feature blocking, and preservation of the non-study chat response shape.
- `analysis/` contains analysis functions for gate statistics, RCS, mixed-effects models, paired effect size, ICC, weighted kappa, log-time, and gate-failure sensitivity. Its unit tests use only clearly labelled SYNTHETIC data generated in memory.
- These are software behavior tests. They do not measure participant outcomes, comparative visual quality, brand consistency, time saved, or production reliability.
- Repository inspection did not identify a study dataset, pre-registered experiment, user-study results, or a benchmark of generated designs. Do not infer any from the presence of generated files or tests.

### Known experimental confounds and scope limits

- The image-generation client can return mock placeholder images when configuration is missing or provider calls fail. Study records now store provider status and `mock_flag`; the validity gate fails mock outputs.
- Prompt parsing can use either a remote model or a rule-based fallback. Study records now store the parser mode used for generation.
- The trend module may use a live Google Trends RSS feed or randomly selected curated terms; it does not provide a stable, versioned trend corpus. The appended phrase includes the hard-coded year `2025`. Avoid claiming trend freshness or causal benefit without redesigning and logging the treatment.
- The refinement loop returns the last iteration as `best_image_path`; the code does not perform an objective image-quality comparison. Do not describe this as validated optimization or an automatically selected best image.
- The A/B agent creates two prompt interpretations and images for side-by-side comparison. The implementation alone is not a randomized controlled A/B experiment and has no built-in statistical analysis.
- A successful model/API response or passing unit test is not evidence of a useful, safe, attractive, or brand-compliant design.
- This project is a prototype. Do not claim production readiness, scalability, user adoption, or generalized effectiveness from code inspection.

### Useful source files

- Architecture and proposed roadmap: [`SYSTEM_DESIGN_AND_INFRASTRUCTURE.md`](./SYSTEM_DESIGN_AND_INFRASTRUCTURE.md)
- API and chat/project routes: [`backend/src/api_routes.py`](../backend/src/api_routes.py)
- Models and request schemas: [`backend/src/schemas.py`](../backend/src/schemas.py)
- Brief parsing: [`backend/src/brief_parser.py`](../backend/src/brief_parser.py)
- Prompt construction: [`backend/src/prompt_enricher.py`](../backend/src/prompt_enricher.py)
- Image generation: [`backend/src/flux_client.py`](../backend/src/flux_client.py)
- Visual design review: [`backend/src/design_review.py`](../backend/src/design_review.py)
- Project and version persistence: [`backend/src/project_store.py`](../backend/src/project_store.py)
- Additional agents: [`backend/src/ab_test_agent.py`](../backend/src/ab_test_agent.py), [`backend/src/refinement_agent.py`](../backend/src/refinement_agent.py), [`backend/src/trend_agent.py`](../backend/src/trend_agent.py), and [`backend/src/batch_agent.py`](../backend/src/batch_agent.py)
- Automated tests: [`backend/tests/`](../backend/tests/)

## 3. Draft research framing

### Problem statement

Text-to-image systems accept prompts but leave users to translate an incomplete creative brief into effective visual instructions, assess whether generated images satisfy their requirements, and communicate revisions. This project implements a prototype that combines brief extraction, prompt construction, image generation, structured visual review, and versioned feedback. The open question is whether integrating these steps into a single workflow improves task outcomes compared with direct prompting, and for which users and design tasks.

### Research questions

- **RQ1:** How does an LLM-assisted brief-to-review workflow affect task completion time and requirement coverage compared with direct text-to-image prompting?
- **RQ2:** How do participants and independent reviewers rate the visual quality, brief fit, and usability of outputs from the two workflows?
- **RQ3:** Which workflow stages (brief clarification, prompt construction, visual review, or feedback/revision) do participants perceive as helpful, burdensome, or difficult to trust?

Keep the study focused. RQ3 can be explored qualitatively rather than treated as a causal claim about individual components.

### Provisional contribution claims

Use these as intended contributions, not established results:

1. A documented, implementable workflow that connects natural-language design briefs to generated visual concepts and reviewable revisions.
2. An empirical comparison of that workflow with a direct-prompt baseline, using measures tied to task completion and stated requirements.
3. Design implications for human oversight, traceability, and evaluation in AI-assisted creative tools.

Do not claim novelty or priority until related work has been searched and compared carefully.

### Proposed study design (to be finalized before data collection)

- Use a **within-subject, counterbalanced** comparison where each participant completes multiple matched design briefs using both conditions:
  - **Baseline:** participant enters a prompt directly through the in-app Condition A study panel, which calls the same image-generation provider.
  - **Workflow condition:** participant uses the CoD AI brief and review workflow.
- Keep the generation model, access settings, image dimensions, number of attempts, and task difficulty as comparable as practical. Log unavoidable differences and provider failures.
- Randomize or counterbalance task/condition order to reduce learning and order effects. Use equivalent but not identical briefs across conditions where feasible to reduce carryover.
- Recruit the intended user population (for example, people with some visual-design or marketing experience) and report inclusion criteria, recruitment, exclusions, and participant characteristics. Do not invent a sample size. Determine it from a power analysis or justify it as a pilot/feasibility study before collection.
- Define the primary outcome before data collection. Candidate primary outcome: blinded evaluator score for **requirement coverage**. Candidate secondary outcomes: time to an acceptable deliverable, brief-fit/visual-quality ratings, number of revisions, task completion, and usability ratings.
- Build a rating rubric before collection. Have **[NUMBER OF RATERS TO BE SPECIFIED BY AUTHORS]** independent raters assess anonymized outputs without knowing the condition. Define scale anchors for requirement coverage, brief fit, visual hierarchy/readability, and overall usefulness. Report inter-rater agreement and the analysis method.
- Capture time, condition, task, prompts/briefs, model and provider identifiers, prompt/parser mode, generation success/failure, mock-output status, attempts, revisions, review JSON, version linkage, and software commit. The study record now captures the specified generation/review provenance and computes `v = g_prov * g_real * g_log`; ratings provenance remains author-supplied. Avoid storing personal or commercially sensitive briefs without informed consent and a retention plan.
- Analyze paired outcomes with methods appropriate to their distributions and the pre-registered analysis plan. Report effect sizes and confidence intervals, not only p-values. Treat qualitative interviews or comments with a stated coding procedure and report how themes were derived.
- Report model/provider versions, dates, configuration, and any changes. Hosted inference may change over time; describe this as a reproducibility limitation.

### Ethics and limitations to address

Obtain informed consent and any required institutional ethics review before recruiting people. Explain that AI-generated design feedback is fallible; do not use the design-review output as professional, legal, accessibility, trademark, or safety certification. Protect participant and client data, clarify hosted-provider data handling, remove identifying details from published examples, and address image/model licensing and attribution. Discuss small or convenience samples, subjective design ratings, provider/model drift, task-specificity, fallback behavior, and the difference between prototype evaluation and real-world adoption.

## 4. Provisional abstract draft (proposal, not findings)

AI-assisted image generation can produce visual concepts from text, but users must still translate creative requirements into prompts, judge whether generated outputs satisfy those requirements, and direct revisions. This paper examines CoD AI, a web-based prototype that links structured design-brief extraction, prompt construction, hosted text-to-image generation, structured visual review, and versioned feedback. We propose a counterbalanced within-subject study comparing this workflow with direct text-to-image prompting on matched design tasks. The evaluation will measure task completion time, blinded requirement-coverage and visual-quality ratings, revision activity, and participant-reported usability, while recording model configuration, fallback behavior, and provider failures. Independent raters will assess anonymized outputs using a pre-defined rubric, and quantitative analysis will report paired effect estimates and uncertainty; participant comments will be analyzed using a documented qualitative method. No participant results are available from the repository, so this draft makes no effectiveness claim. The study is intended to identify whether workflow integration improves measurable task outcomes, what parts of the process users value, and what limitations arise when language and vision models mediate creative work. Results, sample characteristics, and conclusions must be added only after the study is conducted.

## 5. Copy-paste prompt for an LLM

```text
You are an academic research-writing assistant specializing in human-computer interaction, generative AI, and creative tools. Draft a rigorous research paper using the project dossier and proposed study below.

NON-NEGOTIABLE EVIDENCE RULES
1. Treat the "Verified project facts" as the only evidence about what the current software implements.
2. The repository has no reported participant study, benchmark, or measured outcome. Do not invent participants, sample sizes, data, statistical results, quotations, improvements, user feedback, or completed experiments.
3. The study in this brief is proposed, not completed. Unless the user supplies real study data, write the manuscript as a research protocol/system-design proposal. Use future tense for proposed methods and do not write a Results section as if findings exist. Include explicit placeholders such as [TO BE MEASURED] where empirical values are needed.
4. Distinguish implemented features from planned research methods and from future product recommendations. Do not imply that the code implements the proposed experiment.
5. Do not claim that the system is more effective, usable, accurate, novel, scalable, safe, or production-ready without appropriate evidence.
6. Do not fabricate references, titles, authors, venues, publication dates, DOIs, or claims attributed to research. Search for primary scholarly sources if browsing is available. Verify each citation against a real source and ensure it supports the sentence cited. If browsing is unavailable, insert clearly marked citation-needed placeholders and a source-search checklist rather than making up references.
7. Prefer peer-reviewed research and primary technical/model documentation for technical claims. Separate academic related work from project implementation facts. Use one consistent citation style (APA 7 unless the target venue specifies otherwise).
8. Explain limitations, uncertainty, confounds, ethics, hosted-model drift, privacy, and the restricted generalizability of a prototype evaluation.

PROVISIONAL TITLE
From Natural-Language Briefs to Reviewable Visual Concepts: Design and Evaluation of an LLM-Assisted Creative Workflow

PROJECT CONTEXT (VERIFIED IMPLEMENTATION FACTS)
- CoD AI is a web-based design/content-creation prototype with a Next.js/React/TypeScript frontend and Python/FastAPI backend.
- It has structured design-brief fields (subject, use case, style, palette, aspect ratio, medium, mood, exact text); an LLM-backed brief parser with a keyword fallback; prompt construction; hosted FLUX.1-schnell image generation; structured vision-model design review; project/version persistence; review links and feedback; and refinement, two-concept comparison, trend-keyword, batch, and image-export tools.
- The parser module specifies Qwen/Qwen2.5-72B-Instruct. The visual reviewer defaults to Qwen/Qwen2.5-VL-7B-Instruct and is configurable. The image client specifies black-forest-labs/FLUX.1-schnell via Hugging Face Inference API.
- Project storage supports SQLite and PostgreSQL configuration. Chat session state is in backend process memory. Generated outputs are written to local disk.
- The prompt constructor now includes all eight requested fields, with aspect ratio and exact text expressed as prompt instructions rather than provider-level output controls. The code is a prototype, not a validated research instrument.
- If provider configuration is missing or image generation fails, the image client can return a mock placeholder. Brief parsing may fall back to keyword extraction. Record these modes and do not misclassify fallback/mock outputs as normal model outputs.
- The refinement loop returns its last generated image as "best" without objective comparison. The A/B agent generates two concept variants but does not conduct statistical A/B testing. Trend injection may use a live feed or randomly selected curated terms and does not provide stable, versioned trend data.
- Existing backend tests check software behaviors such as parsing, persistence, route handling, image validation, and response schemas. They are not human-subject or output-quality evaluations.
- Repository inspection revealed no study dataset, participant findings, benchmark, or measured user outcomes. Do not state findings.

RESEARCH PURPOSE
Evaluate whether integrating brief structuring, prompt construction, image generation, visual review, and revision support helps users complete design tasks compared with direct text-to-image prompting. Treat this as an open research question.

RESEARCH QUESTIONS
RQ1: How does an LLM-assisted brief-to-review workflow affect task completion time and requirement coverage compared with direct text-to-image prompting?
RQ2: How do participants and independent reviewers rate visual quality, brief fit, and usability across the two workflows?
RQ3: Which workflow stages do participants perceive as helpful, burdensome, or difficult to trust?

PROPOSED STUDY (NOT YET CONDUCTED)
- Proposed within-subject, counterbalanced study with matched design tasks and two conditions: (A) direct prompting using the same image-generation provider, and (B) the CoD AI brief-and-review workflow.
- Keep model/provider, dimensions, generation opportunities, and task difficulty comparable where possible; report deviations and failures.
- Recruit the target population using documented criteria. Do not pick or claim a sample size without power analysis or a clearly justified pilot rationale.
- Predefine a primary outcome (suggested: blinded requirement-coverage rating) and secondary outcomes (task time, brief fit, visual-quality ratings, revision activity, usability, and qualitative feedback).
- Use anonymized outputs and **[NUMBER OF RATERS TO BE SPECIFIED BY AUTHORS]** independent raters; define rating anchors and report inter-rater agreement.
- Log condition, task, time, attempts, revisions, prompt/parser mode, model/provider/version, failures, mock-output status, and rating provenance.
- Use an analysis plan appropriate to paired data; report effect sizes and uncertainty. Describe the qualitative analysis method if interviews/comments are collected.
- Obtain appropriate ethics review and informed consent before human-subject research. Define privacy, retention, and hosted-provider data handling.
- This is a proposal only until actual data is supplied.

PAPER OUTPUT REQUIREMENTS
Write a coherent, publication-style manuscript with:
1. Title
2. Abstract (clearly label as protocol/proposal if no results are supplied)
3. Keywords
4. Introduction: problem, motivation, gap, scope, research questions, and contributions
5. Related work: verified scholarly literature on text-to-image creative workflows, prompt engineering/brief elicitation, human-AI co-creation, evaluation of generated visual artifacts, and human oversight. Synthesize rather than list papers.
6. System and workflow: accurately describe only implemented features; include a text architecture/workflow diagram if useful; flag fallback behavior and prototype boundaries.
7. Research questions and hypotheses (hypotheses only when theory and outcomes justify directional predictions; otherwise use research questions)
8. Proposed method: design, participants/sample rationale placeholder, tasks, conditions, procedure, measures, rubric, logging, analysis plan, ethics, and reproducibility details
9. Results: if no data were supplied, do not fabricate results; instead omit this section or clearly title it "Planned analysis" and provide placeholders
10. Discussion: until results exist, label this "Expected contributions and implications" and avoid claiming outcomes
11. Limitations and threats to validity
12. Conclusion written as a proposal conclusion, not as a report of demonstrated efficacy
13. Verified references

WRITING AND QUALITY BAR
- Target approximately 4,000–6,000 words excluding references, unless the venue requires another length.
- Use precise, restrained academic prose. Define "brief-to-visual workflow" and every measured construct.
- Make a clear distinction between system description and evaluation evidence.
- Avoid marketing language, unsupported novelty claims, causal claims unsupported by the design, and anthropomorphic claims about models.
- Ensure every research question maps to a measure and analysis. Ensure every stated contribution is supported by the paper.
- Include a compact table mapping RQ → construct → measure → analysis.
- Include a reproducibility checklist and an explicit "Evidence gaps / data required before empirical submission" checklist.
- Mark missing study values visibly as [TO BE SPECIFIED] or [TO BE MEASURED]. Never silently fill them with plausible numbers.
- End with a short list of concrete information the authors must supply before converting this proposal into an empirical paper.

Before drafting, list any critical missing inputs. If those inputs are absent, proceed with a clearly labeled protocol paper and use placeholders; do not pause to invent them.
```

## 6. Information authors must supply before an empirical paper is final

- Intended venue, paper type, word limit, and required citation style.
- Whether the paper is a proposal/protocol or reports a completed evaluation.
- Participant population, recruitment, inclusion/exclusion criteria, sample size rationale, consent, and ethics approval.
- Study tasks and condition protocol, randomization/counterbalancing procedure, and generation limits.
- Actual model/provider versions, dates, settings, prompt templates, and treatment of fallback or failed generations.
- Pre-specified primary/secondary outcomes, rating rubric, rater training, inter-rater reliability, and analysis plan.
- Anonymized results and analysis artifacts: participant flow, descriptive statistics, exclusions, effect estimates, uncertainty intervals, qualitative coding method, and relevant negative or null findings.
- Data/privacy plan, licensing and attribution for example images, and permission to publish any participant- or client-provided materials.
- Verified related-work sources and any novelty claim supported by that literature review.

**Bottom line:** The repository provides a credible prototype and a concrete basis for a research protocol. It does not by itself provide evidence for an empirical claim that the workflow improves creative outcomes.
