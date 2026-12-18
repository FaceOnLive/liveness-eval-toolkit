import json
import math
import os
import tempfile
import unittest

from liveness_eval.metrics import (ATTACK, BONA_FIDE, Sample, apcer, bpcer, equal_error_rate, evaluate,
                                   frange, load_csv, roc_auc, sweep)
from liveness_eval.synthetic import generate

# Hand-worked example (see README "How the numbers are defined").
BONA = [0.9, 0.8, 0.6, 0.3]
PRINT = [0.7, 0.2, 0.1]
REPLAY = [0.5, 0.95]


def hand_samples():
    return ([Sample(BONA_FIDE, s) for s in BONA] + [Sample(ATTACK, s, "print") for s in PRINT]
            + [Sample(ATTACK, s, "replay") for s in REPLAY])


class HandComputed(unittest.TestCase):
    def test_threshold_0_7(self):
        r = evaluate(hand_samples(), 0.7)
        # bona fide >= 0.7: 0.9, 0.8 -> 2 of 4 rejected -> BPCER 0.5
        self.assertAlmostEqual(r["bpcer"], 0.5)
        # print: only 0.7 accepted (tie counts as accepted) -> 1/3 ; replay: 0.95 -> 1/2
        self.assertAlmostEqual(r["apcer_by_type"]["print"]["apcer"], 1 / 3)
        self.assertAlmostEqual(r["apcer_by_type"]["replay"]["apcer"], 0.5)
        self.assertEqual(r["apcer_worst"], {"attack_type": "replay", "value": 0.5})
        self.assertAlmostEqual(r["apcer_pooled"], 2 / 5)
        self.assertAlmostEqual(r["acer"], 0.5)  # (0.5 + 0.5) / 2
        self.assertAlmostEqual(r["acer_pooled"], 0.45)  # (0.4 + 0.5) / 2

    def test_auc_by_hand(self):
        # 20 pairs: 0.9 beats 4, 0.8 beats 4, 0.6 beats 3, 0.3 beats 2 -> 13/20
        self.assertAlmostEqual(roc_auc(BONA, PRINT + REPLAY), 0.65)

    def test_eer_by_hand(self):
        # At t=0.7: pooled APCER 0.4, BPCER 0.5 (gap 0.1, the smallest) -> EER 0.45
        eer, thr = equal_error_rate(BONA, PRINT + REPLAY)
        self.assertAlmostEqual(eer, 0.45)
        self.assertEqual(thr, 0.7)

    def test_sweep_matches_evaluate(self):
        rows = sweep(hand_samples(), [0.0, 0.7, 1.0])
        self.assertEqual([r["threshold"] for r in rows], [0.0, 0.7, 1.0])
        self.assertEqual((rows[0]["bpcer"], rows[0]["apcer_pooled"]), (0.0, 1.0))
        self.assertAlmostEqual(rows[1]["acer"], 0.5)
        self.assertEqual((rows[2]["bpcer"], rows[2]["apcer_pooled"]), (1.0, 0.0))


class EdgeCases(unittest.TestCase):
    def test_perfect_separation(self):
        s = [Sample(BONA_FIDE, 0.9), Sample(BONA_FIDE, 0.8), Sample(ATTACK, 0.2, "print"), Sample(ATTACK, 0.1, "print")]
        r = evaluate(s, 0.5)
        self.assertEqual((r["bpcer"], r["apcer_pooled"], r["acer"], r["eer"], r["auc"]), (0.0, 0.0, 0.0, 0.0, 1.0))

    def test_all_ties_is_chance(self):
        s = [Sample(BONA_FIDE, 0.5), Sample(BONA_FIDE, 0.5), Sample(ATTACK, 0.5, "print"), Sample(ATTACK, 0.5, "print")]
        self.assertEqual(roc_auc([0.5, 0.5], [0.5, 0.5]), 0.5)
        self.assertEqual(equal_error_rate([0.5, 0.5], [0.5, 0.5])[0], 0.5)
        r = evaluate(s, 0.5)  # score == threshold is accepted as live
        self.assertEqual((r["bpcer"], r["apcer_pooled"]), (0.0, 1.0))

    def test_tie_at_threshold_is_accepted(self):
        self.assertEqual(apcer([0.7], 0.7), 1.0)
        self.assertEqual(bpcer([0.7], 0.7), 0.0)

    def test_empty_attack_class(self):
        r = evaluate([Sample(BONA_FIDE, 0.9), Sample(BONA_FIDE, 0.1)], 0.5)
        self.assertEqual(r["bpcer"], 0.5)
        for k in ("acer", "eer", "auc", "apcer_pooled"):
            self.assertIsNone(r[k], k)
        self.assertIsNone(r["apcer_worst"]["value"])
        self.assertTrue(r["notes"])

    def test_empty_bona_fide_class(self):
        r = evaluate([Sample(ATTACK, 0.9, "print"), Sample(ATTACK, 0.1, "print")], 0.5)
        self.assertEqual(r["apcer_worst"]["value"], 0.5)
        for k in ("bpcer", "acer", "eer", "auc"):
            self.assertIsNone(r[k], k)
        self.assertTrue(r["notes"])

    def test_single_attack_type_worst_equals_pooled(self):
        s = [Sample(BONA_FIDE, 0.9), Sample(ATTACK, 0.8, "print"), Sample(ATTACK, 0.1, "print")]
        r = evaluate(s, 0.5)
        self.assertEqual(r["apcer_worst"]["value"], r["apcer_pooled"])
        self.assertEqual(list(r["apcer_by_type"]), ["print"])

    def test_worst_case_hides_in_pooled_average(self):
        # One easy type (100 samples all rejected) dilutes a type that always gets through.
        s = [Sample(BONA_FIDE, 0.9)] + [Sample(ATTACK, 0.1, "print")] * 99 + [Sample(ATTACK, 0.9, "mask")]
        r = evaluate(s, 0.5)
        self.assertAlmostEqual(r["apcer_pooled"], 0.01)
        self.assertEqual(r["apcer_worst"], {"attack_type": "mask", "value": 1.0})

    def test_frange(self):
        self.assertEqual(frange(0, 1, 0.25), [0, 0.25, 0.5, 0.75, 1.0])
        with self.assertRaises(ValueError):
            frange(0, 1, 0)

    def test_json_is_valid_json(self):
        json.dumps(evaluate(hand_samples(), 0.7), allow_nan=False)
        json.dumps(evaluate([Sample(BONA_FIDE, 0.1), Sample(ATTACK, 0.1, "p")], 0.5), allow_nan=False)


class CsvLoading(unittest.TestCase):
    def _load(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
            fh.write(text)
        try:
            return load_csv(fh.name)
        finally:
            os.unlink(fh.name)

    def test_ok_with_and_without_attack_type(self):
        s = self._load("label,score,attack_type\nbona_fide,0.9,\nattack,0.2,print\nattack,0.3,\n")
        self.assertEqual([x.attack_type for x in s], [None, "print", "unspecified"])
        s = self._load("label,score\nBONA_FIDE,0.9\nattack,0.1\n")
        self.assertEqual(len(s), 2)

    def test_errors(self):
        for text in ("a,b\n1,2\n", "label,score\nreal,0.5\n", "label,score\nattack,abc\n", "label,score\nattack,nan\n"):
            with self.assertRaises(ValueError, msg=text):
                self._load(text)


class Synthetic(unittest.TestCase):
    def test_deterministic_and_sized(self):
        a, b = generate(10, 20, seed=1), generate(10, 20, seed=1)
        self.assertEqual(a, b)
        self.assertEqual(sum(1 for s in a if s.label == BONA_FIDE), 10)
        self.assertEqual({s.attack_type for s in a if s.label == ATTACK}, {"print", "screen_replay", "mask"})
        self.assertTrue(all(0 <= s.score <= 1 for s in a))


if __name__ == "__main__":
    unittest.main()
