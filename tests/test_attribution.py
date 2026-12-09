from __future__ import annotations

import contextlib
import io
import unittest
from unittest import mock

import pipeline
from oa_client import OAClient, format_trust


class AttributionTests(unittest.TestCase):
    def test_mock_skill_has_no_accountant_signoff(self) -> None:
        oa = OAClient(token=None)
        self.assertFalse(oa.live)
        skill = oa.get_skill("us-contractor-payments")
        self.assertIsNone(skill.get("verifier"))
        self.assertEqual(skill["approval"]["status"], "sample_fixture")
        self.assertIsNone(skill["approval"]["accountant"])

    def test_mock_pipeline_output_marks_fixture_and_never_signed_off(self) -> None:
        buf = io.StringIO()
        with mock.patch.object(pipeline, "OAClient", return_value=OAClient(token=None)):
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["pipeline.py"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("unverified sample rules", out.lower())
        self.assertNotIn("signed off by", out.lower())
        self.assertNotIn("approved by", out.lower())

    def test_live_approved_prints_accountant(self) -> None:
        skill = {
            "tier": 1,
            "approval": {
                "status": "approved",
                "label": "Accountant-approved",
                "accountant": {"name": "Jane Doe, CPA"},
            },
        }
        self.assertEqual(format_trust(skill, live=True), "tier 1, provider reports skill approved by Jane Doe, CPA")

    def test_live_not_yet_approved_never_prints_accountant(self) -> None:
        skill = {
            "tier": 1,
            "verifier": "Legacy Name",
            "approval": {
                "status": "not_yet_approved",
                "label": "Not yet approved",
                "accountant": None,
            },
        }
        trust = format_trust(skill, live=True)
        self.assertEqual(trust, "tier 1, no named skill approval reported")
        self.assertNotIn("approved by", trust.lower())
        self.assertNotIn("signed off by", trust.lower())

    def test_live_approved_without_name_omits_attribution(self) -> None:
        skill = {"tier": 1, "approval": {"status": "approved", "accountant": {"name": "  "}}}
        trust = format_trust(skill, live=True)
        self.assertEqual(trust, "tier 1, no named skill approval reported")
        self.assertNotIn("approved by", trust.lower())

    def test_live_missing_or_malformed_approval_never_prints_approved(self) -> None:
        for payload in (
            {"tier": 1, "verifier": "Legacy Lead"},
            {"tier": 1, "verifier": "Legacy Lead", "approval": None},
            {"tier": 1, "verifier": "Legacy Lead", "approval": "approved"},
            {"tier": 1, "approval": {"status": "approved", "accountant": "Jane Doe, CPA"}},
        ):
            with self.subTest(payload=payload):
                trust = format_trust(payload, live=True)
                self.assertEqual(trust, "tier 1, no named skill approval reported")
                self.assertNotIn("approved by", trust.lower())
                self.assertNotIn("signed off by", trust.lower())

    def test_live_pipeline_reports_only_named_skill_approval(self) -> None:
        sample = OAClient(token=None)
        plan = sample.start("example", "US")
        skill = sample.get_skill(plan["skills_to_load"][0])
        skill["verifier"] = "Legacy Lead"
        for approval, expected in (
            ({"status": "approved", "accountant": {"name": "  Example\nReviewer "}},
             "provider reports skill approved by Example\\nReviewer"),
            ({"status": "not_yet_approved"}, "no named skill approval reported"),
            (None, "no named skill approval reported"),
        ):
            with self.subTest(approval=approval):
                response = {**skill, "approval": approval}
                client = OAClient(token="fixture")
                out = io.StringIO()
                with (
                    mock.patch.object(client, "_call", side_effect=[plan, response]),
                    mock.patch.object(pipeline, "OAClient", return_value=client),
                    contextlib.redirect_stdout(out),
                ):
                    self.assertEqual(pipeline.main(["pipeline.py", "--live"]), 0)
                self.assertIn(expected, out.getvalue())
                self.assertNotIn("Legacy Lead", out.getvalue())
                self.assertNotIn("unverified sample rules", out.getvalue())

    def test_absent_skill_and_untrusted_tier_cannot_claim_approval(self) -> None:
        self.assertEqual(format_trust({}, live=True), "no skill returned")
        self.assertEqual(format_trust({"tier": "approved by Example"}, live=True),
                         "no named skill approval reported")

    def test_mock_mode_never_prints_approval_even_with_approved_payload(self) -> None:
        skill = {
            "tier": 1,
            "verifier": "Jane Doe, CPA",
            "approval": {"status": "approved", "accountant": {"name": "Jane Doe, CPA"}},
        }
        trust = format_trust(skill, live=False)
        self.assertEqual(trust, "unverified sample rules")
        self.assertNotIn("approved by", trust.lower())
        self.assertNotIn("signed off by", trust.lower())


if __name__ == "__main__":
    unittest.main()
