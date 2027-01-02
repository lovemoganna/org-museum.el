"""Integration tests for executable Org previews."""
from importlib.util import find_spec
from pathlib import Path
from shutil import which
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import rule_lab
import rule_preview


@unittest.skipUnless(find_spec("duckdb") and which("node"), "requires DuckDB and Node")
class Previews(unittest.TestCase):
    def test_bound_samples(self):
        for key, section, expected in [
            ("m07", "- 拿这组数据测试：10:00/+20; 10:59/+30；窗口10至11点。\n- 应得到：50。", "命中"),
            ("m08", "- 按什么规则计算：每笔提现匹配最近严格更早同账户同币种充值；时间差≤30分钟。\n"
                    "- 拿这组数据测试：D1/A/USDT/10:00; W1/10:31; W2/10:20。\n- 应得到：W1不命中；W2命中。", "未命中"),
            ("m10", "", "命中"), ("m11", "", "命中"), ("withdrawal", "", "命中")]:
            with self.subTest(key=key):
                rule = rule_lab.bind_example(rule_lab.load(key), section)
                preview = rule_preview.preview(rule)
                for fragment in ("1. 当前输入 → " + expected, "→ 未知", "命中条件", "SELECT id,", *rule_lab.views(rule)[:2]):
                    self.assertIn(fragment, preview)

    def test_stale_artwork_prevents_preview(self):
        with patch.object(rule_lab, "artwork", side_effect=ValueError("图形已过期")):
            with self.assertRaisesRegex(ValueError, "图形已过期"):
                rule_preview.preview(rule_lab.load("withdrawal"))

    def test_wrong_nonroot_node_is_rejected(self):
        # Corrupt a single nonroot trace, leaving the SQL and final decision intact.
        with patch.object(rule_preview, "_NODE", rule_preview._NODE.replace(
                "return trace.get(n.id);", "return n.id === 'amount' ? null : trace.get(n.id);")):
            with self.assertRaisesRegex(ValueError, "节点结果不一致"):
                rule_preview.preview(rule_lab.load("m10"))
