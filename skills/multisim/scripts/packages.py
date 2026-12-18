"""Advanced Python interface for native multi-unit and digital parts."""

from native import ASC
import re

PHYSICAL = ((3, 2, 1), (5, 6, 7), (10, 9, 8), (12, 13, 14))
DIGITAL = {
    "1D",
    "1CLK",
    "~1CLR",
    "~1PR",
    "1Q",
    "~1Q",
    "2D",
    "2CLK",
    "~2CLR",
    "~2PR",
    "2Q",
    "~2Q",
    "VCC",
    "GND",
}


def prepare(drawing, kind, name, pins, sym, comp, records):
    if kind not in ("LM324AD", "LM324AJ", "74LS74D"):
        return name, pins
    is_amp = kind.startswith("LM324")
    if not re.fullmatch(r"U[1-9]\d{0,3}" + ("[A-D]" if is_amp else ""), name):
        raise ValueError("位号示例为 U1A 至 U1D 或 U2")
    ref = name[:-1] if is_amp else name
    required = {"IN+", "IN-", "VS+", "VS-", "OUT"} if is_amp else DIGITAL
    if set(pins) != required:
        raise ValueError(f"{name} 引脚不匹配 {sorted(set(pins) ^ required)}")
    for k, v in pins.items():
        if v is None and not is_amp and k.endswith("Q"):
            continue
        if not isinstance(v, str) or not v:
            raise ValueError("必须连接 " + k)
    supply = ("VS+", "VS-") if is_amp else ("VCC", "GND")
    identity = (kind, *(pins[p] for p in supply))
    if (
        identity[1] == identity[2]
        or drawing.packages.setdefault(ref, identity) != identity
    ):
        raise ValueError("同一封装各单元须共用同一型号、正负供电且电源不得短接")
    if name in drawing.sections:
        raise ValueError("重复使用单元 " + name)
    drawing.sections.add(name)
    sym.find(".//CIITSymTextCompValue").set("Output", ASC + kind)
    if not is_amp:
        return ref, pins
    section = name[-1]
    index = "ABCD".index(section)
    number = str(index + 1)
    sym[0].attrib.update(
        {
            "IRSectionID": str(index),
            "IRSection": ASC + section,
            "DBComponentSectionName": ASC + section,
        }
    )
    for pos in (4, 14, 47):
        for item in comp[0][0][pos].iter("Item"):
            if item.get("Value") == ASC + "A":
                item.set("Value", ASC + section)
    template = False
    for item in comp.iter():
        for key, value in tuple(item.attrib.items()):
            if "x%p_a" in value:
                item.set(
                    key,
                    value.replace("x%p_a", "x%p_" + section.lower()).replace(
                        "%t1", "%t" + number
                    ),
                )
                template = True
    if not template:
        raise ValueError("非标准 LM324 A 单元模型")
    by_id = {p.get("CiID"): p[0] for p in records if p.get("Class") == "CiPort"}
    result = dict(pins)
    for role, physical in zip(("IN+", "IN-", "OUT"), PHYSICAL[index]):
        pin = sym.find(f'.//CIITPinSymbolComp[@PinName="&ASC1{role}"]')
        port = by_id[pin.get("PortID")]
        local = number + role
        result[local] = result.pop(role)
        name_str, pin_str = ASC + local, ASC + str(physical)
        port.set("LocalName", name_str)
        pin.attrib.update({"PinName": name_str, "PinNumber": pin_str})
        pin.find(".//CIITPinSymTextCompName").set("Output", name_str)
        pin.find(".//CIITPinSymTextCompNumber").set("Output", pin_str)
        attrs = port[0][5].find(".//strings")
        attrs[6].set("Value", pin_str)
        attrs[8].set("Value", ASC + "GRP:" + section)
    return ref, result


def attach_models(drawing, comp, records):
    """Remap model ID references on both components and TTL receiver/driver ports."""
    remap = {}
    for item in records:
        if item.get("Class") != "CiModel":
            continue
        old = item.get("CiID")
        key = item[0].get("LocalName")
        if key not in drawing.models:
            drawing.models[key] = drawing.elem(item, "Models")
        remap[old] = drawing.models[key]
    for item in [comp] + [i for i in records if i.get("Class") == "CiPort"]:
        if old := item[0].get("Model"):
            item[0].set("Model", remap[old])
