"""Scripted "virtual model" for testing the harness offline.

Serves an OpenAI-compatible `/v1/chat/completions` endpoint (plain and
streamed) that replays a script of assistant turns instead of calling a real
model. Point the harness at it through the `model` provider route:

    python dev/mock_model.py --port 8900 --script dev/scripts/smoke.jsonl
    MODEL_BASE_URL=http://127.0.0.1:8900/v1 MODEL_API_KEY=dummy \
        MODEL_NAME=mock-engineer python serve.py

Each line of a script is one assistant turn, either
  {"text": "..."}                                         a final reply, or
  {"tool": "bash", "args": {"command": "ls"}, "text": ""} one tool call.
Turns are served in order; past the end the last turn repeats as text so the
agent loop always stops. `{workdir}` in a script is filled in from the task
instruction's first absolute path, if any. Standard library only.
"""

from __future__ import annotations

import argparse
import http.server
import json
import pathlib
import re
import threading
import time
import uuid
from typing import Any

DEFAULT_SCRIPT = [
    {"tool": "bash", "args": {"command": "pwd && ls -la"}},
    {"text": "Mock run finished: inspected the working directory only."},
]


class Script:
  """Thread-safe cursor over scripted assistant turns, one per request."""

  def __init__(self, turns: list[dict[str, Any]]):
    self.turns, self.pos, self.lock = turns or DEFAULT_SCRIPT, 0, threading.Lock()
    self.requests: list[dict[str, Any]] = []

  def next(self, request: dict[str, Any]) -> dict[str, Any]:
    with self.lock:
      self.requests.append(request)
      if self.pos < len(self.turns):
        turn = self.turns[self.pos]
        self.pos += 1
        return turn
      return {"text": self.turns[-1].get("text") or "Done."}


def workdir_of(messages: list[dict[str, Any]]) -> str:
  for m in messages:
    content = m.get("content")
    text = content if isinstance(content, str) else json.dumps(content)
    hit = re.search(r"working directory is (/[^\s;,.]+)", text) or re.search(
        r"(/[\w./-]+)", text
    )
    if hit:
      return hit.group(1)
  return "."


def fill(value: Any, workdir: str) -> Any:
  if isinstance(value, str):
    return value.replace("{workdir}", workdir)
  if isinstance(value, dict):
    return {k: fill(v, workdir) for k, v in value.items()}
  if isinstance(value, list):
    return [fill(v, workdir) for v in value]
  return value


def message_for(turn: dict[str, Any]) -> tuple[dict[str, Any], str]:
  msg: dict[str, Any] = {"role": "assistant", "content": turn.get("text") or ""}
  if turn.get("tool"):
    msg["tool_calls"] = [{
        "id": "call_" + uuid.uuid4().hex[:12],
        "type": "function",
        "function": {
            "name": turn["tool"],
            "arguments": json.dumps(turn.get("args") or {}),
        },
    }]
    return msg, "tool_calls"
  return msg, "stop"


def usage(request: dict[str, Any], msg: dict[str, Any]) -> dict[str, int]:
  # about 4 characters per token, enough to exercise cost accounting
  prompt = len(json.dumps(request.get("messages", []))) // 4
  completion = max(1, len(json.dumps(msg)) // 4)
  return {
      "prompt_tokens": prompt,
      "completion_tokens": completion,
      "total_tokens": prompt + completion,
  }


def make_handler(script: Script, model_name: str):
  class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet
      pass

    def _json(self, code: int, body: dict[str, Any]) -> None:
      data = json.dumps(body).encode()
      self.send_response(code)
      self.send_header("Content-Type", "application/json")
      self.send_header("Content-Length", str(len(data)))
      self.end_headers()
      self.wfile.write(data)

    def do_GET(self):
      if self.path.rstrip("/").endswith("/models"):
        self._json(200, {"object": "list", "data": [
            {"id": model_name, "object": "model", "owned_by": "mock"}]})
      else:
        self._json(200, {"ok": True, "served": len(script.requests)})

    def do_POST(self):
      if not self.path.rstrip("/").endswith("/chat/completions"):
        self._json(404, {"error": {"message": f"unknown path {self.path}"}})
        return
      length = int(self.headers.get("Content-Length") or 0)
      request = json.loads(self.rfile.read(length) or b"{}")
      turn = fill(script.next(request), workdir_of(request.get("messages", [])))
      msg, finish = message_for(turn)
      base = {
          "id": "chatcmpl-" + uuid.uuid4().hex[:16],
          "created": int(time.time()),
          "model": request.get("model") or model_name,
      }
      if not request.get("stream"):
        self._json(200, {**base, "object": "chat.completion", "choices": [
            {"index": 0, "message": msg, "finish_reason": finish}],
            "usage": usage(request, msg)})
        return
      self.send_response(200)
      self.send_header("Content-Type", "text/event-stream")
      self.send_header("Cache-Control", "no-cache")
      self.end_headers()

      def send(delta: dict[str, Any], finish_reason=None, extra=None):
        chunk = {**base, "object": "chat.completion.chunk", "choices": [
            {"index": 0, "delta": delta, "finish_reason": finish_reason}]}
        if extra:
          chunk.update(extra)
        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())

      send({"role": "assistant", "content": msg["content"]})
      for i, call in enumerate(msg.get("tool_calls") or []):
        send({"tool_calls": [{"index": i, **call}]})
      send({}, finish, {"usage": usage(request, msg)})
      self.wfile.write(b"data: [DONE]\n\n")

  return Handler


def load_script(path: str | None) -> list[dict[str, Any]]:
  if not path:
    return DEFAULT_SCRIPT
  lines = pathlib.Path(path).read_text().splitlines()
  return [json.loads(l) for l in lines if l.strip() and not l.startswith("#")]


def serve(port: int, script_path: str | None, model_name: str):
  script = Script(load_script(script_path))
  server = http.server.ThreadingHTTPServer(
      ("127.0.0.1", port), make_handler(script, model_name))
  return server, script


def main() -> None:
  ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  ap.add_argument("--port", type=int, default=8900)
  ap.add_argument("--script", help="JSONL of assistant turns")
  ap.add_argument("--model", default="mock-engineer")
  a = ap.parse_args()
  server, _ = serve(a.port, a.script, a.model)
  print(f"mock model on http://127.0.0.1:{a.port}/v1 ({a.model})", flush=True)
  server.serve_forever()


if __name__ == "__main__":
  main()
