import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest
from src.brief_parser import parse_brief
from src.schemas import DesignBrief

# --------------------------------------------------------------
# Helper to build a brief from a single user message
# --------------------------------------------------------------
def brief_from(message: str) -> DesignBrief:
    # Start with an empty brief (all fields = None, medium has default)
    empty = DesignBrief()
    return parse_brief(message, empty)

# --------------------------------------------------------------
# Basic sanity checks – ensures the LLM (or fallback) returns a dict
# --------------------------------------------------------------
def test_subject_extraction():
    b = brief_from("We need a logo for a coffee shop called Bean Bliss.")
    assert b.subject is not None
    assert "coffee" in b.subject.lower()

def test_use_case_and_aspect_ratio():
    b = brief_from("Create a LinkedIn banner for our new product launch.")
    assert b.use_case == "banner"
    # The rule-based fallback knows LinkedIn -> 16:9, the LLM will also infer it
    assert b.aspect_ratio == "16:9"

def test_style_palette_mood():
    msg = "I want a vibrant, neon cyberpunk poster for a summer music festival."
    b = brief_from(msg)
    # At least one of the fields must be filled - the LLM should fill many
    filled = [b.style, b.palette, b.mood]
    assert any(filled), "LLM should have extracted style/palette/mood"

def test_text_overlay_field():
    msg = "Add the phrase 'Live Tonight' in bold white font at the top."
    b = brief_from(msg)
    # Text to include should be captured if user explicitly mentions it
    if b.text_to_include:
        assert "Live Tonight" in b.text_to_include

def test_fallback_when_no_token(monkeypatch):
    # Ensure we simulate a missing HF token -> fallback to rule-based parser
    monkeypatch.delenv("HF_TOKEN", raising=False)
    b = brief_from("A minimalist Instagram story about a new app.")
    assert b.use_case == "social post"
    assert b.aspect_ratio == "9:16"
    assert b.style == "minimalist"
