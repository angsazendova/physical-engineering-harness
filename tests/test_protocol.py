import base64
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
from time import monotonic

import pytest
from websockets.sync.client import connect


ROOT = Path(__file__).resolve().parents[1]


def call(name, **arguments):
    return {"id": f"call_{name}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)}}


def reply(content=None, calls=()):
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = list(calls)
    return {"choices": [{"message": message}], "usage": {"prompt_tokens": 41, "completion_tokens": 12,
            "prompt_tokens_details": {"cached_tokens": 5}}}


@contextmanager
def mock_model(respond):
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert self.headers["Authorization"] == "Bearer test-placeholder"
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert request["model"] == "gpt-oss-120b"
            body = json.dumps(respond(request)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


def run_exchange(model, tmp_path, respond, *, cancel=False, steps="30", harness_steps=None):
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
    env = {**os.environ, "PORT": str(port), "MODEL_NAME": "gpt-oss-120b", "MODEL_BASE_URL": model,
           "MODEL_API_KEY": "test-placeholder", "PEV_MAX_STEPS": steps, "NO_PROXY": "127.0.0.1"}
    env.pop("PEV_MAX_TOKENS", None)
    env.pop("HARNESS_MAX_STEPS", None)
    if harness_steps is not None:
        env["HARNESS_MAX_STEPS"] = harness_steps
    with (tmp_path / "server.log").open("w+") as log:
        server = subprocess.Popen([sys.executable, str(ROOT / "serve.py")], env=env, stdout=log, stderr=log)
        try:
            start = monotonic()
            ready = threading.Event()
            while monotonic() - start < 15:
                log.seek(0)
                if f"listening on {port}" in log.read():
                    break
                if server.poll() is not None:
                    pytest.fail("serve.py exited before listening")
                ready.wait(0.05)
            else:
                pytest.fail("serve.py did not listen")
            with connect(f"ws://127.0.0.1:{port}", open_timeout=5, proxy=None) as ws:
                ws.send(json.dumps({"type": "task", "protocol": 1, "session": "test-session",
                                    "instruction": "Check beam equilibrium and create file named \x60result.csv\x60.",
                                    "workdir": "/app", "limits": {"agent_timeout_sec": 120}, "mcp_servers": []}))
                while True:
                    frame = json.loads(ws.recv(timeout=15))
                    if frame["type"] in ("done", "error"):
                        return frame
                    if cancel:
                        ws.send('{"type":"cancel","reason":"timeout"}')
                        cancel = False
                        continue
                    result = respond(frame)
                    if result is not None:
                        ws.send(json.dumps({"type": "result", "id": frame["id"], **result}))
        finally:
            server.terminate()
            server.wait(timeout=10)


def evaluator(files, seen):
    def respond(frame):
        seen.append(frame)
        if frame["type"] == "exec":
            return {"ok": True, "exit_code": 0, "output": "./inputs/beam.csv\n"}
        if frame["type"] == "read_file":
            if frame["path"] not in files:
                return {"ok": False, "error": "missing file"}
            return {"ok": True, "content_b64": base64.b64encode(files[frame["path"]]).decode()}
        if frame["type"] == "write_file":
            value = base64.b64decode(frame["content_b64"])
            files[frame["path"]] = value
            return {"ok": True, "size": len(value)}
        assert frame["type"] == "usage"
        assert (frame["input_tokens"], frame["output_tokens"], frame["cache_read_tokens"]) == (41, 12, 5)
        return None
    return respond


def test_websocket_round_trip(tmp_path):
    scripted = iter([
        reply(calls=[call("plan", outputs=["result.csv"], text_only=False), call("exec", command="ls", timeout_sec=3),
                     call("read_file", path="inputs/beam.csv")]),
        reply(calls=[call("write_file", path="result.csv", text="reaction,N\nR1,8\n")]),
        reply("done"),
    ])
    seen, requests = [], []
    files = {"inputs/beam.csv": b"load,N\nP1,8\n"}

    def model(request):
        requests.append(request)
        return next(scripted)

    with mock_model(model) as url:
        final = run_exchange(url, tmp_path, evaluator(files, seen), steps="4")
    assert final == {"type": "done", "final_message": "done"}
    assert {"exec", "read_file", "write_file", "usage"} <= {frame["type"] for frame in seen}
    assert files["result.csv"] == b"reaction,N\nR1,8\n"
    assert "Discipline: Structural" in requests[0]["messages"][0]["content"]
    assert any("Reserved closing phase" in str(x["messages"]) for x in requests[1:])


def test_corrupt_output_prevents_done(tmp_path):
    seen = []

    def model(request):
        if not any(m["role"] == "tool" for m in request["messages"]):
            return reply(calls=[call("plan", outputs=["result.csv"], text_only=False),
                                call("write_file", path="result.csv", text="reaction,N\nR1,NaN\n")])
        return reply("done")

    with mock_model(model) as url:
        final = run_exchange(url, tmp_path, evaluator({}, seen), steps="3")
    assert final["type"] == "error"
    assert "non-finite" in final["message"]


def test_cancel_does_not_emit_unverified_done(tmp_path):
    with mock_model(lambda _: reply("done")) as url:
        final = run_exchange(url, tmp_path, evaluator({}, []), cancel=True)
    assert final["type"] == "error"
    assert "Cancelled" in final["message"]


def test_formatted_write_is_rejected_and_step_override_applies(tmp_path):
    seen, requests = [], []
    files = {}

    def model(request):
        requests.append(request)
        if len(requests) == 1:
            return reply(calls=[call("plan", outputs=["result.csv", "report.DOCX"], text_only=False),
                                call("write_file", path="report.DOCX", text="not a document")])
        return reply("done")

    with mock_model(model) as url:
        final = run_exchange(url, tmp_path, evaluator(files, seen), harness_steps="2")
    assert len(requests) == 2
    assert "generate this format using Python via exec" in str(requests[1]["messages"])
    assert not any(frame["type"] == "write_file" for frame in seen)
    assert final["type"] == "error"
    assert "report.DOCX: missing file" in final["message"]
