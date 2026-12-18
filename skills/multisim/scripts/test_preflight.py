"""Offline regression tests for the layout and electrical preflight. No COM required."""

from pathlib import Path
import unittest
from design import Design
from quality import score
from native import LIB

EX = Path(__file__).resolve().parents[1] / "assets" / "examples"


def example(name):
    return (EX / (name + ".mai")).read_text("utf-8-sig")


class PreflightTests(unittest.TestCase):
    def test_examples(self):
        for f in EX.glob("*.mai"):
            with self.subTest(f=f.stem):
                if "LMC555CN" in example(f.stem) and not (LIB / "T.gz").exists():
                    self.skipTest("需要可选 LMC555CN")
                d = Design(example(f.stem))
                drawing = d.build()
                self.assertEqual(d.quality["status"], "review")
                self.assertEqual(d.quality["crossings"], 0)
                self.assertEqual(
                    len(list(drawing.root.iter("CVirtualConnector"))),
                    sum(map(len, d.ports.values())),
                )

    def test_negative(self):
        inv = example("inverting")
        fan = example("fanout")
        cases = [
            ("供电极性错误", inv.replace("sum vdd vss", "sum vss vdd")),
            ("并联", inv.replace(".end", "V2 vdd 0 12")),
            ("悬空节点", "V1 vin 0 5\nR1 vin bad 1k"),
            ("直流参考路径", "V1 vin 0 5\nC1 vin mid 1n\nC2 mid 0 1n"),
            ("闭合回路", "V1 in 0 1\nV2 in b 2\nV3 b 0 1"),
            ("采样不足", inv.replace("100m 1k", "100m 100k")),
            ("交叉", inv.replace(".end", ".wire sum 70 20 70 36")),
            ("器件或标注重叠", inv.replace("R1 29 31", "R1 56 29")),
            ("占位电阻", inv.replace("R1 ", "R_LINK_1 ")),
            (
                "成组使用",
                fan.replace(".port clk 89 13", "").replace(".port clk 89 43", ""),
            ),
            ("向下接", fan.replace(".wire clk 89 13 89 22 101 22", "")),
            (
                "独立的本地器件支路",
                fan.replace(".end", ".wire clk 72 34 85 34 85 22 89 22"),
            ),
            ("同页连接器需要", fan.replace(".port clk 89 43", ".port vcc 89 43")),
            ("先定义并定位", inv.replace(".end", ".rail VEE 85 17")),
        ]
        for message, source in cases:
            with self.subTest(message=message):
                if "LMC555CN" in source and not (LIB / "T.gz").exists():
                    self.skipTest("需要可选 LMC555CN")
                with self.assertRaisesRegex(ValueError, message):
                    Design(source).build()

    def test_multiunit(self):
        from ic_demo import followers
        from packages import PHYSICAL

        for kind in ("LM324AJ", "LM324AD"):
            with self.subTest(kind=kind):
                if not (LIB / (kind + ".gz")).exists():
                    self.skipTest("缺少 " + kind)
                d = followers(kind)
                self.assertEqual(score(d.root)["status"], "review")
                self.assertEqual(len(d.models), 1)
                sections = [
                    s
                    for s in d.root.iter("CIITSymbolComp")
                    if s.get("NumSections") == "4"
                ]
                self.assertEqual(len(sections), 4)
                for i, sym in enumerate(sections):
                    self.assertEqual(sym.get("IRSectionID"), str(i))
                    numbers = {
                        p.get("PinName")[4:]: int(p.get("PinNumber")[4:])
                        for p in sym.iter("CIITPinSymbolComp")
                    }
                    self.assertEqual(
                        tuple(numbers[str(i + 1) + k] for k in ("IN+", "IN-", "OUT")),
                        PHYSICAL[i],
                    )
                    self.assertEqual((numbers["VS+"], numbers["VS-"]), (4, 11))

    def test_probe_needs_clearance_above_left(self):
        if not (LIB / "T.gz").exists():
            self.skipTest("需要可选 LMC555CN")
        source = example("fanout").replace(".tap clk 69 34", ".tap clk 63 34")
        with self.assertRaisesRegex(ValueError, "探针没有足够空间"):
            Design(source).build()

    def test_ttl(self):
        from ic_demo import latch

        if not (LIB / "74LS74D.gz").exists():
            self.skipTest("需要可选 74LS74D")
        d = latch()
        self.assertEqual(score(d.root)["status"], "review")
        self.assertEqual(len(d.models), 3)
        models = {p.get("Model") for p in d.root.iter("CiPort") if p.get("Model")}
        self.assertEqual(len(models), 2)
        self.assertTrue(models.issubset(set(d.models.values())))

    def test_blocked(self):
        drawing = Design(example("inverting")).build()
        drawing.root.set("test", "ARBITRARY_SPICE_BLOCK")
        self.assertEqual(score(drawing.root)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
