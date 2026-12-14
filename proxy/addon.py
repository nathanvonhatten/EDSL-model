"""mitmproxy add-on: redact tool output in the requests a coding agent sends to its model provider.

    mitmdump -p 8080 --set flow_detail=0 -s proxy/addon.py --set guard_url=http://127.0.0.1:8769

Only tool results are changed (Anthropic Messages `tool_result` blocks and OpenAI Responses `*_call_output` items), and
only in requests to the hosts in --set guard_hosts (default: api.anthropic.com, api.openai.com, chatgpt.com). Prompts and
the agent's own messages pass unchanged. If the guard server cannot be reached, the tool output is withheld.

Screenshots inside tool results are sent unchanged by default. --set guard_images=redact reads each one on the device,
paints over lines that hold a secret, and withholds an image it cannot check (macOS, needs swiftc once);
--set guard_images=withhold replaces every screenshot with a note.

Nothing is written to disk except, with --set guard_log=FILE, one line per request with counts and timings.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # mitmdump loads this file as a script

from mitmproxy import ctx, http  # noqa: E402

from proxy.redact import Redactor  # noqa: E402


class Guard:
    def __init__(self):
        self.redactor, self.hosts = None, ()

    def load(self, loader):
        loader.add_option("guard_url", str, "http://127.0.0.1:8769", "guard.server URL")
        loader.add_option("guard_hosts", str, "api.anthropic.com,api.openai.com,chatgpt.com", "provider hosts to guard, comma-separated")
        loader.add_option("guard_images", str, "pass", "screenshots in tool results: pass, withhold, redact or redact_thorough")
        loader.add_option("guard_log", str, "", "write one JSON line per guarded request here (counts only)")

    def configure(self, updated):
        if ctx.options.guard_images not in ("pass", "withhold", "redact", "redact_thorough"):
            raise ValueError("guard_images must be pass, withhold, redact or redact_thorough")
        self.redactor = Redactor(ctx.options.guard_url)
        self.redactor.image_mode = ctx.options.guard_images
        self.hosts = tuple(h.strip() for h in ctx.options.guard_hosts.split(",") if h.strip())

    def _redact(self, host: str, body: bytes) -> bytes:
        if not body or not any(host == h or host.endswith("." + h) for h in self.hosts):
            return body
        new, stats = self.redactor.body(body)
        if stats and ctx.options.guard_log:
            with open(ctx.options.guard_log, "a") as f:
                f.write(json.dumps({"host": host, **stats}) + "\n")
        return new

    def request(self, flow: http.HTTPFlow):
        body = flow.request.get_content(strict=False) or b""
        new = self._redact(flow.request.pretty_host, body)
        if new is not body:
            flow.request.set_content(new)

    def websocket_message(self, flow: http.HTTPFlow):
        message = flow.websocket.messages[-1]
        if message.from_client and message.is_text:
            new = self._redact(flow.request.pretty_host, message.content)
            if new is not message.content:
                message.content = new


addons = [Guard()]
