import argparse
from collections import Counter
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import expansion
import golden


class ExpansionTests(unittest.TestCase):
    def test_frozen_cases(self):
        rows = [json.loads(line) for line in expansion.OUT.read_text().splitlines()]
        self.assertEqual(rows, expansion.public_rows())
        self.assertEqual(len({r["id"] for r in rows}), 80)
        self.assertEqual(Counter(r["split"] for r in rows), {"dev": 56, "holdout": 24})
        for split in ["dev", "holdout"]:
            part = [r for r in rows if r["split"] == split]
            self.assertEqual({r["bundle"] for r in part}, {"ai-agent", "messenger", "mail", "other"})
            agent = [r["before"] for r in part if r["bundle"] == "ai-agent"]
            self.assertTrue({"O", "X", "진행", "동의", "다른 방향"} < set(agent))
        for row in rows:
            self.assertTrue(0 < len(row["before"]) <= 16)
            self.assertTrue(row["truth"] and row["ax"]["elements"])
            self.assertEqual(row["source"], "synthetic-expand")

    def test_reversal_and_abstention(self):
        row = {"truth": "다시 실행해 줘.", "reference": "다시 돌려 줘!"}
        passed = dict.fromkeys(expansion.AXES, True)
        self.assertEqual(expansion.score(row, row["truth"], passed)["score"], 0)
        self.assertEqual(expansion.score(row, "", passed)["score"], 0)
        passed["opposite"] = False
        self.assertEqual(expansion.score(row, "다시 돌려줘", passed)["score"], 100)
        self.assertAlmostEqual(expansion.dice("아아아", "아아"), 2/3)

    def test_public_cli_rejects_substituted_text_before_launch(self):
        parser = argparse.ArgumentParser()
        expansion.add_parser(parser.add_subparsers())
        for flag in ("--codex", "--claude"):
            args = parser.parse_args(["expand", "test", flag, "remote", "--stage", "generate"])
            args.extra = []
            rows = expansion.public_rows()
            rows[0]["before"] = "합성 세트에 없는 값"
            changed = "\n".join(json.dumps(row) for row in rows)
            with patch.object(Path, "read_text", return_value=changed), patch.object(expansion, "timed_cli") as cli:
                with self.assertRaisesRegex(SystemExit, "synthetic expansion set"):
                    expansion.run(args, golden)
                cli.assert_not_called()

    def test_private_never_calls_public_code(self):
        parser = argparse.ArgumentParser()
        expansion.add_parser(parser.add_subparsers())
        for flags in [
            ["--codex", "remote", "--judge-model", "judge"],
            ["--claude", "remote", "--judge-model", "judge"],
            ["--model", "local", "--judge-codex", "remote"],
            ["--model", "local"],
        ]:
            args = parser.parse_args(["expand", "test", "--private"] + flags)
            args.extra = []
            with self.assertRaises(SystemExit), patch.object(expansion, "timed_cli") as remote:
                expansion.run(args, golden)
            remote.assert_not_called()
        args = parser.parse_args(["expand", "test", "--private", "--model", "local", "--judge-model", "judge"])
        args.extra = []
        with patch.object(golden, "gw_eval_binary", return_value=Path("gw-eval")), \
             patch.object(expansion, "public_rows") as public, patch.object(expansion, "timed_cli") as remote, \
             patch.object(expansion.subprocess, "run") as run:
            expansion.run(args, golden)
        public.assert_not_called()
        remote.assert_not_called()
        cmd = run.call_args.args[0]
        self.assertIn("--expand-private", cmd)
        self.assertNotIn("--json", cmd)
        self.assertNotIn("--verbose", cmd)

    def test_latency_excludes_absences_but_quality_does_not(self):
        blank = dict.fromkeys((*expansion.AXES, "score", "similarity"), 0)
        rows = [dict(blank, completion="", milliseconds=10, bundle="mail"),
                dict(blank, completion="동의합니다.", milliseconds=100, bundle="mail", score=100)]
        scores = expansion.summarize(rows, 450, golden.percentile, golden.mean)["all"]
        self.assertEqual((scores["score"], scores["shown"], scores["previewP50"]), (50, 1, 550))


if __name__ == "__main__":
    unittest.main()
