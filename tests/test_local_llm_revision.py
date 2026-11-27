"""Regression test: `LocalTransformersLLM.revision` must actually reach
BOTH `AutoTokenizer.from_pretrained` and `AutoModelForCausalLM.
from_pretrained` -- a real bug caught by review: `scripts/
run_m5_pilot.py` resolves an exact model commit SHA and records it in
provenance/the fingerprint, but `LocalTransformersLLM` had no
`revision` field at all, so the weights actually loaded could silently
diverge from what provenance claimed (e.g. an unpinned `main` moving
between resolving the SHA and loading the model, or a stale local
cache used for one loader call but not the other). No GPU, no real
model download -- both loaders are mocked.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from oversight_lens.local_llm import LocalTransformersLLM


def test_revision_is_passed_to_both_tokenizer_and_model_loader():
    fake_tokenizer = MagicMock()
    fake_model = MagicMock()
    fake_model.eval.return_value = fake_model

    with (
        patch("oversight_lens.local_llm.AutoTokenizer.from_pretrained", return_value=fake_tokenizer) as mock_tok,
        patch("oversight_lens.local_llm.AutoModelForCausalLM.from_pretrained", return_value=fake_model) as mock_model,
    ):
        LocalTransformersLLM(model_name_or_path="fake/model", revision="abc123deadbeef", device="cpu")

    assert mock_tok.call_args.args[0] == "fake/model"
    assert mock_tok.call_args.kwargs.get("revision") == "abc123deadbeef"
    assert mock_model.call_args.args[0] == "fake/model"
    assert mock_model.call_args.kwargs.get("revision") == "abc123deadbeef"


def test_revision_defaults_to_none_for_backward_compatibility():
    """Every pre-existing construction site never set `revision` --
    the default must still resolve to "from_pretrained's own default
    resolution," not break or require every caller to be updated."""
    fake_tokenizer = MagicMock()
    fake_model = MagicMock()
    fake_model.eval.return_value = fake_model

    with (
        patch("oversight_lens.local_llm.AutoTokenizer.from_pretrained", return_value=fake_tokenizer) as mock_tok,
        patch("oversight_lens.local_llm.AutoModelForCausalLM.from_pretrained", return_value=fake_model) as mock_model,
    ):
        LocalTransformersLLM(model_name_or_path="fake/model", device="cpu")

    assert mock_tok.call_args.kwargs.get("revision") is None
    assert mock_model.call_args.kwargs.get("revision") is None
