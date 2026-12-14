import unittest
from app.services.measurement import BudgetRequest, ExperimentInput, optimize_budget, experiment


def scenario():
    def points(values):
        return [{"spend_minor":i*100,"expected_incremental_value_minor":v,
                 "lower_incremental_value_minor":v*0.8} for i,v in enumerate(values)]
    return dict(currency="USD",total_budget_minor=400,quantum_minor=100,
                evidence_reference="test-calibration",method="meridian_export",
                confidence_level=.95,horizon_days=30,channels=[
                    {"channel":"A","baseline_spend_minor":200,"min_spend_minor":100,"max_spend_minor":300,"points":points([0,300,500,550])},
                    {"channel":"B","baseline_spend_minor":200,"min_spend_minor":100,"max_spend_minor":300,"points":points([0,100,170,200])},
                ])


class MeasurementTests(unittest.TestCase):
    def test_exact_allocation(self):
        result=optimize_budget(BudgetRequest.model_validate(scenario()))
        self.assertEqual(sum(r["proposed_spend_minor"] for r in result["allocations"]),400)
        self.assertEqual([r["proposed_spend_minor"] for r in result["allocations"]],[200,200])
        self.assertGreaterEqual(result["proposed"]["lower_scenario_value_minor"],result["baseline"]["lower_scenario_value_minor"])

    def test_extrapolation_rejected(self):
        p=scenario();p["channels"][0]["max_spend_minor"]=500
        with self.assertRaises(ValueError):
            BudgetRequest.model_validate(p)

    def test_reallocation_and_bound(self):
        p=scenario()
        p["channels"][0]["points"][3]["expected_incremental_value_minor"]=900
        p["channels"][0]["points"][3]["lower_incremental_value_minor"]=720
        r=optimize_budget(BudgetRequest.model_validate(p))
        self.assertEqual([x["proposed_spend_minor"] for x in r["allocations"]],[300,100])

    def test_experiment_abstains_without_design(self):
        body=dict(reference="test",randomized=False,fixed_horizon_complete=True,single_prespecified_outcome=True,
                  control={"visitors":1000,"conversions":100},treatment={"visitors":1000,"conversions":200})
        self.assertEqual(experiment(ExperimentInput.model_validate(body))["status"],"not_eligible_for_confirmatory_inference")
        body["randomized"]=True
        self.assertEqual(experiment(ExperimentInput.model_validate(body))["status"],"positive_difference")
