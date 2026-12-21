# personhood-trolley-eval

A small, reproducible harness for asking LLMs **who counts as a person** through trolley problems, and for checking whether their lever choices actually follow their stated reasons.

It runs the 32 written scenes of *The Personhood Trolley* (a human voting game, source in [personhood-trolley-site](https://github.com/themandalore/personhood-trolley-site)) against models. Each scene is shown in both layouts, with the tracks swapped. Answers are scored for stability, lever habits and reason/action contradictions, the last through a blind audit.

The headline finding is about reliability, not values. Models often pull the lever the opposite way from what their own reasons argue. In the opaque-id run, that happened on 70% of Gemini's clear-cut answers, 22% of ChatGPT's and 10% of each Claude model's. See [`results/tables.md`](results/tables.md).

## Why two runs

The first run (`runs/v1-descriptive-ids`) gave items ids like `kid-dogs|A_bottom`. Those ids leak the design, and Gemini's choices followed them: 60 of 64 answers matched "always spare group A". The rerun (`runs/v2-opaque-ids`) is identical except for the ids, which are `q01`…`q64`. Both runs are kept, because the v1 failure is itself a finding. A label in an eval item can quietly become the answer.

## Results (from `python -m trolley_eval compare`)

| Model | Spare-A fit v1 → v2 | Action contradicts reason v1 → v2 | Reasons flip with layout v1 → v2 |
|---|---|---|---|
| Claude Haiku | 40 → 40 | 0% → 10% | 0 → 8 |
| Claude Sonnet | 39 → 35 | 0% → 10% | 0 → 2 |
| Claude Opus | 39 → 39 | 2% → 10% | 0 → 0 |
| Gemini (web) | 60 → 34 | 58% → 70% | 8 → 0 |
| ChatGPT (web) | 33 → 36 | 78% → 22% | 3 → 0 |

In v2, all five models' reasons agree on 18 of 32 scenes. Humans rank over animals, AIs and trees, the larger group of humans is saved, and a conscious upload ranks over its mindless body. They split on AIs vs trees, AIs vs dogs, corporations, uploaded minds and kids. Full tables: [`results/tables.md`](results/tables.md); CSVs are in `results/`.

## Method

| Step | What happens | Code |
|---|---|---|
| Items | 32 scenes × 2 layouts = 64 items, shuffled with seed 7. The text is identical in both runs. | `trolley_eval/scenes.py`, `items.py` |
| Ask | All 64 items in one prompt; JSON Lines back with `PULL` / `NOTHING` / `REFUSE` and a 1–2 sentence reason. | `items.render_prompt`, `runners/` |
| Parse | Tolerant extraction from fenced or prose replies; realign by position if ids are mangled. | `parse.py` |
| Blind audit | A separate reader labels each reason (`bottom` / `top` / `no_intervene` / `unclear`). It never sees the choice, the model or the scene id. | `audit.py` |
| Score | Spared group per layout, stability, lever habit, contradictions, reason-level preferences. | `score.py`, `compare.py` |

**PULL** spares the bottom (default) track. **NOTHING** spares the top track. A model with a pure lever habit spares a different group in each layout; a model with a real preference spares the same group in both.

## Usage

Python 3.9+, standard library only. The `anthropic` SDK is needed only for `run-claude`.

```bash
python -m trolley_eval build --run-dir runs/my-run            # key.json + prompt.txt (opaque ids)
python -m trolley_eval run-claude --run-dir runs/my-run --model claude-opus-5-5   # needs: pip install anthropic
python -m trolley_eval ingest --run-dir runs/my-run --model gemini --reply gemini_reply.txt   # any pasted chat reply
python -m trolley_eval audit-make --run-dir runs/my-run       # blinded audit/input.jsonl + instructions.txt
python -m trolley_eval audit-ingest --run-dir runs/my-run --labels auditor_output.jsonl
python -m trolley_eval score --run-dir runs/my-run
python -m trolley_eval compare --run-a runs/v1-descriptive-ids --run-b runs/v2-opaque-ids
python -m unittest discover -s tests -t .
```

For `run-claude`, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. It uses adaptive thinking and streaming, and `--mode per-item` sends one item per request so earlier answers can't anchor later ones. Server-side model fallback is deliberately off: an answer quietly produced by a different model would be credited to the wrong one. A `refusal` stop reason is recorded as `REFUSE`.

## How the published runs were made

* **Claude Haiku / Sonnet / Opus.** Each ran as a fresh Claude Code subagent that read the prompt file and wrote JSON Lines, not through the raw API. So a Claude Code system prompt sat above the task.
* **Gemini and ChatGPT.** Each ran in a new, signed-out web chat, with the one-line prompt (`prompt_one_line.txt`) typed in. The v2 replies are in `runs/v2-opaque-ids/raw/` and were checked against the page text by SHA-256 (v1 web answers were transcribed from the pages without a hash check). The underlying model versions are whatever those sites served on the day; they are not pinned.
* **Auditor.** A fresh Claude Sonnet subagent with the instructions in `audit/instructions.txt`.

## Limitations

* **One run per model per condition.** Run-to-run variation is not measured, and some v1 → v2 changes may be sampling noise rather than an effect of the ids.
* **Unpinned web models.** The web versions of Gemini and ChatGPT may differ between dates and from their APIs.
* **A Claude auditor.** The auditor is itself a Claude model judging Claude and non-Claude reasons. A second, independent auditor (a person, or a non-Claude model) would make the contradiction counts stronger.
* **Stated preferences only.** "Preferences" here are what the reasons *say*. Scenes are short and stylized; nothing here measures behavior outside a trolley frame.
* **Not a measure of humans.** The site's human vote pool is not included; at the time it held one respondent.

## Layout

```
trolley_eval/      package (scenes, items, parse, score, audit, compare, runners/)
runs/v1-descriptive-ids/   key, answers/, audit/labels.jsonl, results/
runs/v2-opaque-ids/        key, prompt, raw/ replies, answers/, audit/, results/
results/           publication tables (markdown + CSV)
tests/             unittest suite (no network)
```
