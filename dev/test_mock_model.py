"""Tests for the scripted mock model and the harness's thinking-level choice.

Run: python -m pytest dev -q   (standard library + pytest only)
"""

from __future__ import annotations

import json
import pathlib
import sys
import threading
import urllib.request

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import mock_model  # noqa: E402


@pytest.fixture()
def server():
  srv, script = mock_model.serve(0, str(HERE / "scripts" / "smoke.jsonl"), "mock")
  threading.Thread(target=srv.serve_forever, daemon=True).start()
  yield f"http://127.0.0.1:{srv.server_address[1]}/v1", script
  srv.shutdown()


def post(url, body):
  req = urllib.request.Request(url + "/chat/completions", json.dumps(body).encode(),
                               {"Content-Type": "application/json"})
  with urllib.request.urlopen(req) as r:
    return r.read().decode()


MSGS = [{"role": "system", "content": "working directory is /task/work; go"}]


def test_replays_turns_in_order_and_fills_workdir(server):
  url, _ = server
  first = json.loads(post(url, {"model": "m", "messages": MSGS}))
  call = first["choices"][0]["message"]["tool_calls"][0]
  assert first["choices"][0]["finish_reason"] == "tool_calls"
  assert json.loads(call["function"]["arguments"])["command"].startswith("cd /task/work")
  for _ in range(3):
    last = json.loads(post(url, {"model": "m", "messages": MSGS}))
  assert last["choices"][0]["finish_reason"] == "stop"
  assert "/task/work/mock_result.json" in last["choices"][0]["message"]["content"]
  assert last["usage"]["total_tokens"] > 0


def test_past_end_repeats_final_text(server):
  url, _ = server
  for _ in range(6):
    body = json.loads(post(url, {"model": "m", "messages": MSGS}))
  assert body["choices"][0]["finish_reason"] == "stop"


def test_stream_ends_with_done(server):
  url, _ = server
  raw = post(url, {"model": "m", "messages": MSGS, "stream": True})
  assert raw.rstrip().endswith("data: [DONE]")
  assert '"tool_calls"' in raw


def test_thinking_level_by_family(monkeypatch):
  monkeypatch.delenv("PLE_THINKING", raising=False)
  import harness
  assert harness.thinking_level("claude-opus-x") == "max"
  assert harness.thinking_level("gemini-3.8-flash") == "high"
  assert harness.thinking_level("gemma-4-26b") == "medium"
  assert harness.thinking_level("mock-engineer") == "medium"
  monkeypatch.setenv("PLE_THINKING", "low")
  assert harness.thinking_level("claude-opus-x") == "low"
