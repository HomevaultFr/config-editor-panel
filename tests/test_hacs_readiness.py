from __future__ import annotations

import unittest

from scripts.check_hacs_readiness import collect_findings


class HacsReadinessTest(unittest.TestCase):
    def test_current_repository_has_no_local_hacs_readiness_failures(self) -> None:
        findings = collect_findings()

        failures = [finding for finding in findings if finding.status == "FAIL"]

        self.assertEqual([], failures)

    def test_private_repository_remote_checks_remain_explicit(self) -> None:
        findings = collect_findings()

        remote_checks = {finding.check for finding in findings if finding.status == "REMOTE"}

        self.assertIn("public GitHub repository", remote_checks)
        self.assertIn("full GitHub release page", remote_checks)
        self.assertIn("HACS default repository PR", remote_checks)


if __name__ == "__main__":
    unittest.main()
