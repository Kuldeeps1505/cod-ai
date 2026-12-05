# CoD AI classroom demonstration

Keep a small directory of instructor-approved images outside the public `backend/outputs` directory. Include at least two designs for variation comparison. Use designs you can show to the class. The application copies a prerecorded design into a new output and labels it in chat, agent results, and generated project revisions.

## Rehearse offline

Set the following in `backend/.env` before starting the app. Replace the sample folder with the full path to your classroom designs. Clear conflicting values left by a different provider configuration.

```dotenv
AI_DEMO_MODE=true
AI_TEXT_PROVIDER=mock
AI_IMAGE_PROVIDER=replay
AI_VISION_PROVIDER=mock
AI_IMAGE_MODE=replay
AI_VISION_MODE=mock
AI_REPLAY_DIR=/absolute/path/to/classroom-designs
MAX_BATCH_ROWS=3
```

From `backend`, verify the library, then launch the app using the setup guide.

```bash
.venv/bin/python -m src.providers.smoke --provider replay init
.venv/bin/python -m src.providers.smoke --provider replay download
```

## Walkthrough

1. Open the studio and select **New project**. Name the project and enter a short brief. The browser remembers the project-owner access token. Use the project and review links to demonstrate how access is granted.
2. In **Design chat**, enter a brief such as “A vibrant minimalist square poster for the student art show.” Answer any clarifying questions. Explain that the two displayed designs are prerecorded. Select a design and demonstrate the existing text overlay, platform export, or campaign ZIP. Background removal is available when its rembg model has already been downloaded to the machine.
3. Upload a design to the project as the first version. Explain that the mock vision output is a fixture. It supplies a sample suggestion for the workflow.
4. Create a private review link from that version. Open it in a separate browser context on the same machine and submit feedback. Back in the owner view, refresh the change list and accept or dismiss the feedback.
5. Select the source version and choose **Generate new version from brief**. The offline library supplies a labeled prerecorded design for the new version. Use **Compare versions** to display the source and the new version side by side.
6. In **Agent Studio**, run an A/B or batch request. Keep the demonstration batch to three CSV rows. The UI shows the running request and the result or error when it finishes.

For a live official Gemini session, switch the capability settings using the setup guide and run the required smoke checks before class. If the configured image model supports editing, **Edit reference image** appears alongside regeneration. Compare the output with the approved source for unexpected visual changes. If access fails during class, switch back to the offline settings and restart the backend. Use all-mock image mode if the prerecorded library is unavailable.

CoD AI in this checkout uses project-owner and reviewer capability links. It has no separate classroom sign-in service or background job queue. The local presentation uses two browser contexts on one machine and can show project access, request progress, approved revisions, version history, feedback, and private asset storage.

[GEMINI_SETUP.md](GEMINI_SETUP.md)
