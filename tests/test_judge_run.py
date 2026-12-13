"""Offline tests for the judge runner: prompt building, verdict parsing and A/B resolution."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "judge"))

import run_judge  # noqa: E402
from run_judge import build_user_prompt, parse_winner, resolve_system, run_task  # noqa: E402


@pytest.mark.parametrize("text,expected", [
    ('{"winner": "A"}', "A"),
    ('{"winner":"b"}', "B"),
    ('```json\n{"winner": "TIE"}\n```', "TIE"),
    ('Weighing it up... {"winner": "A"} no wait, {"winner": "B"}', "B"),  # last one counts
    ("I think A is better", "ERROR"),
    ("", "ERROR"),
    (None, "ERROR"),
])
def test_parse_winner(text, expected):
    assert parse_winner(text) == expected


def test_resolve_system_maps_positions_to_systems():
    assert resolve_system("A", "pivot", "direct") == "pivot"
    assert resolve_system("B", "pivot", "direct") == "direct"
    assert resolve_system("TIE", "pivot", "direct") == "tie"
    assert resolve_system("ERROR", "pivot", "direct") == "error"


def test_reference_only_appears_when_given():
    blind = build_user_prompt("arb_Arab", "zho_Hans", "SRC", "CAND_A", "CAND_B")
    with_ref = build_user_prompt("arb_Arab", "zho_Hans", "SRC", "CAND_A", "CAND_B", reference="REF")
    assert "REF" not in blind and "Reference translation" not in blind
    assert "REF" in with_ref
    assert blind.index("CAND_A") < blind.index("CAND_B")
    assert "Modern Standard Arabic" in blind and "Simplified Chinese" in blind


class FakeClient:
    """Stands in for the Anthropic client and records what it was asked."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)

        class Block:
            text = self.reply

        class Usage:
            input_tokens, output_tokens = 11, 3

        class Response:
            content, usage, model = [Block()], Usage(), "fake-model-1"
            stop_reason = "end_turn"

        return Response()


def test_run_task_logs_verdict_without_any_text():
    task = {"direction": "ar-zh", "id": "5", "round": 2, "a": "pivot", "b": "direct",
            "prompt": "SECRET FLORES TEXT"}
    client = FakeClient('{"winner": "B"}')
    record = run_task(client, task)
    assert record["winner"] == "direct" and record["raw"] == "B"
    assert record["model"] == "fake-model-1" and record["prompt_version"] == run_judge.PROMPT_VERSION
    assert "SECRET FLORES TEXT" not in json.dumps(record)
    assert client.calls[0]["temperature"] == 0 and client.calls[0]["system"] == run_judge.SYSTEM_PROMPT


def test_unparsable_reply_is_recorded_as_error_so_it_is_retried():
    task = {"direction": "zh-ar", "id": "1", "round": 1, "a": "direct", "b": "pivot", "prompt": "x"}
    record = run_task(FakeClient("no idea"), task)
    assert record["winner"] == "error" and record["stop_reason"] == "end_turn"
    assert "no idea" not in json.dumps(record)  # the reply text is never logged


def test_temperature_rejection_falls_back_to_no_temperature():
    class Picky(FakeClient):
        def create(self, **kwargs):
            if "temperature" in kwargs:
                raise ValueError("temperature is not supported for this model")
            return super().create(**kwargs)

    client = Picky('{"winner": "A"}')
    record = run_task(client, {"direction": "ar-zh", "id": "1", "round": 1, "a": "direct",
                               "b": "pivot", "prompt": "x"})
    assert record["winner"] == "direct" and "temperature" not in client.calls[0]
