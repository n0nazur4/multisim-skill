"""Conservative preflight on native wire geometry. Never edits input."""

import re
from itertools import combinations


def score(root):
    reasons = []

    def reject(msg):
        if msg not in reasons:
            reasons.append(msg)

    pages = list(root.iter("CIITDiagram"))
    if len(pages) != 1:
        reject("需逐页复核多页图")
    names = [c.get("LocalName", "")[4:].upper() for c in root.iter("CiComponent")]
    placeholders = [
        n for n in names if re.fullmatch(r"R_?(?:LINK|DUMMY|PLACEHOLDER)_?\d*", n)
    ]
    high_resistors = []
    for part in root.iter("CiComponent"):
        tag = part.get("LocalName", "")[4:].upper()
        if tag.startswith("R"):
            ohms = part.find(".//CiaParamList/doubles/Item[2]")
            if ohms is not None and float(ohms.get("Value", 0)) >= 1e12:
                high_resistors.append(tag)
    if len(high_resistors) >= 2:
        reject("存在多只 1 TΩ 及以上电阻，需排查虚设连接")
    if placeholders:
        reject("存在占位电阻 " + ", ".join(placeholders[:4]))
    block = any(
        "ARBITRARY_SPICE_BLOCK" in val.upper()
        for el in root.iter()
        for val in el.attrib.values()
    )
    if block:
        reject("存在独立 SPICE 行为块，需按实际器件重画")
    wires = bends = most = crossings = overlaps = long_runs = near_runs = strikes = 0
    for page in pages:
        dim = {
            s.get("Key")[4:]: s[0].get("Value")[4:]
            for s in page.find("CircPrefs/CIITCircuitPrefs/Settings")
            if s.get("Key") in ("&ASCSheet Width", "&ASCSheet Height")
        }
        w, h = float(dim["Sheet Width"]), float(dim["Sheet Height"])
        segs = []
        links = list(page.iter("CIITLinkComp"))
        if not links:
            reject("没有可检查的实线连接")
        labels = []
        for sym in page.iter("CIITSymbolComp", "CVirtualConnector"):
            for kind in ("CIITSymTextCompName", "CIITSymTextCompValue"):
                tag = sym.find(".//" + kind)
                if tag is None or tag.get("Hidden") == "1" or not tag.get("Output"):
                    continue
                x, y = [
                    sum(float(k.get("Transformer-M2" + i, 0)) for k in (sym, tag))
                    for i in "01"
                ]
                font = abs(float(tag.get("Font-Height", -13)))
                lines = re.sub(
                    r"_uc1[0-9a-fA-F]{4}", "x", tag.get("Output")[4:]
                ).splitlines()
                width = max((len(t.strip()) for t in lines), default=0) * font * 0.56
                x -= width * {"0": 0, "1": 0.5, "2": 1}.get(
                    tag.get("HorizontalAlign"), 0
                )
                labels.append((x, y + 1, x + width, y + font * 1.18 * len(lines)))
        for link in links:
            a, b, c, d, tx, ty = [
                float(
                    link.get("Transformer-M" + key, "1" if key in ("00", "11") else "0")
                )
                for key in ("00", "01", "10", "11", "20", "21")
            ]
            pts = []
            for point in link.find("Points"):
                x, y = float(point.get("X")), float(point.get("Y"))
                pts.append((round(x * a + y * c + tx, 3), round(x * b + y * d + ty, 3)))
            wires += 1
            if len(pts) < 2:
                reject("存在无端点的导线")
                continue
            turns = len(pts) - 2
            bends += turns
            most = max(most, turns)
            if turns > 3:
                reject("单段连线超过三次拐弯")
            travel = 0
            for (x, y), (u, v) in zip(pts, pts[1:]):
                if (x == u) == (y == v):
                    reject("存在斜线或零长度走线")
                    continue
                if not (
                    0 <= min(x, u)
                    and max(x, u) <= w
                    and 0 <= min(y, v)
                    and max(y, v) <= h
                ):
                    reject("导线超出图框")
                travel += abs(x - u) + abs(y - v)
                if (
                    abs(x - u) > 0.64 * w
                    or abs(y - v) > 0.64 * h
                    or max(abs(x - u), abs(y - v)) > 54 * 9
                ):
                    long_runs += 1
                left, right = sorted((x, u))
                top, bottom = sorted((y, v))
                for label_left, label_top, label_right, label_bottom in labels:
                    if (
                        right > label_left
                        and left < label_right
                        and bottom > label_top
                        and top < label_bottom
                    ):
                        strikes += 1
                segs.append((x == u, left, top, right, bottom, link.get("Node")))
            direct = abs(pts[-1][0] - pts[0][0]) + abs(pts[-1][1] - pts[0][1])
            if travel - direct > 18 * 9 and travel > 1.75 * direct:
                reject("导线明显迂回")
        if len(segs) > 3000:
            reject("图纸过密，需分模块复核")
            continue
        for a, b in combinations(segs, 2):
            if a[0] != b[0]:
                v, horiz = (a, b) if a[0] else (b, a)
                if (horiz[1] < v[1] < horiz[3] and v[2] < horiz[2] < v[4]) or (
                    v[5] != horiz[5]
                    and horiz[1] <= v[1] <= horiz[3]
                    and v[2] <= horiz[2] <= v[4]
                ):
                    crossings += 1
            else:
                i, j = (2, 1) if a[0] else (1, 2)
                shared = min(a[i + 2], b[i + 2]) - max(a[i], b[i])
                gap = abs(a[j] - b[j])
                if gap < 0.01 and (shared > 0.01 or (shared == 0 and a[5] != b[5])):
                    overlaps += 1
                if 0 < gap < 9.1 and shared >= 72:
                    near_runs += 1
    if crossings:
        reject("存在无接点的交叉，需调整布局")
    if overlaps:
        reject("多根导线重叠")
    if near_runs:
        reject("多根长线挤在相邻网格")
    if long_runs:
        reject("存在跨越大半图纸的长线，需缩短或分区")
    if strikes:
        reject("导线疑似穿过器件标注")
    if wires and bends / wires > 1.2:
        reject("走线拐点过密")
    return dict(
        status="blocked" if reasons else "review",
        reasons=reasons,
        pages=len(pages),
        wires=wires,
        bends=bends,
        max_bends=most,
        crossings=crossings,
        overlaps=overlaps,
        near_parallel=near_runs,
        long_runs=long_runs,
        label_hits=strikes,
        spice_block=block,
        placeholder_count=len(placeholders),
        high_resistance_count=len(high_resistors),
    )


def require(report):
    if report["status"] != "review":
        raise ValueError("排版检查未通过，请先重画。" + "，".join(report["reasons"]))


def export(folder, dest):
    """Export a reviewed snapshot only after validating the native drawing again."""
    import hashlib
    import json
    import tempfile
    from pathlib import Path

    from relayout import parse

    folder = folder.resolve()
    dest = dest.resolve()
    info = json.loads((folder / "result.json").read_text("utf8"))
    if info.get("status") not in ("inspected", "sampled", "verified"):
        raise ValueError("请先通过 Multisim 回读或运行仿真")
    circuit = (folder / "circuit.ms14").read_bytes()
    review = score(parse(circuit))
    require(review)
    if info.get("quality", {}).get("status") != "review" or hashlib.sha256(
        circuit
    ).hexdigest() != info.get("sha256"):
        raise ValueError("图纸与验证记录不一致，请重新运行")
    files = info.get("files", {})
    needed = {"circuit.ms14", "native.png", "nets.csv", "readback.json"}
    if not info["existing"]:
        needed.add("source.mai")
    if not info["inspect"]:
        needed.add("wave.csv")
    if not needed <= files.keys():
        raise ValueError("缺少经过校验的图纸、截图、连接表或波形")
    if dest.exists():
        raise FileExistsError("成品目录已存在，请保留原件并使用新目录 " + str(dest))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "package"
        stage.mkdir()
        for name in sorted(needed | ({"wave.png"} & files.keys())):
            data = (folder / name).read_bytes()
            if not data or hashlib.sha256(data).hexdigest() != files[name]:
                raise ValueError(name + " 已改变，需要重新验证")
            (stage / name).write_bytes(data)
        info["quality"] = review
        info["visual_review"] = True
        (stage / "result.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8"
        )
        stage.rename(dest)
    return dict(status="exported", folder=str(dest), checks=info["status"])
