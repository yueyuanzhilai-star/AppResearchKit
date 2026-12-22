"""P34 回归测试：零解密 TLS SNI / DNS 解析、SDK 指纹识别、章节时间戳对齐与离线报告渲染。"""
import json
import os
import re
import struct
import tempfile
import unittest
from unittest import mock

from PIL import Image

from research import html_report, telemetry


def _build_tls_client_hello(hostname):
    hb = hostname.encode("ascii")
    sni_entry = struct.pack("!BH", 0, len(hb)) + hb
    sni_list = struct.pack("!H", len(sni_entry)) + sni_entry
    ext = struct.pack("!HH", 0x0000, len(sni_list)) + sni_list
    exts = struct.pack("!H", len(ext)) + ext
    body = (
        b"\x03\x03"
        + (b"\x00" * 32)
        + b"\x00"  # session id len
        + struct.pack("!HH", 2, 0x1301)  # cipher suites
        + b"\x01\x00"  # compression
        + exts
    )
    hs = struct.pack("!B", 0x01) + len(body).to_bytes(3, "big") + body
    rec = struct.pack("!BHH", 0x16, 0x0301, len(hs)) + hs
    return rec


def _build_dns_query(hostname):
    hdr = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    q = b"".join(struct.pack("!B", len(p)) + p.encode("ascii") for p in hostname.split(".")) + b"\x00"
    return hdr + q + struct.pack("!HH", 1, 1)


def _wrap_eth_ipv4_tcp(payload):
    eth = b"\x00" * 12 + struct.pack("!H", 0x0800)
    tcp = struct.pack("!HHIIBBHHH", 51234, 443, 1, 0, (5 << 4), 0x18, 8192, 0, 0)
    total_len = 20 + len(tcp) + len(payload)
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, total_len, 1, 0, 64, 6, 0, b"\x0a\x00\x00\x01", b"\x01\x01\x01\x01")
    return eth + ip + tcp + payload


def _wrap_eth_ipv4_udp(payload, dport=53):
    eth = b"\x00" * 12 + struct.pack("!H", 0x0800)
    udp = struct.pack("!HHHH", 53000, dport, 8 + len(payload), 0)
    total_len = 20 + len(udp) + len(payload)
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, total_len, 2, 0, 64, 17, 0, b"\x0a\x00\x00\x01", b"\x08\x08\x08\x08")
    return eth + ip + udp + payload


def _build_libpcap(packets):
    # Global header: little-endian microsecond libpcap, linktype=1 (Ethernet)
    out = [struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)]
    for ts_sec, ts_usec, raw in packets:
        out.append(struct.pack("<IIII", ts_sec, ts_usec, len(raw), len(raw)))
        out.append(raw)
    return b"".join(out)


class TestP34Telemetry(unittest.TestCase):
    def test_tls_sni_and_dns_pcap_parsing_zero_decryption(self):
        rc_host = ".".join(("api", "revenuecat", "com"))
        af_host = ".".join(("gcdsdk", "appsflyersdk", "com"))
        st_host = ".".join(("api", "statsigapi", "net"))

        pkt1 = _wrap_eth_ipv4_tcp(_build_tls_client_hello(rc_host))
        pkt2 = _wrap_eth_ipv4_udp(_build_dns_query(af_host))
        pkt3 = _wrap_eth_ipv4_tcp(_build_tls_client_hello(st_host))
        pcap_bytes = _build_libpcap([
            (1700000002, 500000, pkt2),
            (1700000012, 0, pkt1),
            (1700000013, 200000, pkt3),
        ])

        events = telemetry.parse_pcap_bytes(pcap_bytes)
        self.assertEqual(len(events), 3)
        self.assertEqual(events[0]["domain"], af_host)
        self.assertEqual(events[0]["protocol"], "dns")
        self.assertEqual(events[0]["sdk"], "AppsFlyer")
        self.assertEqual(events[1]["domain"], rc_host)
        self.assertEqual(events[1]["protocol"], "tls_sni")
        self.assertEqual(events[1]["sdk"], "RevenueCat")
        self.assertEqual(events[2]["sdk"], "Statsig")
        self.assertEqual(events[2]["category"], "experiment")

    def test_align_telemetry_to_chapters_and_html_report(self):
        rc_host = ".".join(("api", "revenuecat", "com"))
        af_host = ".".join(("inapps", "appsflyersdk", "com"))
        sw_host = ".".join(("api", "superwall", "com"))

        sess = {
            "id": "s_tel_01",
            "name": "真机遥测会话",
            "frames": [
                {"idx": 1, "t": 0.0, "tEnd": 6.0, "tags": ["onboarding"], "chapterType": "onboarding", "file": "f1.png"},
                {"idx": 2, "t": 6.0, "tEnd": 18.0, "tags": ["paywall"], "chapterType": "paywall", "file": "f2.png"},
            ],
            "chapters": [
                {"id": "ch_1", "title": "启动引导", "type": "onboarding", "frameIdxs": [1]},
                {"id": "ch_2", "title": "前置付费墙", "type": "paywall", "frameIdxs": [2]},
            ],
        }
        events = [
            {"ts": 1002.0, "domain": af_host, "protocol": "dns"},
            {"ts": 1009.5, "domain": rc_host, "protocol": "tls_sni"},
            {"ts": 1011.0, "domain": sw_host, "protocol": "tls_sni"},
        ]
        summary = telemetry.align_telemetry_to_chapters(events, sess, session_start_ts=1000.0)
        self.assertTrue(summary["zeroDecryption"])
        self.assertEqual(summary["sdkCount"], 3)

        by_ch = {c["chapterId"]: c for c in summary["byChapter"]}
        self.assertIn("AppsFlyer", by_ch["ch_1"]["sdks"])
        self.assertIn("RevenueCat", by_ch["ch_2"]["sdks"])
        self.assertIn("Superwall", by_ch["ch_2"]["sdks"])

        # 验证离线 HTML 报告内嵌 telemetry 载荷并渲染 SDK 区域
        with tempfile.TemporaryDirectory() as td:
            p1 = os.path.join(td, "f1.png")
            p2 = os.path.join(td, "f2.png")
            Image.new("RGB", (300, 600), (245, 245, 245)).save(p1)
            Image.new("RGB", (300, 600), (20, 20, 40)).save(p2)
            sess["telemetrySummary"] = summary
            html_bytes, _ = html_report.build_session_html_report(
                app={"name": "TestApp", "bundleId": "com.demo.tel"},
                sess=sess,
                frames=sess["frames"],
                image_path_resolver=lambda f: os.path.join(td, f["file"]),
            )
            html_txt = html_bytes.decode("utf-8")
            self.assertIn("telemetry-box", html_txt)
            m = re.search(r'<script id="app-research-session-dump" type="application/json">(.*?)</script>', html_txt)
            self.assertIsNotNone(m)
            dump = json.loads(m.group(1))
            self.assertEqual(dump["telemetry"]["sdkCount"], 3)

    def test_collector_degrades_gracefully_without_pymobiledevice3(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("shutil.which", return_value=None):
                col = telemetry.TelemetryCollector(udid="dummy", out_dir=td, enabled=True)
                self.assertFalse(col.start())
                self.assertEqual(col.status, "unavailable")
                self.assertIsNone(col.stop_and_summarize({}))

    def test_syslog_fallback_extraction(self):
        fb_host = ".".join(("app-measurement", "com"))
        lines = [
            "Dec 20 12:00:01 iPhone MyApp[123]: Connecting to %s port 443" % fb_host,
            "Dec 20 12:00:02 iPhone MyApp[123]: benign local message without sdk",
        ]
        evs = telemetry.extract_domains_from_syslog(lines, base_ts=100.0)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["sdk"], "Firebase / GA4")
        self.assertEqual(evs[0]["protocol"], "syslog")


if __name__ == "__main__":
    unittest.main()
