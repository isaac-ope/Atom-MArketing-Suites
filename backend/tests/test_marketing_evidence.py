import unittest
from datetime import date, timedelta
from pydantic import ValidationError
from app.services.evidence import DatasetInput, AuditTargets, diagnostics, fingerprint
from app.services.provider_data import encrypt, decrypt, ProviderError
from app.core.config import settings
from cryptography.fernet import Fernet


def sample():
    first = date.today() - timedelta(days=15)
    rows = [{"day": (first + timedelta(days=i)).isoformat(), "campaign_id": "100",
             "campaign_name": "Search", "impressions": 100, "clicks": 10,
             "spend": 10, "conversions": 4, "conversion_value": 15} for i in range(10)]
    return dict(provider="google_ads", account_id="123", currency="USD", attribution="reported",
                start_date=first.isoformat(), end_date=(first+timedelta(days=9)).isoformat(), rows=rows,
                declared_totals={"impressions":1000, "clicks":100, "spend":100, "conversions":40,
                                 "conversion_value":150})


class EvidenceTests(unittest.TestCase):
    def test_determinism_and_reconciliation(self):
        p = sample()
        data = DatasetInput.model_validate(p)
        p["rows"].reverse()
        self.assertEqual(fingerprint(data, "user_import"), fingerprint(DatasetInput.model_validate(p), "user_import"))
        self.assertNotEqual(fingerprint(data, "provider_api"), fingerprint(data, "user_import"))
        r = diagnostics(data, AuditTargets(target_roas=2), source="user_import")
        self.assertEqual(r["reconciliation"], "declared_totals_matched")
        self.assertEqual(r["coverage"]["fraction"], 1)
        self.assertEqual(r["findings"][0]["state"], "fail")
        self.assertEqual(r["findings"][0]["evidence"]["metrics"]["roas"], 1.5)

    def test_duplicate_and_total_mismatch_rejected(self):
        p = sample()
        p["rows"].append(p["rows"][0])
        with self.assertRaises(ValidationError):
            DatasetInput.model_validate(p)
        p = sample()
        p["declared_totals"]["spend"] = 50
        with self.assertRaises(ValidationError):
            DatasetInput.model_validate(p)

    def test_missing_conversion_and_incomplete_days_abstain(self):
        p = sample()
        p["declared_totals"] = None
        p["rows"][0]["conversion_value"] = None
        data = DatasetInput.model_validate(p)
        r = diagnostics(data, AuditTargets(target_roas=2), source="user_import")
        self.assertEqual(r["findings"][0]["state"], "unknown")
        self.assertIsNone(r["totals"]["conversion_value"])
        r = diagnostics(data, AuditTargets(minimum_observed_days=15, target_roas=2), source="user_import")
        self.assertEqual(r["coverage"]["fraction"], 0)

    def test_currency_mismatch_and_nonfinite(self):
        with self.assertRaises(ValueError):
            diagnostics(DatasetInput.model_validate(sample()), AuditTargets(target_cpa=10,currency="NGN"), source="user_import")
        p = sample()
        p["rows"][0]["spend"] = float("nan")
        with self.assertRaises(ValidationError):
            DatasetInput.model_validate(p)

    def test_encryption_fail_closed(self):
        old = settings.marketing_vault_key
        try:
            settings.marketing_vault_key = Fernet.generate_key().decode()
            encrypted = encrypt({"access_token":"secret-test-value"})
            self.assertNotIn("secret-test-value", encrypted)
            self.assertEqual(decrypt(encrypted)["access_token"], "secret-test-value")
            settings.marketing_vault_key = Fernet.generate_key().decode()
            with self.assertRaises(ProviderError):
                decrypt(encrypted)
        finally:
            settings.marketing_vault_key = old
