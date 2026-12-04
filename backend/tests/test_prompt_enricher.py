import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.prompt_enricher import enrich_prompt
from src.schemas import DesignBrief


def test_prompt_builder_includes_aspect_ratio_and_verbatim_text():
    exact_text = "NORTHSIDE SCIENCE DAY"
    prompt = enrich_prompt(DesignBrief(
        subject="a community science fair",
        aspect_ratio="1:1",
        text_to_include=exact_text,
    ))

    assert "1:1 aspect ratio" in prompt
    assert f'"{exact_text}"' in prompt


def test_prompt_builder_leaves_unspecified_fields_out():
    prompt = enrich_prompt(DesignBrief(subject="a community science fair"))

    assert "aspect ratio" not in prompt
    assert "exact text" not in prompt