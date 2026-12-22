"""P33 回归测试：
1. 离线单文件交互式 HTML 报告内容哈希去重（相同帧共享单一 WebP imagePool 节点）；
2. Finalize Dump 压实（剥离冗余 ocrBoxes，嵌入机器可读 JSON 块与 SOSA 2026 商业化对标卡）；
3. WebP 压缩显著降低单文件体积，且完整保留点击热区坐标与离线零外链结构。
"""
import json
import os
import re
import tempfile
import unittest

from PIL import Image, ImageDraw

from research import html_report


def _make_sample_png(path, color=(26, 115, 232), stripe_color=(255, 255, 255)):
    im = Image.new("RGB", (1179, 2556), color)
    draw = ImageDraw.Draw(im)
    for y in range(100, 2400, 120):
        draw.rectangle((80, y, 1099, y + 50), fill=stripe_color)
    im.save(path, format="PNG")


class TestP33HtmlReportExport(unittest.TestCase):
    def test_01_content_hash_dedup_and_webp_compression(self):
        with tempfile.TemporaryDirectory() as tmp:
            p1 = os.path.join(tmp, "0001.png")
            p2 = os.path.join(tmp, "0002.png")
            p3 = os.path.join(tmp, "0003.png")
            _make_sample_png(p1, (26, 115, 232))
            _make_sample_png(p2, (26, 115, 232))  # 与 p1 完全一致，应命中内容哈希去重
            _make_sample_png(p3, (24, 128, 56))

            app = {"name": "DemoApp", "bundleId": "com.example.demoapp", "category": "Photo"}
            sess = {
                "id": "20261220-001",
                "name": "首次冷启动拆解",
                "deviceName": "Test iPhone",
                "deviceKind": "physical",
                "stopReason": "explore_completed",
                "utgSummary": {"nodes": 6, "edges": 8, "ineffectiveCount": 1},
                "chapters": [
                    {"id": "ch1", "title": "新手引导", "type": "onboarding", "frameIdxs": [1, 2]},
                    {"id": "ch2", "title": "付费墙", "type": "paywall", "frameIdxs": [3]},
                ],
                "autoActions": [
                    {"step": 1, "frameIdx": 1, "action": "auto_click", "label": "继续", "x": 0.5, "y": 0.85, "t": 2.1},
                ],
            }
            frames = [
                {
                    "idx": 1, "file": p1, "t": 0.0, "tEnd": 2.1, "tags": ["onboarding"],
                    "ocrText": "欢迎使用 DemoApp",
                    "ocrBoxes": [{"t": "冗余框", "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.05}] * 50,
                    "nextAction": {"type": "auto_click", "label": "继续", "x": 0.5, "y": 0.85, "t": 2.1},
                },
                {
                    "idx": 2, "file": p2, "t": 2.1, "tEnd": 4.0, "tags": ["onboarding"],
                    "ocrText": "欢迎使用 DemoApp",
                    "nextAction": {"type": "auto_click", "label": "跳过", "x": 0.92, "y": 0.11, "t": 4.0},
                },
                {
                    "idx": 3, "file": p3, "t": 4.0, "tEnd": 7.5, "tags": ["paywall"],
                    "ocrText": "解锁无限年度翻页书 免费试用 3 天",
                },
            ]

            html_bytes, stats = html_report.build_session_html_report(
                app=app,
                sess=sess,
                frames=frames,
                image_path_resolver=lambda f: f["file"],
                max_height=900,
                quality=84,
            )

            self.assertEqual(stats["totalFrames"], 3)
            self.assertEqual(stats["uniqueImages"], 2)
            self.assertEqual(stats["dedupSavedFrames"], 1)
            self.assertLess(stats["webpBytes"], stats["rawPngBytes"])

            doc = html_bytes.decode("utf-8")
            self.assertNotIn("https://cdn.", doc)
            self.assertIn("SOSA 2026", doc)

            m = re.search(
                r'<script id="app-research-session-dump" type="application/json">(.*?)</script>',
                doc,
                re.S,
            )
            self.assertIsNotNone(m)
            dump = json.loads(m.group(1))
            self.assertEqual(dump["schemaVersion"], "app-research-report-v2")
            self.assertEqual(len(dump["imagePool"]), 2)
            self.assertNotIn("ocrBoxes", dump["frames"][0])
            self.assertEqual(dump["frames"][0]["nextAction"]["x"], 0.5)
            self.assertEqual(dump["signals"]["firstPaywallFrame"], 3)
            self.assertIn("前置硬/强付费墙", dump["signals"]["gateType"])


if __name__ == "__main__":
    unittest.main()
