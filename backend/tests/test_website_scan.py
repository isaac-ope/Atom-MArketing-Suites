import unittest
from unittest.mock import patch
from app.services.website_scan import target,public_address,ScanRejected,inspect_html,scan_public


class WebsiteTests(unittest.TestCase):
    def test_url_restrictions(self):
        for url in ["file:///etc/passwd","https://a:b@example.com","http://example.com:8080","http://[fe80::1%25eth0]"]:
            with self.subTest(url=url), self.assertRaises(ScanRejected):
                target(url)

    @patch("app.services.website_scan.socket.getaddrinfo")
    def test_private_and_mixed_dns_rejected(self,dns):
        for ip in ["127.0.0.1","10.0.0.1","169.254.169.254","::1","::ffff:127.0.0.1","100.64.0.1"]:
            dns.return_value=[(0,0,0,"",("8.8.8.8",443)),(0,0,0,"",(ip,443))]
            with self.subTest(ip=ip),self.assertRaises(ScanRejected):
                public_address("example.com",443)

    @patch("app.services.website_scan.socket.getaddrinfo")
    def test_public_address_pinned(self,dns):
        dns.return_value=[(0,0,0,"",("8.8.8.8",443))]
        self.assertEqual(public_address("example.com",443),"8.8.8.8")

    def test_parser_and_unknowns(self):
        checks=inspect_html('<html><title>Title</title><meta content="desc" name="description"><h1>Hi</h1><meta name="robots" content="noindex"></html>')
        self.assertEqual({c["key"]:c["state"] for c in checks},{"title":"pass","description":"pass","h1":"pass","canonical":"fail","robots_noindex":"fail"})
        with patch("app.services.website_scan.fetch",return_value=("https://example.com",200,55,"<title>A</title>")):
            result=scan_public("example.com")
        self.assertIsNone(result["overall_score"])
        self.assertIsNone(result["revenue_at_risk_monthly"])
        self.assertEqual(next(c for c in result["checks"] if c["key"]=="ai_visibility")["state"],"unknown")
