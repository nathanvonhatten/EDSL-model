"""Guard service: POST /redact {"texts": [...], "commands": [...] (optional)} -> {"spans": [[[start, end], ...], ...], "ms": float}.

One process holds the model, so the hook, the proxy and the command-line tool pay no load time per call.

    python -m guard.server                      # guard v4 on http://127.0.0.1:8769
    python -m guard.server --cpu                # never use the Apple GPU (slower on long output)
    python -m guard.server --backend rules      # regular expressions only, no model

`commands` holds the shell command that printed each text, when known. The hash filter uses it to let through output
such as a lone commit hash from `git rev-parse HEAD`.

Each request is logged to --log as one JSON line with counts and timings, never text.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

THRESHOLD = 0.9
LONG_TEXT = 2000  # characters; longer texts go to the Apple GPU when there is one
MODEL = Path(__file__).resolve().parent.parent / "models" / "tagger-v4"


def load_guard(model: Path = MODEL, threshold: float = THRESHOLD, gpu: bool | None = None, say=print):
    """Guard v4: text, command -> spans. gpu=None uses the Apple GPU for long text if PyTorch and the full model are there."""
    import os
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")  # no "PyTorch was not found" note on CPU-only installs
    from transformers import AutoTokenizer

    from guard.baselines import formats, merge
    from guard.hashes import drop_hashes, unexplained_hex
    from guard.reads import retag
    from guard.tagger import Backend, ort_fn, torch_mask_fn
    if not (model / "onnx" / "tagger-int8.onnx").exists():
        raise SystemExit(f"no model at {model}: run scripts/download_model.sh first")
    tok = AutoTokenizer.from_pretrained(model)
    small = tagger = Backend(tok, ort_fn(model / "onnx" / "tagger-int8.onnx"), threshold=threshold)
    if gpu is not False:
        try:
            import torch
            from transformers import AutoModelForTokenClassification
            if not torch.backends.mps.is_available() or not (model / "model.safetensors").exists():
                raise ImportError("no Apple GPU or no full model")
            # Short text keeps the 8-bit model on the CPU. Long text goes to the full model in half precision on the GPU,
            # about 7 times faster there. 4 windows at a time: 32 stalled a 24 GB machine.
            full = AutoModelForTokenClassification.from_pretrained(model, dtype=torch.float16)
            large = Backend(tok, None, threshold=threshold, token_mask_fn=torch_mask_fn(full, "mps", max_windows=4))
            large("warm up token=abc123def456ghi789")
            tagger = lambda text: (large if len(text) >= LONG_TEXT else small)(text)
            say("long output: Apple GPU")
        except ImportError as e:
            if gpu:
                raise SystemExit(f"--gpu asked for, but: {e}")
            say(f"long output: CPU ({e})")
    return lambda text, command=None: merge(
        [*drop_hashes(text, [*retag(text, tagger), *unexplained_hex(text)], command), *formats(text)])


def load_backend(name: str, model: Path = MODEL, threshold: float = THRESHOLD, gpu: bool | None = None):
    if name == "rules":
        from guard.baselines import rules_encoded
        return lambda text, command=None: rules_encoded(text)
    if name == "guard_v4":
        return load_guard(model, threshold, gpu)
    raise ValueError(name)


def make_handler(redactor, lock: threading.Lock, log: Path | None, backend: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep stderr quiet
            pass

        def _send(self, code: int, obj: dict):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(200, {"ok": True, "backend": backend})

        def do_POST(self):
            if self.path != "/redact":
                return self._send(404, {"error": "not found"})
            try:
                request = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
                texts = request["texts"]
                commands = request.get("commands") or [None] * len(texts)
                if len(commands) != len(texts) or not all(isinstance(t, str) for t in texts):
                    raise ValueError("commands must match texts")
            except (ValueError, KeyError, TypeError, AttributeError):
                return self._send(400, {"error": "expected {\"texts\": [...]}"})
            t0 = time.perf_counter()
            with lock:
                spans = [[list(s[:2]) for s in redactor(text, command)] for text, command in zip(texts, commands)]
            ms = 1000 * (time.perf_counter() - t0)
            if log:
                with lock, log.open("a") as f:
                    f.write(json.dumps({"ts": time.time(), "texts": len(texts), "chars": sum(map(len, texts)),
                                        "redacted": sum(map(len, spans)), "ms": round(ms, 2)}) + "\n")
            self._send(200, {"spans": spans, "ms": ms, "backend": backend})
    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backend", choices=("guard_v4", "rules"), default="guard_v4")
    ap.add_argument("--model", type=Path, default=MODEL)
    ap.add_argument("--threshold", type=float, default=THRESHOLD)
    ap.add_argument("--cpu", action="store_true", help="never use the Apple GPU")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8769)
    ap.add_argument("--log", type=Path)
    args = ap.parse_args(argv)
    redactor = load_backend(args.backend, args.model.expanduser(), args.threshold, False if args.cpu else None)
    redactor("warm up token=abc123def456ghi789")
    server = ThreadingHTTPServer((args.host, args.port), make_handler(redactor, threading.Lock(), args.log, args.backend))
    print(f"guard server: {args.backend} on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
