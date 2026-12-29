"""P42 回归测试：零解密 SNI/DNS 遥测与 PrivacyInfo.xcprivacy 追踪域名核验及 XML 生成。"""
import plistlib
import unittest

from research import html_report, mcp_server, telemetry


class TestP42PrivacyManifestAudit(unittest.TestCase):
    def test_01_reconcile_manifest_catches_undeclared_trackers_and_ai_consent(self):
        tel_summary = {
            "detectedSdks": [
                {"sdk": "AppsFlyer", "category": "attribution", "hosts": ["inapps.appsflyer.com"]},
                {"sdk": "Meta Ads", "category": "ads", "hosts": ["graph.facebook.com"]},
                {"sdk": "OpenAI", "category": "ai_backend", "hosts": ["api.openai.com"]},
                {"sdk": "RevenueCat", "category": "monetization", "hosts": ["api.revenuecat.com"]},
            ],
            "aiBackends": [{"sdk": "OpenAI", "firstT": 2.4}],
        }
        incomplete_manifest = plistlib.dumps({
            "NSPrivacyTracking": False,
            "NSPrivacyTrackingDomains": ["inapps.appsflyer.com"],
            "NSPrivacyCollectedDataTypes": [],
            "NSPrivacyAccessedAPITypes": [],
        }).decode("utf-8")

        res = telemetry.audit_privacy_manifest_alignment(tel_summary, manifest_xml=incomplete_manifest)
        self.assertTrue(res["manifestProvided"])
        self.assertEqual(res["status"], "fail")
        self.assertTrue(res["trackingFlagMismatch"])
        self.assertEqual(res["undeclaredTrackingDomains"], ["graph.facebook.com"])
        self.assertIn("NSPrivacyCollectedDataTypeAdvertisingData", res["missingDataTypes"])
        self.assertEqual(res["aiConsentReminder"], ["OpenAI"])

    def test_02_generate_valid_xcprivacy_xml_and_html_embedding(self):
        tel_summary = {
            "detectedSdks": [
                {"sdk": "AppsFlyer", "category": "attribution", "hosts": ["inapps.appsflyer.com"]},
                {"sdk": "Anthropic Claude", "category": "ai_backend", "hosts": ["api.anthropic.com"]},
            ],
            "aiBackends": [{"sdk": "Anthropic Claude", "firstT": 1.8}],
        }
        audit = telemetry.audit_privacy_manifest_alignment(tel_summary)
        xml_str = telemetry.render_privacy_manifest_xml(audit)
        parsed = plistlib.loads(xml_str.encode("utf-8"))
        self.assertTrue(parsed["NSPrivacyTracking"])
        self.assertEqual(parsed["NSPrivacyTrackingDomains"], ["inapps.appsflyer.com"])
        self.assertGreaterEqual(len(parsed["NSPrivacyCollectedDataTypes"]), 2)

        # 用刚生成的 manifest 反向核验，未声明追踪域名应归零
        recheck = telemetry.audit_privacy_manifest_alignment(tel_summary, manifest_xml=xml_str)
        self.assertEqual(recheck["undeclaredTrackingDomains"], [])
        self.assertFalse(recheck["trackingFlagMismatch"])

        app = {"name": "DemoPrivacy", "bundleId": "com.example.demoprivacy", "category": "Utilities"}
        sess = {
            "id": "20261223-003000",
            "deviceName": "Test iPhone",
            "deviceKind": "physical",
            "telemetrySummary": tel_summary,
            "frames": [{"idx": 1, "t": 0.0, "chapterType": "home"}],
        }
        html_bytes, _stats = html_report.build_session_html_report(app, sess, sess["frames"], lambda _f: "")
        html_str = html_bytes.decode("utf-8")
        self.assertIn("PrivacyInfo.xcprivacy 追踪域名核验", html_str)
        self.assertIn("inapps.appsflyer.com", html_str)

    def test_03_mcp_invariants_preserved(self):
        self.assertEqual(len(mcp_server._TOOL_DEFS), 29)
        self.assertEqual([t["name"] for t in mcp_server._TOOL_DEFS if str(t.get("name", "")).startswith("delete_")], [])


if __name__ == "__main__":
    unittest.main()
