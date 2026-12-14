"""Unit tests for CI infrastructure, with no Maven build or external services."""
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ci


class Diagnostics(unittest.TestCase):
    def test_success_requires_evidence(self):
        stage = [{"stage": "reactor", "exit": 0}]
        self.assertEqual(ci.classify("success", stage, {"tests": 1, "failed": 0, "errors": 0}, "full"), "PASS")
        self.assertEqual(ci.classify("success", stage, {"tests": 0, "failed": 0, "errors": 0}, "full"), "EVIDENCE_FAILED")
        self.assertEqual(ci.classify("success", [], {"tests": 1, "failed": 0, "errors": 0}, "full"), "EVIDENCE_FAILED")
        self.assertEqual(ci.classify("success", stage, {"tests": 1, "failed": 0, "errors": 0, "skipped": 1}, "full"), "EVIDENCE_FAILED")
        self.assertEqual(ci.classify("success", [{"stage": "reactor", "exit": 1}], {"tests": 1, "failed": 0, "errors": 0}, "full"), "EVIDENCE_FAILED")

    def test_incomplete_acceptance_stages(self):
        totals = {"tests": 1, "failed": 0, "errors": 0}
        self.assertEqual(ci.classify("success", [{"stage": "build", "exit": 0}], totals, "acceptance"),
                         "EVIDENCE_FAILED")

    def test_failure_classification(self):
        counts = {"tests": 1, "failed": 1, "errors": 0}
        self.assertEqual(ci.classify("failure", [{"stage": "reactor", "exit": 1}], counts, "full"), "TEST_FAILED")
        counts["failed"] = 0
        self.assertEqual(ci.classify("failure", [{"stage": "build", "exit": 1}], counts, "acceptance"), "BUILD_FAILED")
        self.assertEqual(ci.classify("failure", [{"stage": "reactor", "exit": 1}], counts, "full"), "MAVEN_FAILED")
        self.assertEqual(ci.classify("failure", [], counts, "full"), "SETUP_OR_START_FAILED")
        self.assertEqual(ci.classify("cancelled", [], counts, "full"), "CANCELLED")
        self.assertEqual(ci.classify("skipped", [], counts, "full"), "SKIPPED")

    def test_reports(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            report = root / "module/target/surefire-reports/TEST-Example.xml"
            report.parent.mkdir(parents=True)
            report.write_text('<testsuite tests="4"><testcase classname="Example" name="ok"/>'
                              '<testcase classname="Example" name="fail"><failure message="wrong"/></testcase>'
                              '<testcase classname="Example" name="error"><error/></testcase>'
                              '<testcase classname="Example" name="skip"><skipped/></testcase></testsuite>')
            totals, failures = ci.report_results(root)
            self.assertEqual(totals, dict(tests=4, passed=1, failed=1, errors=1, skipped=1))
            self.assertEqual(len(failures), 2)
            report.write_text('<testsuite tests="2"><testcase name="one"/></testsuite>')
            with self.assertRaises(ValueError):
                ci.report_results(root)

    def test_report_artifact_is_not_counted_twice(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            report = root / "module/target/surefire-reports/TEST-Example.xml"
            report.parent.mkdir(parents=True)
            report.write_text('<testsuite tests="1"><testcase classname="Example" name="ok"/></testsuite>')
            output = root / "ci-results"
            copied = output / "reports" / report.relative_to(root)
            copied.parent.mkdir(parents=True)
            copied.write_bytes(report.read_bytes())
            totals, _ = ci.report_results(root, output)
            self.assertEqual(totals["tests"], 1)

    def test_class_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(ValueError):
                ci.class_manifest(root)
            f = root / "A.class"
            f.write_bytes(b"first")
            before = ci.class_manifest(root)
            f.write_bytes(b"second")
            self.assertNotEqual(before, ci.class_manifest(root))


class WorkflowScheduling(unittest.TestCase):
    def test_target_matrix(self):
        workflow = (Path(__file__).resolve().parents[1] / "workflows/maven.yml").read_text(encoding="utf-8")
        matrices = re.findall(r"'(\[\{.*?\}\])'", workflow, re.DOTALL)
        self.assertEqual(len(matrices), 2)
        native, split = (json.loads(matrix) for matrix in matrices)
        for targets, expected in (
            (native, {("ubuntu-latest", "full"), ("macOS-15", "full")}),
            (split, {("ubuntu-latest", "standard"), ("ubuntu-latest", "acceptance"),
                     ("macOS-15", "full")}),
        ):
            self.assertEqual({(row["os"], row["lane"]) for row in targets}, expected)
            self.assertEqual(len(targets), len(expected))


class Coverage(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.standard = self.root / "coverage-input-standard"
        self.acceptance = self.root / "coverage-input-acceptance"
        classes = self.standard / "classes"
        classes.mkdir(parents=True)
        (classes / "Example.class").write_bytes(b"bytecode")
        report = self.standard / "reports" / ci.CORE / "target/site/jacoco/jacoco.xml"
        report.parent.mkdir(parents=True)
        report.write_text("<report/>")
        self.identity = {"source": "commit", "java": "jdk", "classes": ci.class_manifest(classes)}
        for folder in (self.standard, self.acceptance):
            folder.mkdir(exist_ok=True)
            ci.write_json(folder / "identity.json", self.identity)
            (folder / "jacoco.exec").write_bytes(b"execution data")

    def assert_rejected(self, message):
        with patch.object(ci.subprocess, "check_output", return_value="commit"), \
                patch.object(ci.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, message):
                ci.coverage_report("split", self.root, self.root / "output")
            run.assert_not_called()

    def test_wrong_source(self):
        ci.write_json(self.standard / "identity.json", {**self.identity, "source": "other"})
        self.assert_rejected("not from this checkout")

    def test_different_jdk_or_classes(self):
        ci.write_json(self.acceptance / "identity.json", {**self.identity, "java": "other"})
        self.assert_rejected("identity mismatch")

    def test_changed_class_file(self):
        (self.standard / "classes/Example.class").write_bytes(b"changed")
        self.assert_rejected("identity mismatch")

    def test_empty_acceptance_data(self):
        (self.acceptance / "jacoco.exec").write_bytes(b"")
        self.assert_rejected("Empty acceptance")


class Policy(unittest.TestCase):
    def test_native_full_fallback(self):
        self.assertEqual(ci.LANES["full"], [("reactor", ["install"])])
        self.assertEqual(ci.LANES["standard"], [("reactor", ["install", "-DskipAT=true"])])

    def test_acceptance_bootstraps_independent_runner(self):
        stages = ci.LANES["acceptance"]
        self.assertEqual(len(stages), 2)
        self.assertEqual(stages[0], ("build", ["install", "-DskipTests", "-DskipAT=true"]))
        self.assertIn("-Dtest=AcceptanceTestSuite", stages[1][1])
        self.assertIn("surefire:test", stages[1][1])
        self.assertNotIn("install", stages[1][1])


if __name__ == "__main__":
    unittest.main()
