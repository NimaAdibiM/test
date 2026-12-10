import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from phase3.__main__ import main
from phase3.contracts import ROOT, SYN, read_json
from phase3.synthetic import generate


class DeliveryTest(unittest.TestCase):
    def test_receipt_of_supplied_handoff(self):
        proof=read_json(ROOT/"evidence/input_audit/source_check.json")
        actual=read_json(ROOT/"evidence/input_audit/preflight.json")
        self.assertEqual(proof["current_handoff_prepare_tables"],[])
        self.assertEqual(proof["handoff_mismatches"],[])
        self.assertEqual(proof["legacy_mismatches"],[])
        self.assertEqual(actual["official_split"],"LOCKED")
        self.assertFalse(actual["verified_rows"])
        self.assertFalse(actual["files"]["labels.csv.gz"]["exists"])
        self.assertEqual(sum(r["delta"] for r in proof["historical_counts"].values()),101)

    def test_missing_coverage_and_formal_runner_block(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)
            root=path/"fixture"
            generate(root)
            cfg=path/"config.json"
            cfg.write_text('{"scope":"full"}',encoding="utf-8")
            self.assertEqual(main(["validation-baselines","--root",str(root),"--config",str(cfg),
                                   "--out",str(path/"research")]),2)
            self.assertFalse((path/"research").exists())
            result=path/"preflight.json"
            self.assertEqual(main(["preflight","--root",str(root),"--report",str(result),
                                   "--config",str(path/"no-config")]),2)
            self.assertTrue(any("Invalid config" in problem for problem in read_json(result)["problems"]))
