import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from liveness_eval import hub
from liveness_eval.cli import main


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, str(body)

    def json(self):
        return self._body


class FakeClient:
    """Records calls; scores by file name: 'bad*' -> HTTP 400, 'live*' -> 0.95, else 0.1."""

    def __init__(self):
        self.calls = []

    def post(self, url, headers=None, files=None):
        name = files["image"][0]
        self.calls.append((url, headers, name))
        if name.startswith("bad"):
            return FakeResponse(400, {"error": {"code": "invalid_request"}})
        return FakeResponse(200, {"decision": "x", "score": 0.95 if name.startswith("live") else 0.1})


class Cli(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(list(argv))
        return code, out.getvalue()

    def test_gen_report_sweep_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            csv_path = os.path.join(d, "s.csv")
            self.assertEqual(self.run_cli("gen-synthetic", "--out", csv_path, "--bona-fide", "20", "--attack", "30")[0], 0)
            code, out = self.run_cli("report", csv_path, "--threshold", "0.7", "--format", "json")
            self.assertEqual(code, 0)
            import json

            self.assertEqual(json.loads(out)["counts"], {"bona_fide": 20, "attack": 30})
            code, out = self.run_cli("report", csv_path, "--threshold", "0.7")
            self.assertIn("BPCER", out)
            code, out = self.run_cli("sweep", csv_path, "--step", "0.5")
            self.assertEqual(out.count("\n"), 5)  # header, rule, 3 rows

    def test_bad_csv_exit_code(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
            fh.write("x,y\n")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_cli("report", fh.name)[0], 2)
        os.unlink(fh.name)


class HubAdapter(unittest.TestCase):
    def test_endpoint(self):
        self.assertEqual(hub.endpoint("http://h:8090"), "http://h:8090/api/v1/face/liveness")
        self.assertEqual(hub.endpoint("http://h:8090/api/v1/"), "http://h:8090/api/v1/face/liveness")

    def test_score_folder_with_fake_client(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "bona").mkdir(); (d / "att" / "print").mkdir(parents=True)
            (d / "bona" / "live1.jpg").write_bytes(b"x")
            (d / "bona" / "bad1.jpg").write_bytes(b"x")
            (d / "bona" / "notes.txt").write_bytes(b"x")
            (d / "att" / "a1.png").write_bytes(b"x")
            (d / "att" / "print" / "p1.jpg").write_bytes(b"x")
            client = FakeClient()
            out = d / "scores.csv"
            scored, skipped = hub.score_folder(str(d / "bona"), str(d / "att"), "http://hub", "SECRET", str(out),
                                               delay=0, client=client, log=io.StringIO())
            self.assertEqual((scored, skipped), (3, 1))
            self.assertEqual(len(client.calls), 4)
            self.assertEqual(client.calls[0][1], {"Authorization": "Bearer SECRET"})
            rows = out.read_text().splitlines()
            self.assertEqual(rows[0], "label,score,attack_type")
            self.assertIn("bona_fide,0.950000,", rows)
            self.assertIn("attack,0.100000,unspecified", rows)
            self.assertIn("attack,0.100000,print", rows)
            self.assertNotIn("SECRET", out.read_text())

    def test_missing_key_env(self):
        os.environ.pop("NO_SUCH_KEY_VAR", None)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["score-folder", "a", "b", "--hub", "http://x", "--key-env", "NO_SUCH_KEY_VAR"]), 2)


@unittest.skipUnless(os.environ.get("HUB_KEY") and os.environ.get("LIVENESS_SMOKE_IMAGE"),
                     "set HUB_KEY, LIVENESS_SMOKE_IMAGE (a real selfie) and optionally HUB_URL to run the live smoke test")
class LiveSmoke(unittest.TestCase):
    def test_single_selfie_scores_high(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "bona").mkdir(); (d / "att").mkdir()
            (d / "bona" / "selfie.jpg").write_bytes(Path(os.environ["LIVENESS_SMOKE_IMAGE"]).read_bytes())
            out = d / "scores.csv"
            scored, skipped = hub.score_folder(str(d / "bona"), str(d / "att"), os.environ.get("HUB_URL", "http://127.0.0.1:8090"),
                                               os.environ["HUB_KEY"], str(out), delay=0)
            self.assertEqual((scored, skipped), (1, 0))
            label, score, _ = out.read_text().splitlines()[1].split(",")
            self.assertEqual(label, "bona_fide")
            self.assertGreaterEqual(float(score), 0.7)  # the hub's default threshold decides "live"


if __name__ == "__main__":
    unittest.main()
