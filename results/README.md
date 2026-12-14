# Results

| File | What it holds |
| --- | --- |
| `eval9-preregistration.md` | The plan for eval 9, fixed before any counted run: questions, hypotheses, the pilot and known limits. Paths in it refer to the research repository |
| `eval9-live-and-real-projects.json` | Eval 9's full output. `part_a`: outputs changed on ten real projects. `arms`: live runs with no guard (`none`), guard v3 (`v3`) and guard v4 (`v4`). `hypotheses`: each pre-registered claim and whether it was met |
| `format-probe-fresh.json` | Unnamed secrets hidden, of 20, for each of 34 output formats and 6 secret kinds. `old` is eval 7's guard, `v3` is guard v3, `v4` is the hex rule with the older tagger, and `v4b` is guard v4 as published here |
| `eval10-preregistration.md` | The plan for eval 10: everyday tasks in 18 real projects with secrets in git-ignored files |
| `eval10-natural-incidence.json` | Eval 10's counts for the unguarded arm (`none`) and guard v4 (`v4`): leaks by task type, task, project and place, answers, redactions and guard time. `paired` compares the two arms run by run |
| `eval11-preregistration.md` | The plan for eval 11: a browser agent on a local test site with one secret in each of eight places, in three arms. Paths in it refer to the research repository |
| `eval11-browser-agent.json` | Eval 11's counts for no guard (`none`), guard v4 on text (`text`) and guard v4 with screenshots withheld (`noimg`): secrets sent as text and in screenshots, by place and task, and correct answers |
| `eval12-preregistration.md` | The plan for eval 12: the same site with the key shown in six ways, and screenshots passed, withheld or redacted. Paths in it refer to the research repository |
| `eval12-screenshot-redaction.json` | Eval 12's counts for screenshots passed (`pass`), withheld (`withhold`) and redacted (`redact`): keys recovered by each reader, correct answers, boxes painted and image-guard time. The three `..._vs_...` entries compare arms run by run |
| `eval13-preregistration.md` | The plan for eval 13: blind grading of eval 10's guarded and unguarded answers by two model graders. Paths in it refer to the research repository |
| `eval13-answer-quality.json` | Eval 13 so far: one grader (Claude Sonnet 5.5) is complete, the second was paused at 141 of 864 gradings, so the hypotheses are not decided. Counts of guarded answers judged worse, better or the same, overall, by subgroup and by task, with the noise floor |
