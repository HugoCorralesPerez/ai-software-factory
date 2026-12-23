"""A model server that answers what a test wrote, over real HTTP on this computer."""

import json
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class Received:
    method: str
    path: str
    headers: dict[str, str]
    body: dict[str, Any]


@dataclass
class ModelServer:
    url: str = ""
    received: list[Received] = field(default_factory=list)
    _answers: list[tuple[int, str]] = field(default_factory=list)

    def will_answer(self, body: object, *, status: int = 200) -> None:
        self._answers.append((status, body if isinstance(body, str) else json.dumps(body)))

    def next_answer(self) -> tuple[int, str]:
        return self._answers.pop(0)


def lines(*chunks: object) -> str:
    """One JSON document per line, as Ollama streams."""
    return "".join(f"{json.dumps(chunk)}\n" for chunk in chunks)


def events(chunks: Iterable[dict[str, Any]], *, named: bool = False, end: str = "") -> str:
    """Server-sent events, as the hosted services stream."""
    return "".join(
        (f"event: {chunk['type']}\n" if named else "") + f"data: {json.dumps(chunk)}\n\n"
        for chunk in chunks
    ) + (f"data: {end}\n\n" if end else "")


@contextmanager
def running_model_server() -> Iterator[ModelServer]:
    state = ModelServer()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            length = int(self.headers.get("content-length") or 0)
            body = json.loads(self.rfile.read(length)) if length else {}
            headers = {name.lower(): value for name, value in self.headers.items()}
            state.received.append(Received(self.command, self.path, headers, body))
            status, text = state.next_answer()
            stream = text.startswith(("data:", "event:"))
            self.send_response(status)
            self.send_header("content-type", "text/event-stream" if stream else "application/json")
            self.send_header("content-length", str(len(text.encode())))
            self.end_headers()
            self.wfile.write(text.encode())

        do_GET = do_POST = _answer  # noqa: N815 - names fixed by the standard library

        def log_message(self, *_: object) -> None:
            """Keep the output of the tests clean."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
