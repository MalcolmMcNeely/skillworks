# A stand-in for the model's API, on this machine, so a real Session needs no login and spends no tokens.

import contextlib
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MESSAGES = "/v1/messages"

REPLY = {
    "id": "msg_standin", "type": "message", "role": "assistant", "model": "stand-in",
    "content": [], "stop_reason": None, "stop_sequence": None,
    "usage": {"input_tokens": 1, "output_tokens": 1},
}


def stopped_for(why):
    return {"stop_reason": why, "stop_sequence": None}


class Said:
    block = {"type": "text", "text": "Done."}
    ended = stopped_for("end_turn")
    opening = {"type": "text", "text": ""}
    delta = {"type": "text_delta", "text": block["text"]}


class CallsATool:
    ended = stopped_for("tool_use")

    def __init__(self, name, given):
        # Each call has its own id, so a test can tell which call an answer belongs to.
        called = {"type": "tool_use", "id": "toolu_standin_" + uuid.uuid4().hex, "name": name}
        self.block = {**called, "input": given}
        self.opening = {**called, "input": {}}
        self.delta = {"type": "input_json_delta", "partial_json": json.dumps(given)}


def streamed(said):
    return (
        {"type": "message_start", "message": REPLY},
        {"type": "content_block_start", "index": 0, "content_block": said.opening},
        {"type": "content_block_delta", "index": 0, "delta": said.delta},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": said.ended, "usage": {"output_tokens": 1}},
        {"type": "message_stop"},
    )


class Answering(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        if self.path.split("?")[0] != MESSAGES:
            self.answer(404, "application/json", "{}")
            return
        request = json.loads(body)
        self.server.requests.append(request)
        # A request that offers no tools is a side question, and it cannot call one.
        calls = self.server.calls if request.get("tools") else []
        said = CallsATool(*calls.pop(0)) if calls else Said
        if request.get("stream"):
            self.answer(200, "text/event-stream", "".join(
                "event: {}\ndata: {}\n\n".format(event["type"], json.dumps(event)) for event in streamed(said)))
        else:
            self.answer(200, "application/json", json.dumps({**REPLY, **said.ended, "content": [said.block]}))

    def do_GET(self):
        self.answer(404, "application/json", "{}")

    def do_HEAD(self):
        self.answer(404, "application/json", "")

    # The Session's proxy is this server, so a call to an outside service ends here.
    def do_CONNECT(self):
        self.answer(403, "text/plain", "")

    def answer(self, status, kind, text):
        sent = text.encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(sent)))
        self.end_headers()
        self.wfile.write(sent)

    def log_message(self, *args):
        pass


class ModelApi:
    def __init__(self, server):
        self.url = "http://127.0.0.1:{}".format(server.server_address[1])
        self.requests = server.requests
        self.calls = server.calls

    def reads_next(self, path):
        self.calls_next("Read", {"file_path": path})

    def reads_first(self, path):
        self.calls.insert(0, ("Read", {"file_path": path}))

    def calls_next(self, tool, given):
        self.calls.append((tool, given))


@contextlib.contextmanager
def model_api():
    with ThreadingHTTPServer(("127.0.0.1", 0), Answering) as server:
        server.requests = []
        server.calls = []
        serving = threading.Thread(target=server.serve_forever)
        serving.start()
        try:
            yield ModelApi(server)
        finally:
            server.shutdown()
            serving.join()
