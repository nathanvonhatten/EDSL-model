"""Redact secrets in text from a file or standard input, and print the result.

    cat .env | python -m guard.cli
    python -m guard.cli app.log --command "cat app.log"
    git rev-parse HEAD | python -m guard.cli --command "git rev-parse HEAD"     # a lone commit hash is let through
    python -m guard.cli app.log --url http://127.0.0.1:8769                     # ask a running server (no load time)

Exit status is 0 either way. --show lists what was hidden, with only the first four characters of each value.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

MASK = "[REDACTED]"


def apply(text: str, spans) -> str:
    out, pos = [], 0
    for a, b in sorted(tuple(s[:2]) for s in spans):
        if a >= pos:
            out += [text[pos:a], MASK]
            pos = b
    return "".join(out + [text[pos:]])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", nargs="?", help="default: standard input")
    ap.add_argument("--command", help="the shell command that printed this text, if any")
    ap.add_argument("--url", help="a running guard.server; without it the model is loaded here")
    ap.add_argument("--backend", choices=("guard_v4", "rules"), default="guard_v4")
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--show", action="store_true", help="list the hidden ranges on standard error")
    args = ap.parse_args(argv)
    text = Path(args.file).read_text(errors="replace") if args.file else sys.stdin.read()
    if args.url:
        req = urllib.request.Request(args.url.rstrip("/") + "/redact", headers={"content-type": "application/json"},
                                     data=json.dumps({"texts": [text], "commands": [args.command]}).encode())
        with urllib.request.urlopen(req, timeout=60) as r:
            spans = json.load(r)["spans"][0]
    else:
        from guard.server import MODEL, load_backend
        quiet = lambda *a: None
        if args.backend == "guard_v4":
            from guard.server import load_guard
            spans = load_guard(MODEL, gpu=False if args.cpu else None, say=quiet)(text, args.command)
        else:
            spans = load_backend(args.backend)(text, args.command)
    sys.stdout.write(apply(text, spans))
    if args.show:
        for a, b in spans:
            print(f"hidden {a}-{b}: {text[a:a + 4]}… ({b - a} characters)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
