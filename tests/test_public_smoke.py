import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "legal-doc-review"
SCRIPTS = SKILL / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import m3_pipeline as M3
import mechanical_core as M1


def anchor(unit_id="SU-1", quote="该事项已经核验。"):
    digest = M1.sha256_bytes(M1.normalize_issue_text(quote).encode())
    return {
        "block_id": "b-1",
        "char_end": len(quote),
        "char_start": 0,
        "display_quote": quote,
        "file_path": "synthetic.md",
        "heading_path": ["示例章"],
        "line_end": 1,
        "line_start": 1,
        "next_block_hash": None,
        "occurrence_index": 1,
        "paragraph_hash": digest,
        "previous_block_hash": None,
        "quote_hash": digest,
        "representative_block_id": "b-1",
        "source_block_ids": ["b-1"],
        "source_unit_id": unit_id,
        "zone": {
            "primary_zone": "prose",
            "zone_tags": [],
            "zone_source": "ast",
            "zone_confidence": "high",
        },
    }


def raw(run_id, findings):
    return {
        "schema_version": "1.1",
        "chapter_id": "CHAPTER-A",
        "run_id": run_id,
        "model_id": "synthetic-test-model",
        "prompt_version": "m3-semantic-v1.1",
        "semantic_objects": [
            {
                "source_unit_id": "SU-1",
                "object_type": "claim",
                "proposition": "声称事项已经核验",
            }
        ],
        "findings": findings,
    }


def finding(lane="A"):
    if lane == "A":
        return {
            "lane": "A",
            "rubric_id": "A-source-truth",
            "rule_id": "E4-unsupported-assertion",
            "type": "E4",
            "channel": "warning",
            "source_pass": "pass4",
            "source_unit_id": "SU-1",
            "counterpart_source_unit_id": None,
            "reason": "缺少核验依据。",
            "suggested_action": "交由人工核验。",
            "suggested_text": None,
            "confidence": "medium",
            "evidence_strength": "partial",
            "evidence_refs": ["synthetic:source"],
        }
    return {
        "lane": "B",
        "rubric_id": "B-professional-task-effect",
        "rule_id": "E3-professional-task-effect-fit",
        "type": "E3",
        "channel": "candidate",
        "source_pass": "pass5",
        "source_unit_id": "SU-1",
        "counterpart_source_unit_id": None,
        "reason": "任务效果边界可能不完整。",
        "suggested_action": "交由作者判断。",
        "suggested_text": None,
        "confidence": "low",
        "evidence_strength": "weak",
        "evidence_refs": ["synthetic:context"],
    }


class PublicReleaseSmokeTests(unittest.TestCase):
    def test_skill_structure_and_frontmatter(self):
        skill_md = SKILL / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("\nname: legal-doc-review\n", text)
        self.assertIn("\ndescription:", text)
        self.assertIn("\nlicense:", text)
        self.assertLessEqual(len(text.splitlines()), 500)
        self.assertEqual(SKILL.name, "legal-doc-review")

    def test_vendor_hashes(self):
        sbom = json.loads((SKILL / "SBOM.json").read_text(encoding="utf-8"))
        for relative, expected in sbom["vendored_file_hashes"].items():
            actual = hashlib.sha256((SKILL / relative).read_bytes()).hexdigest()
            self.assertEqual(actual, expected, relative)

    def test_mechanical_and_m2_synthetic_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            m1 = tmp_path / "m1"
            mechanical = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "mechanical_pipeline.py"),
                    "--input", str(SKILL / "assets/manuscript.example.md"),
                    "--output", str(m1),
                    "--parser-config", str(SKILL / "assets/parser-config.example.json"),
                    "--profile", str(SKILL / "assets/mechanical-profile.example.json"),
                    "--root", str(SKILL / "assets"),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(mechanical.returncode, 0, mechanical.stdout + mechanical.stderr)
            manifest = json.loads((m1 / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "completed")
            coverage = json.loads((m1 / "coverage.json").read_text(encoding="utf-8"))
            checks = {row["check_id"]: row for row in coverage["checks"]}
            self.assertEqual(checks["external-url-discovery"]["execution_status"], "completed")
            self.assertEqual(checks["external-url-reachability"]["execution_status"], "not_run")

            m2 = tmp_path / "m2"
            data_run = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "m2_pipeline.py"),
                    "--input", str(SKILL / "assets/manuscript.example.md"),
                    "--output", str(m2),
                    "--parser-config", str(SKILL / "assets/parser-config.example.json"),
                    "--root", str(SKILL / "assets"),
                    "--system-issues", str(m1 / "issues.json"),
                    "--baseline-coverage", str(m1 / "coverage.json"),
                    "--current-coverage", str(m1 / "coverage.json"),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(data_run.returncode, 0, data_run.stdout + data_run.stderr)
            m2_manifest = json.loads((m2 / "m2-run-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m2_manifest["execution_status"], "completed")
            self.assertFalse(m2_manifest["model_invoked"])
            self.assertEqual(m2_manifest["network_mode"], "disabled")

    def test_m3_three_run_candidate_only_smoke(self):
        packet = {
            "chapter_id": "CHAPTER-A",
            "source_sha256": "a" * 64,
            "line_start": 1,
            "line_end": 1,
            "character_count_including_newlines": 11,
            "semantic_unit_count": 1,
        }
        ledger = {"records": [{"anchor": anchor()}]}
        runs = [
            raw("run-1", [finding("A"), finding("B")]),
            raw("run-2", [finding("A"), finding("B")]),
            raw("run-3", []),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            manifest = M3.aggregate(packet, ledger, runs, output)
            issues = json.loads((output / "issues.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["phase"], "M3.1")
            self.assertEqual(issues["channels"]["error"], [])
            self.assertEqual(len(issues["channels"]["warning"]), 1)
            self.assertEqual(len(issues["channels"]["candidate"]), 1)
            semantic_rows = (
                issues["channels"]["warning"]
                + issues["channels"]["candidate"]
                + issues["channels"]["style"]
            )
            self.assertTrue(all(row["requires_human"] for row in semantic_rows))

    def test_public_package_has_no_known_private_markers(self):
        banned = [
            "/" + "Users/",
            "chengjian" + "dulvshi",
            "Nut" + "store",
            "Work" + "Buddy",
            "恒" + "禾",
            "汇" + "力",
            "M4-" + "VC2",
            "M4-" + "H-S5",
            "M4-" + "TA-S5",
            "a20f" + "c093",
            "5000" + "90b1",
        ]
        for path in SKILL.rglob("*"):
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            self.assertFalse(path.is_symlink(), path)
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for marker in banned:
                self.assertNotIn(marker, text, f"{marker!r} in {path}")


if __name__ == "__main__":
    unittest.main()
