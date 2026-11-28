"""Run only against disposable local databases and mock AI providers."""

import os
import uuid
from io import BytesIO

from locust import HttpUser, between, tag, task
from PIL import Image

MODE = os.getenv("CODAI_LOAD_MODE", "current")
PREFIX = "/api" if MODE == "legacy" else "/api/v1"
image = BytesIO()
Image.new("RGB", (24, 16), "white").save(image, format="PNG")
PNG = image.getvalue()


class ProjectUser(HttpUser):
    wait_time = between(0.08, 0.18)

    def on_start(self):
        self.client.headers.update({"X-CoD-Request": "1"})
        if MODE == "current":
            email = f"load-{uuid.uuid4().hex}@example.com"
            password = "local load test only"
            self.client.post(
                f"{PREFIX}/auth/register",
                json={
                    "email": email,
                    "password": password,
                    "display_name": "Load tester",
                },
                name="register setup",
            ).raise_for_status()
            self.client.post(
                f"{PREFIX}/auth/login",
                json={"email": email, "password": password},
                name="login setup",
            ).raise_for_status()
        project = self.client.post(
            f"{PREFIX}/projects",
            json={"title": "Load test poster", "category": "general", "brief": {}},
            name="create project setup",
        )
        project.raise_for_status()
        data = project.json()
        self.project = data["id"]
        if MODE == "legacy":
            self.client.headers.update({"X-Project-Token": data["access_token"]})

    @tag("read")
    @task(8)
    def project_read(self):
        self.client.get(f"{PREFIX}/projects/{self.project}", name="read project")

    @tag("versions")
    @task(2)
    def write_version(self):
        self.client.post(
            f"{PREFIX}/projects/{self.project}/versions",
            files={"file": ("sample.png", PNG, "image/png")},
            data={"label": "Load version"},
            name="write version",
        )

    @tag("jobs")
    @task(2)
    def submit_generation(self):
        with self.client.post(
            f"{PREFIX}/jobs",
            json={"kind": "generate", "payload": {"subject": "Load poster"}},
            headers={"Idempotency-Key": uuid.uuid4().hex},
            name="submit generation",
            catch_response=True,
        ) as response:
            if response.status_code in {429, 503}:
                response.failure("Admission limited")

    @tag("batch")
    @task
    def submit_batch(self):
        content = "subject,style,palette\n" + "\n".join(
            f"Design {index},minimalist,blue" for index in range(12)
        )
        with self.client.post(
            f"{PREFIX}/agent/batch",
            files={"file": ("load.csv", content.encode(), "text/csv")},
            name="submit twelve-row batch",
            catch_response=True,
        ) as response:
            if response.status_code in {429, 503}:
                response.failure("Admission limited")
