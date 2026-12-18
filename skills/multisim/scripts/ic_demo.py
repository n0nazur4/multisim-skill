"""Independent native test drawings for the advanced package API."""

import argparse
from pathlib import Path

from native import Drawing, ASC
from quality import require, score


def page(w, h):
    d = Drawing()
    prefs = {
        "Grid ON": 0,
        "Show Node Names": 0,
        "Sheet Width": 9 * w,
        "Sheet Height": 9 * h,
        "Sheet Width In Inch": 9 * w / 96,
        "Sheet Height In Inch": 9 * h / 96,
        "Sheet Size": "Custom",
    }
    for el in d.diagram.find("CircPrefs/CIITCircuitPrefs/Settings"):
        key = el.get("Key")[4:]
        if key in prefs:
            el[0].set("Value", ASC + str(prefs[key]))
    d.diagram.set("PrintFitOnePage", "1")
    return d


def supply(d, x, y, kind="VDD"):
    d.part(kind, kind, {kind: kind.lower()}, (x, y), {1: (5, "5")}, label=(3, -4))


def ground(d, x, y):
    d.part("G", "0", {"1": "0"}, (x, y))


def followers(kind):
    d = page(122, 90)
    for i, section in enumerate("ABCD"):
        x, y = 27 + 58 * (i % 2), 22 + 42 * (i // 2)
        vin, out = "in" + section.lower(), "out" + section.lower()
        d.part(
            kind,
            "U1" + section,
            {"IN+": vin, "IN-": out, "OUT": out, "VS+": "vdd", "VS-": "0"},
            (x, y),
        )
        supply(d, x, y - 10)
        d.wire("vdd", [(x, y - 10), (x, y - 5)])
        ground(d, x, y + 8)
        d.wire("0", [(x, y + 5), (x, y + 8)])
        level = 0.5 * (i + 1)
        d.part(
            "V",
            f"V{i + 1}",
            {"1": vin, "2": "0"},
            (x - 17, y + 2),
            {1: (level, f"{level:g}")},
            label=(3, 0),
        )
        ground(d, x - 17, y + 9)
        d.wire("0", [(x - 17, y + 6), (x - 17, y + 9)])
        d.wire(vin, [(x - 17, y + 2), (x - 17, y - 2), (x - 4, y - 2)])
        d.part(
            "R",
            f"R{i + 1}",
            {"1": out, "2": "0"},
            (x + 20, y + 11),
            {1: (10000, "10k")},
            rotation=1,
            label=(2, 0),
        )
        ground(d, x + 20, y + 19)
        d.wire("0", [(x + 20, y + 16), (x + 20, y + 19)])
        d.wire(out, [(x + 6, y), (x + 10, y), (x + 10, y + 8)])
        d.wire(out, [(x + 10, y + 8), (x + 20, y + 8), (x + 20, y + 11)])
        d.wire(
            out,
            [
                (x - 4, y + 2),
                (x - 7, y + 2),
                (x - 7, y + 13),
                (x + 10, y + 13),
                (x + 10, y + 8),
            ],
        )
        d.probe(out, (x + 17, y + 8))
    return d


def latch():
    """Asynchronous set on the first half, reset on the second. No clock test."""
    d = page(84, 58)
    d.part(
        "74LS74D",
        "U1",
        {
            "1D": "0",
            "1CLK": "0",
            "~1PR": "0",
            "~1CLR": "vcc",
            "1Q": "qa",
            "~1Q": None,
            "2D": "0",
            "2CLK": "0",
            "~2PR": "vcc",
            "~2CLR": "0",
            "2Q": "qb",
            "~2Q": None,
            "VCC": "vcc",
            "GND": "0",
        },
        (42, 27),
    )
    supply(d, 29, 14, "VCC")
    d.wire("vcc", [(36, 24), (29, 24), (29, 14)])
    supply(d, 51, 14, "VCC")
    d.wire("vcc", [(48, 24), (51, 24), (51, 14)])
    ground(d, 36, 38)
    d.wire("0", [(36, 30), (36, 38)])
    for y in (25, 26, 27):
        d.wire("0", [(36, y), (32, y)])
        d.wire("0", [(48, y), (54, y)])
        if y < 27:
            for x in (32, 54):
                d.wire("0", [(x, y), (x, y + 1)])
    ground(d, 18, 19)
    d.wire("0", [(32, 25), (24, 25), (24, 19), (18, 19)])
    ground(d, 62, 21)
    d.wire("0", [(54, 25), (54, 19), (62, 19), (62, 21)])
    supply(d, 69, 17, "VCC")
    # Keep the supply line separate from the grounded logic inputs.
    d.wire("vcc", [(48, 28), (69, 28), (69, 17)])
    for x, pin_x, y, out in [(23, 36, 28, "qa"), (54, 48, 29, "qb")]:
        d.part(
            "R",
            "R1" if out == "qa" else "R2",
            {"1": out, "2": "0"},
            (x, 35),
            {1: (10000, "10k")},
            rotation=1,
            label=(2, 0),
        )
        d.wire(out, [(pin_x, y), (x, y), (x, 35)])
        ground(d, x, 44)
        d.wire("0", [(x, 40), (x, 44)])
        d.probe(out, (x, 34))
    return d


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="构建独立的多单元器件测试图")
    parser.add_argument("model", choices=["LM324AJ", "LM324AD", "74LS74D"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix.lower() != ".ms14":
        parser.error("请使用未占用的 .ms14 文件名")
    drawing = latch() if args.model == "74LS74D" else followers(args.model)
    require(score(drawing.root))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    drawing.save(args.output)
