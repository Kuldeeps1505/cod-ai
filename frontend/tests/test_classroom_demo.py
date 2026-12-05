"""Playwright smoke tests for a local CoD AI instance in replay mode."""

import os
from io import BytesIO

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

pytestmark = pytest.mark.skipif(
    not os.getenv("CODAI_E2E_URL"),
    reason="Set CODAI_E2E_URL to run against a local classroom demo.",
)


@pytest.fixture
def classroom():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.getenv("CODAI_E2E_CHROME") or None,
            args=["--disable-dev-shm-usage"],
        )
        try:
            yield browser, os.environ["CODAI_E2E_URL"].rstrip("/")
        finally:
            browser.close()


def test_prerecorded_chat_and_actionable_failure(classroom):
    browser, url = classroom
    page = browser.new_page(viewport={"width": 1500, "height": 1100})
    page.goto(url)
    expect(page.get_by_text("Classroom demo", exact=True)).to_be_visible()
    input = page.get_by_role("textbox", name="Your design prompt")
    input.fill("A cozy minimalist square poster for the student art show")
    with page.expect_response(lambda response: response.url.endswith("/api/chat")) as request:
        input.press("Enter")
    assert request.value.ok, request.value.text()
    # The planner can ask clarifying questions before it produces image output.
    for _ in range(3):
        if request.value.json()["is_complete"]:
            break
        expect(input).to_be_enabled()
        input.fill("A cozy minimalist square poster with vibrant colors")
        with page.expect_response(lambda response: response.url.endswith("/api/chat")) as request:
            input.press("Enter")
        assert request.value.ok, request.value.text()
    expect(page.get_by_text("Prerecorded design", exact=True)).to_be_visible()
    assets = request.value.json()["generated_assets"]
    assert all(asset["source"] == "prerecorded" for asset in assets)

    page.route("**/api/chat", lambda route: route.fulfill(
        status=429, json={"detail": "Gemini quota or rate limit reached. Wait or switch providers.", "code": "rate_limit"},
    ))
    expect(input).to_be_enabled()
    input.fill("Generate another concept")
    input.press("Enter")
    expect(page.get_by_text("Gemini quota or rate limit reached. Wait or switch providers.")).to_be_visible()


def test_collaboration_approval_and_private_version_comparison(classroom):
    browser, url = classroom
    owner = browser.new_page(viewport={"width": 1500, "height": 1100})
    owner.goto(url)
    owner.get_by_role("button", name="New project").click()
    owner.get_by_label("Project name").fill("Classroom poster")
    owner.get_by_role("button", name="Create project", exact=True).click()
    expect(owner.get_by_role("heading", name="Version history")).to_be_visible()
    owner.get_by_role("button", name="Upload version").click()
    image = BytesIO()
    Image.new("RGB", (30, 20), "orange").save(image, "PNG")
    owner.get_by_label("Choose a design image").set_input_files({
        "name": "poster.png", "mimeType": "image/png", "buffer": image.getvalue(),
    })
    owner.get_by_label("Version label (optional)").fill("First draft")
    owner.get_by_role("button", name="Save version and review").click()
    expect(owner.get_by_text("Mock review fixture", exact=True)).to_be_visible()
    owner.get_by_role("navigation", name="Workspace navigation").get_by_role("button", name="Projects").click()
    expect(owner.get_by_text("v1: First draft", exact=False)).to_be_visible()

    with owner.expect_response(lambda response: response.url.endswith("/review-links") and response.request.method == "POST") as created:
        owner.get_by_role("button", name="Create private review link").click()
    assert created.value.ok, created.value.text()
    review_path = created.value.json()["url_path"]
    reviewer = browser.new_page()
    reviewer.goto(f"{url}{review_path}")
    expect(reviewer.get_by_role("heading", name="Classroom poster")).to_be_visible()
    reviewer.get_by_label("Written feedback").fill("Make the title easier to read")
    reviewer.get_by_role("button", name="Submit feedback").click()
    expect(reviewer.get_by_text("Your feedback was sent to the project owner.")).to_be_visible()

    owner.get_by_role("button", name="Build / refresh change list").click()
    reviewer_instruction = owner.get_by_text("reviewer feedback · pending", exact=True).locator("..")
    reviewer_instruction.get_by_role("button", name="Accept instruction").click()
    owner.get_by_role("button", name="Generate new version from brief").click()
    expect(owner.get_by_text("v2: Regenerated design", exact=False)).to_be_visible()
    expect(owner.get_by_text("Prerecorded design", exact=False).last).to_be_visible()
    expect(owner.get_by_role("img", name="Previous project version")).to_be_visible()
    expect(owner.get_by_role("img", name="Current project version")).to_be_visible()
    assert owner.get_by_role("img", name="Previous project version").get_attribute("src") != owner.get_by_role("img", name="Current project version").get_attribute("src")
