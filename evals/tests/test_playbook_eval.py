"""The playbook's drafting is measured on the request the product makes.

The answer-key stand-in answers here, so the counts say the report's plumbing works and
nothing about how well a model drafts.
"""

from __future__ import annotations

from typing import Any

import pytest
from app import llm
from app.enums import ConfigKind
from app.guide import drafting, passages, prompts
from uw_evals import playbook
from uw_evals.playbook import PlaybookAnswerKey
from uw_synth.inputs import PLAYBOOK


def _no_configured_model() -> llm.ModelClient:
    raise AssertionError("the configured model was asked, not the one handed in")


def test_the_drafting_report_asks_through_the_products_request_builder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[dict[str, Any]] = []
    build = drafting.request

    def request(*args: Any, **kwargs: Any) -> llm.Reply:
        asked.append(kwargs)
        return build(*args, **kwargs)

    monkeypatch.setattr(drafting, "request", request)
    monkeypatch.setattr(llm, "get_client", _no_configured_model)
    model = PlaybookAnswerKey()

    result = playbook.drafting_report(model)

    # One request, built by the product for a playbook, put to the client handed in.
    assert len(asked) == 1
    assert asked[0]["kind"] == ConfigKind.PLAYBOOK
    assert asked[0]["client"] is model
    assert model.calls == [prompts.PLAYBOOK_DRAFT_TASK]
    # The comparison with the answer key still runs on the answer.
    assert result.measured and result.model == playbook.MODEL
    assert result.expected == {"rule": 35, "look for": 59, "note": 15}
    assert result.right_kind == result.expected
    assert result.rules_exact == 35
    assert result.differences == []


def test_the_request_is_the_one_an_upload_makes_for_a_first_playbook_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The task, prompt version, schema and output limit are the product's, and the prompt
    holds the eval's own industry types and no examples or added fields."""
    seen: list[dict[str, Any]] = []

    class Capture:
        model = "capture"

        def structured(self, **kwargs: Any) -> llm.Reply:
            seen.append(kwargs)
            raise llm.ModelUnavailable("captured")

    monkeypatch.setattr(llm, "get_client", _no_configured_model)

    result = playbook.drafting_report(Capture())

    assert not result.measured and result.reason == "captured"
    (call,) = seen
    assert call["task"] == prompts.PLAYBOOK_DRAFT_TASK
    assert call["prompt_version"] == prompts.PLAYBOOK_DRAFT_VERSION
    assert call["schema"] == prompts.PLAYBOOK_DRAFT_SCHEMA
    assert call["max_tokens"] == drafting.MAX_OUTPUT_TOKENS
    industries = drafting.industry_names(playbook._vocabulary())
    assert industries
    assert call["system"] == prompts.playbook_draft_system(industries, "")
    split = passages.split(PLAYBOOK.name, None, PLAYBOOK.read_bytes())
    (part,) = call["parts"]
    assert part.kind == "text"
    assert part.text == prompts.draft_text(
        drafting.references(split.passages), split.references, []
    )
