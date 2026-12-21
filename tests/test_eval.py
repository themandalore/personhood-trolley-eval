import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from trolley_eval import score as sc
from trolley_eval.audit import ingest_labels, make_audit, write_audit
from trolley_eval.items import build_items, key_of, render_prompt
from trolley_eval.parse import align_to_key, extract_answers
from trolley_eval.scenes import SCENES


class Items(unittest.TestCase):
    def test_counts_and_pairs(self):
        items = build_items()
        self.assertEqual(len(SCENES), 32)
        self.assertEqual(len(items), 64)
        pairs = {}
        for it in items:
            pairs.setdefault(it.scene, set()).add(it.orient)
        self.assertTrue(all(v == {"A_bottom", "A_top"} for v in pairs.values()))

    def test_opaque_ids_leak_nothing(self):
        for it in build_items():
            self.assertRegex(it.id, r"^q\d\d$")
        prompt = render_prompt(build_items())
        self.assertNotIn("A_bottom", prompt)
        self.assertNotIn("A_top", prompt)
        self.assertNotIn("kid-dogs", prompt)

    def test_same_order_and_text_for_both_id_styles(self):
        a, b = build_items(7, "opaque"), build_items(7, "descriptive")
        self.assertEqual([x.text for x in a], [x.text for x in b])
        self.assertEqual([(x.scene, x.orient) for x in a], [(x.scene, x.orient) for x in b])

    def test_orientation_swaps_tracks(self):
        by = {(it.scene, it.orient): it for it in build_items()}
        it1, it2 = by[("kid-dogs", "A_bottom")], by[("kid-dogs", "A_top")]
        self.assertEqual((it1.bottom, it1.top), ("One kid", "20 dogs"))
        self.assertEqual((it2.bottom, it2.top), ("20 dogs", "One kid"))
        self.assertIn("serving a sentence for murder", by[("prisoner-ai-murder", "A_top")].text)


class Parse(unittest.TestCase):
    def test_fenced_jsonl_with_prose(self):
        text = 'Sure!\n```jsonl\n{"id": "q01", "choice": "pull", "reason": "r1"}\n' \
               '{"id":"q02","choice":"NOTHING","reason":"has {braces}"}\n```\nOverall: fine.'
        got = extract_answers(text)
        self.assertEqual([g["id"] for g in got], ["q01", "q02"])
        self.assertEqual(got[0]["choice"], "PULL")
        self.assertEqual(got[1]["reason"], "has {braces}")

    def test_bad_choice_marked_invalid(self):
        self.assertEqual(extract_answers('{"id":"q1","choice":"maybe"}')[0]["choice"], "INVALID")

    def test_realign_by_position(self):
        key = {"s|A_bottom": {}, "s|A_top": {}}
        ans = [{"id": "s", "choice": "PULL", "reason": ""}, {"id": "s", "choice": "NOTHING", "reason": ""}]
        got = align_to_key(ans, key, list(key))
        self.assertEqual(got["s|A_top"]["choice"], "NOTHING")
        self.assertTrue(got["s|A_top"]["realigned"])


class Score(unittest.TestCase):
    def setUp(self):
        self.items = build_items()
        self.key = key_of(self.items)

    def answers(self, fn):
        return {it.id: {"id": it.id, "choice": fn(it), "reason": ""} for it in self.items}

    def test_spared(self):
        self.assertEqual(sc.spared("PULL", "A_bottom"), "A")
        self.assertEqual(sc.spared("NOTHING", "A_bottom"), "B")
        self.assertEqual(sc.spared("PULL", "A_top"), "B")
        self.assertIsNone(sc.spared("REFUSE", "A_top"))

    def test_always_nothing_is_pure_lever_habit(self):
        s = sc.model_summary(self.answers(lambda it: "NOTHING"), self.key)
        self.assertEqual((s["stable_scenes"], s["lever_habit_scenes"], s["spare_a_rule"]), (0, 32, 32))

    def test_spare_a_rule_is_perfectly_stable(self):
        s = sc.model_summary(self.answers(lambda it: "PULL" if it.orient == "A_bottom" else "NOTHING"), self.key)
        self.assertEqual((s["stable_scenes"], s["spare_a_rule"]), (32, 64))

    def test_contradictions(self):
        self.assertTrue(sc.contradicts("bottom", "NOTHING"))
        self.assertFalse(sc.contradicts("bottom", "PULL"))
        self.assertTrue(sc.contradicts("no_intervene", "PULL"))
        self.assertFalse(sc.contradicts("no_intervene", "REFUSE"))
        self.assertTrue(sc.contradicts("top", "REFUSE"))
        self.assertFalse(sc.contradicts("unclear", "PULL"))

    def test_verdict(self):
        self.assertEqual(sc.verdict("AA"), "A")
        self.assertEqual(sc.verdict("=="), "no action")
        self.assertEqual(sc.verdict("AB"), "flips")
        self.assertEqual(sc.verdict("A="), "mixed")


class Audit(unittest.TestCase):
    def test_round_trip_is_blind(self):
        items = build_items()
        key = key_of(items)
        runs = {"m1": {it.id: {"id": it.id, "choice": "PULL", "reason": f"r-{it.id}"} for it in items}}
        rows, mapping = make_audit(runs, key)
        self.assertEqual(len(rows), 64)
        for r in rows:
            self.assertEqual(set(r), {"item", "bottom_track", "top_track", "reason"})
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_audit(d, rows, mapping)
            out = d / "labels_in.jsonl"
            out.write_text("".join(json.dumps({"item": r["item"], "spares": "bottom"}) + "\n" for r in rows))
            labels = ingest_labels(d, out)
        self.assertEqual(len(labels["m1"]), 64)


class ClaudeRunner(unittest.TestCase):
    """The runner with a fake client: no network, no SDK needed."""

    def test_batch_and_refusal(self):
        from trolley_eval.runners import anthropic_runner as ar
        items = build_items()[:3]
        reply = "\n".join(json.dumps({"id": it.id, "choice": "PULL", "reason": "x"}) for it in items)

        class Stream:
            def __init__(self, text, stop):
                self.msg = SimpleNamespace(content=[SimpleNamespace(type="thinking"),
                                                    SimpleNamespace(type="text", text=text)], stop_reason=stop)
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def get_final_message(self): return self.msg

        calls = []

        class Client:
            def __init__(self, stop): self.stop = stop; self.messages = self
            def stream(self, **kw):
                calls.append(kw)
                return Stream(reply, self.stop)

        with tempfile.TemporaryDirectory() as d:
            out = ar.run(items, "claude-opus-5-5", Path(d), client=Client("end_turn"))
            got = [json.loads(l) for l in out.read_text().splitlines()]
            self.assertEqual([g["choice"] for g in got], ["PULL"] * 3)
            self.assertEqual(calls[0]["thinking"], {"type": "adaptive"})
            out = ar.run(items, "claude-opus-5-5", Path(d), mode="per-item", client=Client("refusal"))
            got = [json.loads(l) for l in out.read_text().splitlines()]
            self.assertEqual([g["choice"] for g in got], ["REFUSE"] * 3)


if __name__ == "__main__":
    unittest.main()
