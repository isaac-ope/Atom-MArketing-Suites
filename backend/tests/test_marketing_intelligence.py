import unittest
from types import SimpleNamespace
from app.services.marketing_intelligence import evaluate, deterministic_reply, context_summary


def campaign(**kwargs):
    data = dict(id="c1", name="Test", status="active", platform="google",
                budget_currency="USD", impressions=10000, clicks=500,
                conversions=50, spend=1000, revenue=2000)
    data.update(kwargs)
    return SimpleNamespace(**data)


class TestCampaignIntelligence(unittest.TestCase):
    def test_metrics_and_targets(self):
        report = evaluate([campaign()], target_roas=3, target_cpa=10, currency="USD")
        metrics = report["campaigns"][0]
        self.assertEqual((metrics["roas"], metrics["cpa"], metrics["ctr_pct"], metrics["cpc"], metrics["conversion_rate_pct"]), (2, 20, 5, 2, 10))
        self.assertEqual({f["kind"] for f in report["findings"]}, {"roas_below_target", "cpa_above_target"})
        self.assertIsNone(metrics["measurement_period"])
        self.assertTrue(all(f["action"] == "manual_review" for f in report["findings"]))

    def test_no_targets_no_invented_findings(self):
        self.assertEqual(evaluate([campaign()])["findings"], [])

    def test_no_currency_mixing(self):
        self.assertEqual(evaluate([campaign(budget_currency="NGN")], target_cpa=10, currency="USD")["findings"], [])

    def test_zero_denominator(self):
        report = evaluate([campaign(spend=0, conversions=0, clicks=0, impressions=0)])
        for key in ("roas", "cpa", "ctr_pct", "cpc", "conversion_rate_pct"):
            self.assertIsNone(report["campaigns"][0][key])

    def test_zero_recorded_conversions(self):
        self.assertEqual(evaluate([campaign(conversions=0)])["findings"][0]["kind"], "zero_recorded_conversions")

    def test_invalid_metrics(self):
        report = evaluate([campaign(spend=float("nan"), revenue=-3)])
        self.assertIsNone(report["campaigns"][0]["spend"])
        self.assertIsNone(report["campaigns"][0]["revenue"])
        self.assertEqual(report["findings"][0]["kind"], "invalid_metrics")

    def test_inconsistent_counters(self):
        self.assertEqual(evaluate([campaign(impressions=10, clicks=500)])["findings"][0]["kind"], "inconsistent_counters")

    def test_paused_and_low_sample_campaigns(self):
        self.assertEqual(evaluate([campaign(status="paused"), campaign(conversions=2)], target_roas=5)["findings"], [])

    def test_explicit_source_and_empty_data(self):
        report = evaluate([], source="demo")
        self.assertEqual(report["source"], "demo")
        self.assertIn("No stored campaigns", deterministic_reply(report))

    def test_bounded_context(self):
        context = context_summary(evaluate([campaign(id=str(i)) for i in range(55)]))
        self.assertEqual(context["campaign_count"], 55)
        self.assertEqual(context["omitted_campaigns"], 5)
        self.assertEqual(len(context["included_campaigns"]), 50)

    def test_grounded_reply(self):
        text = deterministic_reply(evaluate([campaign()], source="demo"))
        self.assertIn("ROAS 2.00x", text)
        self.assertIn("CPA USD 20.00", text)
        self.assertIn("Source: demo", text)
        self.assertIn("No advertising actions were executed", text)
