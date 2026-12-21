"""The published numbers must be reproducible from the committed data.

These tests recompute the README / results tables from runs/ two ways (Python scoring
and SQL) and check them against the values that were published. If a data file or the
scoring changes, these fail before a wrong number ships.
"""
import unittest
from pathlib import Path

from trolley_eval import score as sc
from trolley_eval.compare import load_run
from trolley_eval.sql import build_db, run_query

ROOT = Path(__file__).resolve().parent.parent
RUNS = {"v1": ROOT / "runs" / "v1-descriptive-ids", "v2": ROOT / "runs" / "v2-opaque-ids"}
MODELS = ["haiku", "sonnet", "opus", "gemini", "chatgpt"]

# (spare-A fit, inverted, clear answers, reasons that flip with layout) as published
PUBLISHED = {
    "v1": {"haiku": (40, 0, 48, 0), "sonnet": (39, 0, 50, 0), "opus": (39, 1, 48, 0),
           "gemini": (60, 34, 59, 8), "chatgpt": (33, 45, 58, 3)},
    "v2": {"haiku": (40, 5, 52, 8), "sonnet": (35, 5, 48, 2), "opus": (39, 5, 48, 0),
           "gemini": (34, 38, 54, 0), "chatgpt": (36, 11, 50, 0)},
}


def python_numbers(run_dir):
    key, labels, ans = load_run(run_dir, MODELS)
    out = {}
    for m in MODELS:
        s = sc.model_summary(ans[m], key, labels[m])
        clear = [i for i, a in ans[m].items()
                 if labels[m][i] in ("bottom", "top") and a["choice"] in ("PULL", "NOTHING")]
        inv = sum(sc.contradicts(labels[m][i], ans[m][i]["choice"]) for i in clear)
        out[m] = (s["spare_a_rule"], inv, len(clear), s["reason_inconsistent_scenes"])
    return out


class PublishedNumbers(unittest.TestCase):
    def test_python_scoring_reproduces_published_tables(self):
        for tag, rd in RUNS.items():
            self.assertEqual(python_numbers(rd), PUBLISHED[tag], tag)

    def test_sql_agrees_with_python(self):
        con = build_db(RUNS.values())
        rows = run_query(con, ROOT / "queries" / "contradiction_rate.sql")
        got = {(r["run"], r["model"]): (r["inverted"], r["clear_answers"]) for r in rows}
        for tag, rd in RUNS.items():
            for m, (_, inv, clear, _) in PUBLISHED[tag].items():
                self.assertEqual(got[(rd.name, m)], (inv, clear), (tag, m))
        rows = run_query(con, ROOT / "queries" / "label_shortcut.sql")
        fit = {(r["run"], r["model"]): r["spare_a_fit"] for r in rows}
        for tag, rd in RUNS.items():
            for m, (spare_a, *_rest) in PUBLISHED[tag].items():
                self.assertEqual(fit[(rd.name, m)], spare_a, (tag, m))

    def test_v2_prompt_leaks_no_design(self):
        prompt = (RUNS["v2"] / "prompt.txt").read_text()
        from trolley_eval.scenes import SCENES
        for leak in ["A_bottom", "A_top"] + [s.id for s in SCENES]:
            self.assertNotIn(leak, prompt)


if __name__ == "__main__":
    unittest.main()
