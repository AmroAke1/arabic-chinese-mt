"""Offline tests for judge/run_council.py (no network)."""

import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "judge"))

import run_council as rc  # noqa: E402


def test_extract_text_handles_each_response_shape():
    assert rc.extract_text({"result": {"response": '{"winner": "A"}'}}) == '{"winner": "A"}'
    chat = {"result": {"choices": [{"message": {"content": '{"winner": "B"}'}}]}}
    assert rc.extract_text(chat) == '{"winner": "B"}'
    responses = {"output": [{"type": "reasoning", "content": [{"text": "thinking"}]},
                            {"type": "message", "content": [{"type": "output_text", "text": '{"winner": "TIE"}'}]}]}
    assert rc.extract_text(responses) == '{"winner": "TIE"}'
    assert rc.extract_text({"result": {}}) == ""


def test_extract_usage_reads_both_naming_styles():
    assert rc.extract_usage({"result": {"usage": {"prompt_tokens": 10, "completion_tokens": 2}}}) == (10, 2)
    assert rc.extract_usage({"usage": {"input_tokens": 7, "output_tokens": 3}}) == (7, 3)
    assert rc.extract_usage({}) == (0, 0)


def test_neuron_estimate_matches_the_real_check_call():
    # cf_check.py: 40 prompt + 2 completion tokens on Llama 3.3 70B reported 1.476 neurons
    assert rc.estimate_neurons("llama", 40, 2) == pytest.approx(1.4763, abs=0.001)


def fake_task(model):
    return {"direction": "ar-zh", "id": "5", "order": 1, "model": model, "a": "pivot", "b": "direct",
            "src_code": "arb_Arab", "tgt_code": "zho_Hans", "source": "SRC", "cand_a": "CA", "cand_b": "CB",
            "prompt": "PROMPT"}


def test_council_record_maps_verdict_to_system_and_logs_no_text(monkeypatch):
    monkeypatch.setattr(rc, "post", lambda *a, **k: {"result": {"response": '{"winner": "B"}',
                                                                 "usage": {"prompt_tokens": 500, "completion_tokens": 10}}})
    record = rc.run_task("acc", "tok", fake_task("llama"), threading.Event())
    assert record["winner"] == "direct" and record["raw"] == "B"
    assert record["neurons_est"] > 0
    assert "SRC" not in str(record) and "PROMPT" not in str(record)


def test_jev_choice_is_parsed_and_review_is_kept_apart(monkeypatch):
    def jev(choice):
        return {"result": {"model": "jev-1.14.0", "usage": {"input_tokens": 300, "output_tokens": 20},
                           "answers": {"better": {"type": "choice", "choice": choice, "confidence": 0.7,
                                                  "probabilities": {"A": 0.7, "B": 0.1, "tie": 0.1, "review": 0.1}}}}}

    monkeypatch.setattr(rc, "post", lambda *a, **k: jev("A"))
    assert rc.run_task("acc", "tok", fake_task("jev"), threading.Event())["winner"] == "pivot"
    monkeypatch.setattr(rc, "post", lambda *a, **k: jev("review"))
    assert rc.run_task("acc", "tok", fake_task("jev"), threading.Event())["winner"] == "review"


def test_quota_error_stops_the_run_and_other_errors_are_recorded(monkeypatch):
    def quota(*a, **k):
        raise rc.QuotaStop("HTTP 429")

    stop = threading.Event()
    monkeypatch.setattr(rc, "post", quota)
    assert rc.run_task("acc", "tok", fake_task("llama"), stop) is None and stop.is_set()
    assert rc.run_task("acc", "tok", fake_task("llama"), stop) is None  # stays stopped

    def broken(*a, **k):
        raise RuntimeError("HTTP 400: bad request")

    monkeypatch.setattr(rc, "post", broken)
    record = rc.run_task("acc", "tok", fake_task("mistral"), threading.Event())
    assert record["winner"] == "error" and "400" in record["error"]
