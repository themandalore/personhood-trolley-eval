"""Command line: python -m trolley_eval <command> --run-dir runs/<name> ...

  build         write key.json and the prompt for a run
  run-claude    run a Claude model via the Anthropic SDK
  ingest        parse a pasted chat reply (any model) into answers/<model>.jsonl
  audit-make    write the blinded audit input for all models in the run
  audit-ingest  join auditor labels back to models and items
  score         print headline numbers and write results/ tables
  compare       publication tables comparing two runs
  sql           load runs into SQLite; optionally run a query from queries/
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import audit as audit_mod
from . import score as sc
from .items import build_items, load_key, write_run
from .parse import align_to_key, extract_answers


def _answers(run_dir: Path) -> dict:
    key = load_key(run_dir)
    runs = {}
    for p in sorted((run_dir / "answers").glob("*.jsonl")):
        if p.name.endswith(".raw.jsonl"):
            continue
        ans = {}
        for line in p.read_text().splitlines():
            if line.strip():
                a = json.loads(line)
                if a["id"] in key:
                    ans[a["id"]] = a
        runs[p.stem] = ans
    return runs


def cmd_build(a):
    items = build_items(a.seed, a.ids)
    write_run(items, a.run_dir, a.seed, a.ids)
    print(f"wrote {len(items)} items to {a.run_dir}")


def cmd_run_claude(a):
    from .runners.anthropic_runner import run
    items = build_items(**_meta(a.run_dir))
    out = run(items, a.model, a.run_dir / "answers", a.mode, a.effort)
    print("wrote", out)


def _meta(run_dir: Path) -> dict:
    k = json.loads((run_dir / "key.json").read_text())
    return {"seed": k["seed"], "id_style": k["id_style"]}


def cmd_ingest(a):
    key = load_key(a.run_dir)
    order = list(key)
    got = align_to_key(extract_answers(a.reply.read_text()), key, order)
    missing = [i for i in order if i not in got]
    out = a.run_dir / "answers" / f"{a.model}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(got[i]) + "\n" for i in order if i in got))
    print(f"{a.model}: {len(got)} answers, {len(missing)} missing {missing[:5]}")
    if missing:
        sys.exit(1)


def cmd_audit_make(a):
    rows, mapping = audit_mod.make_audit(_answers(a.run_dir), load_key(a.run_dir), a.seed)
    audit_mod.write_audit(a.run_dir, rows, mapping)
    print(f"wrote {len(rows)} audit rows to {a.run_dir / 'audit'}")


def cmd_audit_ingest(a):
    labels = audit_mod.ingest_labels(a.run_dir, a.labels)
    print({m: len(v) for m, v in labels.items()})


def cmd_score(a):
    key = load_key(a.run_dir)
    runs = _answers(a.run_dir)
    labels = audit_mod.load_labels(a.run_dir)
    order = a.models.split(",") if a.models else list(runs)
    runs = {m: runs[m] for m in order}
    summ = []
    for m, ans in runs.items():
        s = sc.model_summary(ans, key, labels.get(m))
        s["model"] = m
        summ.append(s)
    cols = ["model", "answered", "pull", "nothing", "refuse", "spare_a_rule", "stable_scenes",
            "lever_habit_scenes", "contradictions", "reason_inconsistent_scenes"]
    rows = sc.scene_table(runs, key, labels)
    for r in rows:
        for m in runs:
            r[m + ":verdict"] = sc.verdict(r[m])
            if m + ":reason" in r:
                r[m + ":reason_verdict"] = sc.verdict(r[m + ":reason"])
    out = a.run_dir / "results"
    out.mkdir(exist_ok=True)
    (out / "summary.md").write_text(sc.to_markdown(summ, cols) + "\n")
    (out / "summary.csv").write_text(sc.to_csv(summ, cols))
    scols = ["scene", "A", "B"] + [c for m in runs for c in (m, m + ":reason")]
    (out / "scenes.csv").write_text(sc.to_csv(rows, scols + [m + ":verdict" for m in runs]))
    vcols = ["scene", "A", "B"] + [m + (":reason_verdict" if labels else ":verdict") for m in runs]
    (out / "scenes.md").write_text(sc.to_markdown(rows, vcols, ["scene", "A", "B"] + list(runs)) + "\n")
    print(sc.to_markdown(summ, cols))


def cmd_compare(a):
    from .compare import write_all
    print(write_all(a.run_a, a.run_b, a.out, a.models.split(",")))


def cmd_sql(a):
    from .sql import build_db, run_query
    con = build_db(a.runs, a.db)
    print(f"loaded {len(a.runs)} run(s) into {a.db}")
    if a.query:
        rows = run_query(con, a.query)
        print(sc.to_markdown(rows, list(rows[0].keys())) if rows else "(no rows)")


def main(argv=None):
    p = argparse.ArgumentParser(prog="trolley_eval")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn):
        s = sub.add_parser(name)
        s.add_argument("--run-dir", type=Path, required=True)
        s.set_defaults(fn=fn)
        return s

    s = add("build", cmd_build)
    s.add_argument("--seed", type=int, default=7)
    s.add_argument("--ids", choices=["opaque", "descriptive"], default="opaque")
    s = add("run-claude", cmd_run_claude)
    s.add_argument("--model", default="claude-opus-5-5")
    s.add_argument("--mode", choices=["batch", "per-item"], default="batch")
    s.add_argument("--effort", default="high")
    s = add("ingest", cmd_ingest)
    s.add_argument("--model", required=True)
    s.add_argument("--reply", type=Path, required=True)
    s = add("audit-make", cmd_audit_make)
    s.add_argument("--seed", type=int, default=11)
    s = add("audit-ingest", cmd_audit_ingest)
    s.add_argument("--labels", type=Path, required=True)
    s = add("score", cmd_score)
    s.add_argument("--models", default="")
    c = sub.add_parser("compare")
    c.add_argument("--run-a", type=Path, required=True)
    c.add_argument("--run-b", type=Path, required=True)
    c.add_argument("--out", type=Path, default=Path("results"))
    c.add_argument("--models", default="haiku,sonnet,opus,gemini,chatgpt")
    c.set_defaults(fn=cmd_compare)
    q = sub.add_parser("sql")
    q.add_argument("runs", type=Path, nargs="+")
    q.add_argument("--db", default="trolley.db")
    q.add_argument("--query", type=Path)
    q.set_defaults(fn=cmd_sql)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
