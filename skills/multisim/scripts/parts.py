"""Provision private records from a local Multisim installation, never from a server."""

import gzip
import os
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from native import ASC, LIB, E
from relayout import parse

FAMILIES = {
    "RESISTOR_VIRTUAL": "R",
    "CAPACITOR_VIRTUAL": "C",
    "DC_POWER": "V",
    "AC_VOLTAGE": "VS",
    "GROUND": "G",
    "741": "A",
    "2N2222A": "Q",
    "1N4148": "D",
    "LMC555CN": "T",
    "VCC": "VCC",
    "VEE": "VEE",
    "VDD": "VDD",
    "VSS": "VSS",
    "LM324AD": "LM324AD",
    "LM324AJ": "LM324AJ",
    "74LS74D": "74LS74D",
}
CORE = {
    "base",
    "wires",
    "probe",
    "port",
    "R",
    "C",
    "V",
    "VS",
    "G",
    "A",
    "Q",
    "D",
    "VCC",
    "VEE",
    "VDD",
    "VSS",
}
# Prefer known single-page examples with a standard 9-unit grid.
SAMPLES = (
    "LowPassFilter.ms14",
    "Pole Zero - Lowpass Filter.ms14",
    "Non-InvertingOpAmp.ms14",
    "5VRelay.ms14",
    "FrequencyDivider.ms14",
    "DigitalComponentOutputs.ms14",
    "summer.ms14",
    "Noise - Opamp.ms14",
)
EXTRA = {"T", "LM324AD", "LM324AJ", "74LS74D"}


def save(key, *items):
    group = E.Element("parts")
    for item in items:
        group.append(deepcopy(item))
    LIB.mkdir(parents=True, exist_ok=True)
    tmp = LIB / (key + "." + uuid4().hex + ".tmp")
    tmp.write_bytes(gzip.compress(E.tostring(group), mtime=0))
    tmp.replace(LIB / (key + ".gz"))


def inventory():
    keys = CORE | EXTRA
    have = {k for k in keys if (LIB / (k + ".gz")).is_file()}
    return dict(
        available=sorted(have),
        missing=sorted(CORE - have),
        optional=sorted(EXTRA - have),
    )


def wires(page):
    comp = page.find("Components/CODComposite")
    objects, refs = comp[:2]
    nodes = {n.get("LocalName"): n for n in page.iter("CiNode")}
    ground = nodes.get(ASC + "0")
    signal = next(
        (v for k, v in nodes.items() if k and k != ASC + "0" and k[4:].isdigit()), None
    )
    if signal is None:
        signal = next((v for k, v in nodes.items() if k and k != ASC + "0"), None)
    link = next(
        (
            ln
            for ln in objects.findall("Item/CIITLinkComp")
            if ln.find(".//Element/Item") is not None
            and ln.find(".//Element/Item").get("Value") == ""
        ),
        None,
    )
    items = (
        ground,
        signal,
        link,
        objects.find("Item/CODNodeTextComp"),
        objects.find("Item/CODPinComp"),
        refs.find("Item/CODPinComp"),
    )
    if any(t is None for t in items):
        return False
    a, b, c, d, e, f = [i.getparent() for i in items]
    save("wires", a, b, c, c, d, e, f)
    return True


def read_source(src, wanted):
    doc = parse(src.read_bytes())
    found = set()
    for page in doc.iter("CIITDiagram"):
        if "wires" in wanted and wires(page):
            found.add("wires")
        elems = page.find("Elements")
        if elems is None:
            continue
        index = {i.get("CiID"): i for i in elems if i.get("CiID")}
        if "probe" in wanted:
            for p in page.iter("CIITProbeExtComponent"):
                ext = p.find(
                    './/Element[@Key="&ASCNI_EWB_DATABASEDATA_EXT"]/CDataElement'
                )
                component = index.get(p.get("CiProbeExtComp"))
                if (
                    component is not None
                    and ext is not None
                    and "[]_ V[]]" in ext.get("Data", "")
                    and p.find(
                        './/Element[@Key="&ASCNI_EWB_COMPHANDLE_EXT"]/CDataElement'
                    )
                    is not None
                ):
                    save("probe", p.getparent(), component)
                    found.add("probe")
                    break
        for sym in page.iter("CIITSymbolComp", "CVirtualConnector"):
            record = index.get(sym.get("CiComponent"))
            if record is None:
                continue
            c = record[0]
            if sym.tag == "CVirtualConnector":
                k = "port"
                pin = sym.find(".//CIITPinSymbolComp")
                if (
                    pin is None
                    or sym.get("OrientationFlip") != "0"
                    or abs(float(pin.get("Transformer-M01", "0")) - 1) > 1e-5
                ):
                    continue
            else:
                value = c.find(".//CiaCollString/strings/Item[2]")
                if value is None:
                    continue
                k = FAMILIES.get(value.get("Value", "")[4:])
            if k not in wanted or k in found:
                continue
            if k in ("VCC", "VEE", "VDD", "VSS") and c.get("LocalName") != ASC + k:
                continue
            if k in ("R", "C") and (
                len(c[0]) < 43
                or not all(c[0][i].find("CiaCString") is not None for i in (41, 42))
            ):
                continue
            if k.startswith("LM324") and sym.get("IRSection") != ASC + "A":
                continue
            try:
                ports = [index[t.get("CiID")] for t in c.find("Ports")]
                mids = dict.fromkeys(
                    x.get("Model")
                    for x in [c] + [i[0] for i in ports]
                    if x.get("Model")
                )
                models = [index[m] for m in mids]
            except KeyError:
                continue
            if k == "74LS74D" and (len(ports) != 14 or len(models) < 3):
                continue
            if k in ("T", "A", "D", "Q", "LM324AD", "LM324AJ") and not models:
                continue
            save(k, sym.getparent(), record, *ports, *models)
            found.add(k)
        wanted = wanted - found
    return found


def setup(samples=None, sources=(), empty=None):
    from engine import call_worker

    paths = [Path(p).resolve(strict=True) for p in sources]
    root = (
        Path(samples)
        if samples
        else (
            Path(os.environ.get("PUBLIC", "C:/Users/Public"))
            / "Documents/National Instruments/Circuit Design Suite 14.3/samples"
        )
    )
    if not root.is_dir() and not paths:
        raise ValueError(
            "未找到 NI 示例目录，请用 setup --samples 指定 14.3 的 samples 目录"
        )
    if empty or not (LIB / "base.gz").exists():
        with TemporaryDirectory(prefix="ms-blank-") as wd:
            if empty:
                file = Path(empty)
            else:
                file = Path(wd) / "empty.ms14"
                call_worker(Path(wd), {"blank": True}, lambda msg: None)
            doc = parse(file.read_bytes())
            if len(list(doc.iter("CIITDiagram"))) != 1 or any(
                True
                for _ in doc.iter(
                    "CiComponent", "CiModel", "CIITLinkComp", "CiProbeExtComp"
                )
            ):
                raise ValueError("需要无器件、无连线的空白单页工程")
            save("base", doc)
    found = set()
    for p in paths:
        selected = read_source(p, EXTRA | set(inventory()["missing"]))
        if not selected:
            raise ValueError(f"{p.name} 中未找到可选型号或缺失的基础元件")
        found.update(selected)
    if root.is_dir():
        priority = {n: i for i, n in enumerate(SAMPLES)}
        files = sorted(
            root.rglob("*.ms14"), key=lambda p: (priority.get(p.name, 99), str(p))
        )
        wanted = (CORE | {"LM324AJ"}) - set(inventory()["available"])
        for p in files:
            if not wanted:
                break
            try:
                got = read_source(p, wanted)
            except (ValueError, E.XMLSyntaxError, OSError, IndexError):
                continue
            found.update(got)
            wanted -= got
    result = inventory()
    if result["missing"]:
        raise ValueError(
            "缺少基础记录 " + ", ".join(result["missing"]) + "，请指定完整 samples 路径"
        )
    return dict(cache=str(LIB), imported=sorted(found), **result)
