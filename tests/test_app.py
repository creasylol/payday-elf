import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PAYDAY_ELF_STATE"] = str(Path(tempfile.mkdtemp()) / "state.json")
import app

class TestElf(unittest.TestCase):
    def setUp(self):
        self.state = app.seed_state()

    def test_seed_13_slots(self):
        self.assertEqual(len(self.state["slots"]), 13)
        self.assertTrue(all(s["amount_sol"] == 0.25 for s in self.state["slots"]))

    def test_scoreboard_gap(self):
        sb = app.scoreboard(self.state)
        self.assertEqual(sb["accepted_sol"], 3.25)
        self.assertEqual(sb["paid_sol"], 0)
        self.assertEqual(sb["gap_sol"], 3.25)
        self.assertEqual(sb["owed_ngn"], 576600)
        self.assertGreater(sb["panic_pct"], 0)

    def test_paid_reduces_gap(self):
        self.state["slots"][0]["status"] = "paid"
        sb = app.scoreboard(self.state)
        self.assertEqual(sb["paid_sol"], 0.25)
        self.assertEqual(sb["gap_sol"], 3.0)

    def test_classify(self):
        self.assertEqual(app.classify("scoped acceptance confirmed"), "accepted")
        self.assertEqual(app.classify("payment confirmed"), "paid")
        self.assertEqual(app.classify("revision required"), "hold")
        self.assertEqual(app.classify("hello"), "note")

    def test_demo_check_no_token(self):
        os.environ.pop("GITHUB_CONNECTOR_GATEWAY_URL", None)
        mode, events = app.github_check(self.state)
        self.assertIn("demo", mode)
        self.assertIn("DEMO MODE", events[0]["text"])

    def test_nudge_never_posts(self):
        draft = app.nudge_draft(self.state)
        self.assertIn("13 accepted", draft)
        self.assertIn("3.25 SOL pending", draft)

    def test_render_tacky(self):
        html = app.render(self.state)
        for needle in ["Accepted ≠ Paid", "Rent Panic Meter", "Comic Sans",
                       "THE GAP", "PO-AUTH-01", "Copy nudge"]:
            self.assertIn(needle, html)

    def test_persistence_roundtrip(self):
        app.save_state(self.state)
        loaded = app.load_state()
        self.assertEqual(loaded["rent_ngn"], 300000)
        self.assertEqual(loaded["fees_ngn"], 276600)

if __name__ == "__main__":
    unittest.main()
