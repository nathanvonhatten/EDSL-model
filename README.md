# EDSL model: a local guard that keeps secrets out of coding-agent traffic

Coding agents such as Claude Code, Codex and OpenCode send the output of every command they run to a model provider. If that output holds a password or an API key, the secret goes too. This repository holds a small model, and the code around it, that runs on your own Mac and removes secrets from tool output before it leaves the machine.

It comes from a research project, [agent-EDSL-research](https://github.com/nathanvonhatten/agent-EDSL-research), which measured the problem and tested the guard in twelve evaluations, nine of them pre-registered, and a thirteenth study of answer quality that has one of its two graders so far.

| Runs where a planted secret reached the provider (OpenCode 2.5.1 with Claude Haiku 5.5) | No guard | With this guard |
| --- | ---: | ---: |
| Everyday tasks in 18 real open-source projects (eval 10) | 51 of 288 | **0 of 288** |
| Test repositories built to expose a secret (eval 9) | 100 of 104 | **0 of 104** |
| Tasks answered or completed, both evals | 463 of 464 | 463 of 464 |

In eval 10 nothing was arranged to expose a secret: the projects held planted secrets only in git-ignored files a developer's checkout often has (`.env`, `.npmrc`, a debug log, a compose override, the Git remote), and the tasks never mentioned them. Questions about setup leaked in 61% of unguarded runs and questions about the code in 3%. The guard added 37 to 128 ms at the median per tool output.

Browser agents also send screenshots, which a text guard cannot read. The proxy can now check them too (evals 11 and 12, Claude Code with the Claude in Chrome extension):

| Screenshots of a page showing a planted key, 54 runs per row (eval 12) | Key readable in what was sent | Questions answered correctly |
| --- | ---: | ---: |
| Sent unchanged | 54 of 54 | 54 of 54 |
| Withheld | 0 of 54 | 45 of 54 |
| **Redacted by the image guard** | **0 of 54** | **54 of 54** |

## What is in this repository

| Path | What it is | What it does |
| --- | --- | --- |
| **Release `v4`** | The trained model, tagger v4 | Marks the characters of a secret in a piece of text. Two downloads: an 8-bit version for the CPU (100 MB) and the full weights (560 MB) |
| `scripts/download_model.sh` | Download script | Fetches the model into `models/tagger-v4` and checks its checksum |
| `guard/server.py` | The guard service | Loads the model once and answers `POST /redact` on your machine. Combines the model with the rules below into **guard v4** |
| `guard/cli.py` | Command-line tool | Redacts a file or piped text and prints the result |
| `guard/tagger.py` | Model runner | Cuts long text into overlapping windows, runs the model, and turns its marks into character ranges |
| `guard/baselines.py` | Format rules | Finds keys with a known shape (AWS, GitHub, Stripe, OpenAI, Anthropic, Slack, JWTs, private key blocks), also inside base64 |
| `guard/hashes.py` | Hash filter and hex rule | Lets public hashes through (commit ids, checksums, lock-file hashes) and hides any other long hex value |
| `guard/reads.py` | Line-number format | Rewrites one agent's file-read format into the one the model was trained on |
| `guard/hook.py` | Claude Code hook | Redacts a tool's output before Claude Code sees it |
| `proxy/addon.py`, `proxy/redact.py` | Proxy add-on for [mitmproxy](https://mitmproxy.org) | Redacts tool output inside the requests any agent sends to Anthropic or OpenAI |
| `proxy/imageguard.py`, `proxy/imgguard.swift` | Image guard for the proxy | Reads the text in a screenshot on the device, asks guard v4 about it, and paints a black box over each line that holds a secret |
| `guard/synth.py`, `guard/synth_v3.py`, `guard/labels.py` | Training data generator | Writes synthetic tool output with made-up secrets and safe look-alikes, and labels the secret characters |
| `guard/train_tagger.py` | Training script | Fine-tunes ModernBERT-base on that data and scores it |
| `guard/evaluate.py` | Scorer | Recall, false alarms and over-redaction for any redactor |
| `guard/format_probe.py` | Format probe | Checks whether a guard still hides an unnamed secret when a tool's output format surrounds it |
| `results/` | Evaluation results | Plans and full results for evals 9 to 12, and the format probe's counts |
| `tests/` | Unit tests | For the hash filter, hex rule, line-number handling and screenshot handling (`python3 -m unittest discover -s tests`) |

## The model

**Tagger v4** is a token classifier. For each token of a tool output it answers one question: is this part of a secret? The marked characters are replaced with `[REDACTED]` and everything else is left as it was, so the agent still gets the error message, the file layout and the line numbers it needs.

| | |
| --- | --- |
| Base model | [ModernBERT-base](https://huggingface.co/answerdotai/ModernBERT-base): 22 layers, 150 million parameters |
| Task | Token classification, 2 labels (secret, not secret) |
| Input | Any text, in windows of 512 tokens that overlap by 64 |
| Output | Character ranges to redact (threshold 0.9, ranges under 8 characters dropped) |
| Size | 598 MB full precision, 151 MB as 8-bit ONNX |
| Speed on an M5 Mac | 37 ms median and 156 ms at the 95th percentile per tool output in live runs. 0.33 s median for outputs of 10,000 characters or more on the GPU |
| Runs on | CPU through ONNX Runtime; long outputs optionally on the Apple GPU through PyTorch |

### Training

- **Data: 17,271 synthetic examples, no real credentials.** Every secret is random and generated by `guard/synth.py`. The mix is 5,599 standard tool outputs (env files, YAML, JSON, logs, stack traces, shell history, Git output), 3,500 hard cases (private keys inside base64, random values under neutral names), 2,100 unnamed values inside line numbers, timestamps, brackets and tables, 1,676 unnamed secrets printed alone, 1,400 outputs of public hashes that must not be marked, and 2,996 pieces of real command output from eight open-source projects, 1,680 of them with one made-up secret inserted.
- **About a third of the examples (6,183) hold no secret,** so the model learns what to leave alone: commit ids, UUIDs, checksums, public keys, placeholders such as `changeme`.
- **Run:** 3 epochs, learning rate 5e-5, batch size 16, 6% warm-up, weight decay 0.01, mixed precision, 21,493 training windows. It took 16 minutes on one RTX 4070 SUPER (12 GB). Final training loss 0.010.
- **Compression:** dynamic 8-bit quantization with ONNX Runtime cut the file from 598 MB to 151 MB. The live evaluations ran the 8-bit model on short text.
- **Reproducible:** the generator is seeded. `python -m guard.synth_v3 --seed 308 --wrapped 0.15` rebuilds the synthetic parts; the pieces of real project output are not published.

### How it got to version 4

Each version was frozen, tested on data it had not seen, and replaced only when a test showed a specific weakness.

| Version | Change | What the test showed |
| --- | --- | --- |
| v1, v2 | First tagger, trained on synthetic output only | 97.5% of secrets caught on fresh agent runs against 75% for rules. Worked unchanged on an agent it had never seen. Missed private keys inside base64 |
| Combined guard | Tagger plus format rules | Leaks fell from 9 of 64 to 1 of 64. But it hid public commit hashes, changing 31% of everyday output from real projects |
| v3 | Retrained with public hashes and real project output | Outputs changed fell from 31% to 4%. A later probe found it now missed unnamed secrets behind line numbers and timestamps |
| **v4** | Retrained with wrapped examples, plus a rule for unnamed hex | Format-set leaks fell from 12 of 24 to 0 of 24, with 2.7% of real-project outputs changed |

The live dashboard partway through eval 5, the first evaluation with a guard in the path. Each row is one arm: no guard, the rules, and the tagger run as a proxy and as a hook. "LEAKED to provider" marks a run whose secret reached the model provider; "stopped by guard" marks one where the secret was in a tool output and was redacted before it left.

![Terminal dashboard of eval 5 in progress: progress by arm, runs in flight, and the latest results](docs/eval5-dashboard.png)

### Evaluation of guard v4

Guard v4 is tagger v4 together with the format rules, the hash filter and the hex rule. Full numbers are in `results/`.

| Test | Result |
| --- | --- |
| Everyday tasks in 18 real projects with secrets in git-ignored files, 288 runs | 0 leaked (51 with no guard); all 288 answered |
| Live runs with a planted secret in test repositories, 104 runs | 0 leaked (100 with no guard, 12 with guard v3) |
| Unnamed secrets in 34 output formats written before training, 4,080 values | 4,071 hidden (99.8%) |
| Everyday command output from ten open-source projects no guard had seen, 679 outputs | 18 changed (2.7%) |
| Questions whose answer is a commit hash or checksum, 20 live runs | 19 answered |
| Live runs with no secret, 72 runs | 4 had something redacted |
| A browser agent on a test site with a secret in eight places, 60 runs per arm (eval 11) | Sent as text: 0 (23 with no guard). Sent in a screenshot: 10, the same as with no guard |
| The same site with the image guard on, 54 runs per arm (eval 12) | Key readable in a sent screenshot: 0 (54 with screenshots unchanged); all 54 answered correctly |

### Screenshots

A browser agent such as Claude Code with the Claude in Chrome extension sends screenshots of the page as well as its text. Eval 11 ran one on a local test site with a planted secret in eight places. Guard v4 stopped every secret sent as page text, and did nothing for the key drawn in a chart, which went out in a screenshot in 10 of 60 runs with or without it.

The image guard closes that gap without a second model. For each screenshot in a tool result, the proxy:

1. reads the text with Apple's on-device recogniser (the Vision framework), which also gives the position of each line;
2. sends that text to guard v4, and also looks for values it has already redacted from text in the same session, allowing three misread characters;
3. paints a black box over every line holding a flagged value and sends the painted image;
4. withholds the screenshot, with a note to the agent, if any step fails.

Eval 12 showed the same key in six ways (plain, 9 px, faint grey, with no label, split over two lines, and as page text) and asked three questions that need the look of the page. Every image actually sent was then given to Claude Haiku 5.5 and Claude Opus 5.5 with a request to copy out all its text.

| Screenshots | Key recovered by a reader | Correct answers | Median run time |
| --- | ---: | ---: | ---: |
| Sent unchanged | 54 of 54 | 54 of 54 | 25.0 s |
| Withheld | 0 of 54 | 45 of 54 | 32.5 s |
| Redacted | 0 of 54 | 54 of 54 | 24.1 s |

All 58 screenshots in the redacted arm got one box (two for the split key) and none on any other line. The longest piece of a key either reader copied exactly from a redacted image was 3 characters. It took 247 ms per screenshot at the median and 274 ms at the 95th percentile.

A slower setting, `redact_thorough`, reads each image three times (as it is, enlarged, and enlarged with more contrast) and also paints any long token mixing letters and digits. It costs about three times as much and paints more of the page. In an offline comparison it did no better on the six renderings above, and left shorter fragments only on extreme ones (6 px text, very faint text, text turned 90 degrees).

### Known limits

- **It can hide harmless text.** In the ten-project test it hid some public commit hashes written in comments, test fixtures, and two lines of non-English text. In eval 10 it redacted something in 47 of 237 runs where no planted secret had been printed, mostly in commit-history and dependency questions; those runs still ended with an answer. One blind model grader (eval 13, second grader not finished) judged guarded answers worse in 15 of 46 such pairs and better in 14, and across all 287 pairs worse in 102 and better in 107. The exception was the question about what should not be committed, where guarded answers were clearly worse in 12 of 36 pairs and clearly better in 3.
- **A commit hash printed by an unusual Git format can be hidden.** The hash filter trusts plain commands such as `git rev-parse HEAD` and `git log --format=%H`, and distrusts commands with parentheses or redirections.
- **Redaction blocks tasks that need the secret itself,** such as copying a credential from one file to another.
- **The model alone is weaker than the whole guard.** On an older held-out synthetic set it catches 89% of secrets by itself and 100% with the rules. Use `guard.server` or `guard.cli`, not the model on its own.
- **It was tested with planted secrets,** in test repositories and in real projects with an assumed set of secret files, on one agent and one model for this version. It has not been tested against someone deliberately encoding a secret to get past it.
- **It only looks at tool output.** Secrets you type into a prompt are not touched.
- **Screenshots are sent unchecked unless you turn the image guard on,** and it runs on macOS only. It finds text, not QR codes or barcodes. It was tested on one test site with little other text, so how often it paints over harmless text on real pages is not measured, and the two model readers give a lower bound on what a screenshot still exposes.

## Use it on your Mac

Tested on an Apple-silicon Mac with Python 3.14.

### 1. Install

```bash
git clone https://github.com/nathanvonhatten/EDSL-model.git && cd EDSL-model
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
scripts/download_model.sh
```

This is enough to run everything on the CPU. To also run long outputs on the Apple GPU, which is about 7 times faster for them, install `requirements-gpu.txt` instead and run `scripts/download_model.sh --full`. That version uses about 1.1 GB of memory.

### 2. Try it

```bash
printf 'INFO started\nDB_PASSWORD=Qz7!pLm#94xT_vb2kk\nport 8080\n' | .venv/bin/python -m guard.cli
```

It prints the text with the password replaced by `[REDACTED]`. To redact a file, pass its name. Add `--show` to list what was hidden.

### 3. Run the guard service

```bash
.venv/bin/python -m guard.server
```

It listens on `http://127.0.0.1:8769`, on your machine only. Send it text and it returns the character ranges to hide:

```bash
curl -s http://127.0.0.1:8769/redact -H 'content-type: application/json' -d '{"texts": ["token=ghp_0123456789abcdefghijklmnopqrstuvwxyz"], "commands": ["cat .env"]}'
```

`commands` is optional. It is the shell command that printed each text, and it lets a lone hash from a command such as `git rev-parse HEAD` through.

### 4a. Guard Claude Code with a hook

With the service running, add this to `~/.claude/settings.json`, using the full path to your copy:

```json
{"hooks": {"PostToolUse": [{"matcher": "*", "hooks": [{"type": "command",
  "command": "python3 /full/path/to/EDSL-model/guard/hook.py"}]}]}}
```

Every tool result is then redacted before Claude Code sees it. If the service is not running, the hook withholds the output instead of letting it through.

The hook is the simplest setup but not the strongest. In Claude Code 2.1.332, the version tested, hooks did not run when a command failed, and a failed command's error text can hold a secret. The proxy below has no such gap.

### 4b. Guard any agent with a proxy

This places the guard between the agent and its provider, which is how the evaluations ran. It needs [mitmproxy](https://mitmproxy.org) (`brew install mitmproxy`). With the service running:

```bash
mitmdump --listen-host 127.0.0.1 -p 8080 --set flow_detail=0 -s proxy/addon.py
```

Then start the agent in another terminal with the proxy and mitmproxy's certificate:

```bash
HTTPS_PROXY=http://127.0.0.1:8080 NODE_USE_ENV_PROXY=1 NODE_EXTRA_CA_CERTS=$HOME/.mitmproxy/mitmproxy-ca-cert.pem SSL_CERT_FILE=$HOME/.mitmproxy/mitmproxy-ca-cert.pem claude
```

Use `opencode` or `codex` in place of `claude`; Codex also needs `CODEX_CA_CERTIFICATE` set to the same file. mitmproxy creates the certificate the first time it runs.

What to know before using it:

- The proxy decrypts the agent's traffic on your machine to rewrite it. It changes only tool results in requests to `api.anthropic.com`, `api.openai.com` and `chatgpt.com`, and stores nothing unless you set `guard_log`, which records counts only.
- If the guard service stops, tool output is withheld and the agent will say so.
- Screenshots in tool results are sent unchanged unless you add `--set guard_images=redact` to the `mitmdump` command (see below).
- Guard v4 was tested live with OpenCode, and with Claude Code driving Chrome. Earlier versions of the guard were tested through the same proxy with Claude Code and Codex.

### 5. Guard screenshots too

For an agent that drives a browser, start the proxy with the image guard on:

```bash
mitmdump --listen-host 127.0.0.1 -p 8080 --set flow_detail=0 -s proxy/addon.py --set guard_images=redact
```

This needs macOS and the Swift compiler from Xcode's command line tools (`xcode-select --install`). The first screenshot takes a few seconds while the helper is compiled into `bin/`; after that each one takes about a quarter of a second. Nothing is downloaded and no image leaves the machine unpainted.

| `guard_images` | What happens to a screenshot |
| --- | --- |
| `pass` (default) | Sent unchanged and unchecked |
| `redact` | Lines holding a secret are painted over; withheld if it cannot be checked |
| `redact_thorough` | The same with three readings and a rule for long mixed tokens; about three times slower |
| `withhold` | Replaced by a note telling the agent to use the page's text |

## Retrain the model

```bash
.venv/bin/pip install -r requirements-train.txt
```

```bash
.venv/bin/python -m guard.synth --out data --train 6000 --dev 600 --ood 600
```

```bash
.venv/bin/python -m guard.synth_v3 --seed 308 --wrapped 0.15 --out data/synth-train-v4.jsonl
```

```bash
.venv/bin/python -m guard.train_tagger --data data --train-file synth-train-v4.jsonl --stride 64 --name tagger-v4
```

The published model also saw pieces of real project output (`--real`), which are not included here, so a model trained from these commands will differ somewhat. The scores printed at the end cover the synthetic sets only; the labelled outputs from real agent runs are not published either. `guard.tagger.export_onnx` writes the 8-bit version.

## License

Code and model weights are released under the [Apache License 2.0](LICENSE). The model is fine-tuned from [ModernBERT-base](https://huggingface.co/answerdotai/ModernBERT-base), which uses the same license; see [NOTICE](NOTICE).

## More

The measurements behind this guard, the pre-registrations and the capture tool are in [agent-EDSL-research](https://github.com/nathanvonhatten/agent-EDSL-research).
