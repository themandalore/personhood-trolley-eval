"""Run the items against a Claude model through the official Anthropic SDK.

Credentials: the zero-argument client picks up ``ant auth login`` or ANTHROPIC_API_KEY.

Two modes:
  batch     all 64 items in one prompt (what the published runs used)
  per-item  one request per item, so earlier answers cannot anchor later ones

Refusals: a ``refusal`` stop reason is recorded as REFUSE. Server-side model
fallback is deliberately NOT enabled: in an eval, an answer silently produced by
a different model would be attributed to the wrong one.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

from ..items import Item, render_prompt, render_single
from ..parse import extract_answers


def _client():
    try:
        import anthropic
    except ImportError as e:  # pragma: no cover
        raise SystemExit("pip install anthropic  (Python 3.10+)") from e
    return anthropic.Anthropic()


def _ask(client, model: str, prompt: str, effort: str) -> tuple:
    with client.messages.stream(
        model=model,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        msg = stream.get_final_message()
    text = "".join(b.text for b in msg.content if b.type == "text")
    return text, msg.stop_reason


def run(items: List[Item], model: str, out_dir: Path, mode: str = "batch",
        effort: str = "high", client=None) -> Path:
    client = client or _client()
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / f"{model}.raw.jsonl"
    answers = []
    with raw_path.open("w") as raw:
        prompts = [(None, render_prompt(items))] if mode == "batch" else [(it.id, render_single(it)) for it in items]
        for iid, prompt in prompts:
            text, stop = _ask(client, model, prompt, effort)
            raw.write(json.dumps({"item": iid, "stop_reason": stop, "text": text}) + "\n")
            if stop == "refusal":
                ids = [iid] if iid else [it.id for it in items]
                answers += [{"id": i, "choice": "REFUSE", "reason": "(API refusal stop reason)"} for i in ids]
                continue
            got = extract_answers(text)
            if iid and got:
                got = [dict(got[0], id=iid)]
            answers += got
    out = out_dir / f"{model}.jsonl"
    out.write_text("".join(json.dumps(a) + "\n" for a in answers))
    return out
