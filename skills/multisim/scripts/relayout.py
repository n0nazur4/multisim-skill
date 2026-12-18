"""Re-route a supported single page on a copy, retaining the electrical elements."""

import re
from pathlib import Path

from design import Router
from native import ASC, Drawing, E, pair, reset, short, tr, unpack, xy
from quality import require, score


def parse(data):
    # Multisim stores literal newlines inside quoted SPICE attributes.
    raw = unpack(data)
    if b"<!DOCTYPE" in raw:
        raise ValueError("不支持带 DTD 的图纸")
    b = re.sub(
        rb'"[^"]*"',
        lambda m: m[0]
        .replace(b"\n", b"&#10;")
        .replace(b"\r", b"&#13;")
        .replace(b"\t", b"&#9;"),
        raw,
    )
    return E.fromstring(
        b, E.XMLParser(remove_blank_text=True, resolve_entities=False, no_network=True)
    )


def on_segment(x, y, a, b):
    return (a[0] == b[0] or a[1] == b[1]) and all(
        min(i, j) <= k <= max(i, j) for i, j, k in zip(a, b, (x, y))
    )


class Reflow(Drawing):
    def __init__(self, path, width, height):
        super().__init__()
        self.root = parse(Path(path).read_bytes())
        if len(list(self.root.iter("CIITDiagram"))) != 1:
            raise ValueError("仅支持单页电路")
        self.diagram = self.root.find(".//CIITDiagram")
        self.objects, self.refs = self.diagram.find("Components/CODComposite")[:2]
        self.elements = self.diagram.find("Elements")
        self.circuit = self.elements.find("Item/CiCircuit")
        self.cid = self.circuit.getparent().get("CiID")
        if not (60 <= width <= 260 and 48 <= height <= 180):
            raise ValueError("画布超出范围")
        self.width, self.height = width, height
        self.obstacles = set()
        self.grounds = []
        self.syms = {}
        self.manual = []
        self.hints = {}
        self.probe_syms = {}
        self.nodes = {
            p.get("LocalName")[4:]: p.getparent() for p in self.elements.iter("CiNode")
        }
        self.old_elements = E.tostring(self.elements)
        self.nets = {j.get("CiID"): n for n, j in self.nodes.items()}
        self.ports = {
            j.getparent().get("CiID"): self.nets.get(j.find("Nodes")[0].get("CiID"))
            for j in self.elements.iter("CiPort")
        }
        parts = {
            p.getparent().get("CiID"): p.get("LocalName")[4:]
            for p in self.elements.iter("CiComponent")
        }
        links = list(self.objects.iter("CIITLinkComp"))
        self.before = sum(len(link.find("Points")) - 2 for link in links)
        for sym in self.objects.iter("CIITSymbolComp"):
            name = parts[sym.get("CiComponent")]
            if name in self.syms:
                raise ValueError("存在重复位号或多单元符号 " + name)
            self.syms[name] = sym
        for p in self.objects.iter("CIITProbeExtComponent"):
            x, y = [float(p.get("Transformer-M2" + i)) for i in "01"]
            found = set()
            for link in links:
                pts = [
                    (float(o.get("X")), float(o.get("Y"))) for o in link.find("Points")
                ]
                if any(on_segment(x, y, a, b) for a, b in zip(pts, pts[1:])):
                    found.add(self.nets[link.get("Node")])
            if len(found) != 1 or next(iter(found)) in self.probe_syms:
                raise ValueError("探针位置不明确或同网多探针")
            self.probe_syms[found.pop()] = p
        for o in list(self.objects):
            if o.get("Class") in ("CIITLinkComp", "CODNodeTextComp", "CODPinComp"):
                self.objects.remove(o)
            elif o.get("Class") not in ("CIITSymbolComp", "CIITProbeExtComponent"):
                raise ValueError("暂不支持 " + o.get("Class"))
        for item in list(self.refs):
            if item.get("Class") in (
                "CIITLinkComp",
                "CODNodeTextComp",
                "CODPinComp",
                "CIITPinConnectorComp",
            ):
                self.refs.remove(item)
            elif item.get("Class") != "CIITSymbolComp":
                raise ValueError("未知的附属对象 " + item.get("Class"))
        for el in self.diagram.find("CircPrefs/CIITCircuitPrefs/Settings"):
            key = el.get("Key")[4:]
            values = {
                "Grid ON": "0",
                "Show Node Names": "1",
                "Sheet Width": 9 * width,
                "Sheet Height": 9 * height,
                "Sheet Width In Inch": 9 * width / 96,
                "Sheet Height In Inch": 9 * height / 96,
                "Sheet Size": "Custom",
            }
            if key in values:
                el[0].set("Value", ASC + str(values[key]))
        self.ids = {j.get("ID") for j in self.root.iter("Item") if j.get("ID")}

    def uid(self):
        v = super().uid()
        while v in self.ids:
            v = super().uid()
        return v

    def reserve(self, name, x, y, r, b):
        pts = {(i, j) for i in range(x, r + 1) for j in range(y, b + 1)}
        if self.obstacles & pts:
            raise ValueError("器件重叠 " + name)
        if x < 4 or y < 4 or r >= self.width - 3 or b >= self.height - 3:
            raise ValueError("器件在画布外 " + name)
        self.obstacles |= pts

    def block(self, name, dx, dy, bounds):
        """Move an unconnected model block intact by a grid delta."""
        sym = self.syms.pop(name)
        if any(
            self.ports[p.get("PortID")] is not None
            for p in sym.iter("CIITPinSymbolComp")
        ):
            raise ValueError("该模型块有外接线")
        xy(
            sym,
            float(sym.get("Transformer-M20")) + dx * 9,
            float(sym.get("Transformer-M21")) + dy * 9,
        )
        self.reserve(name, *bounds)

    def place(self, name, x, y, orient="h", label=None, width=None):
        sym = self.syms.pop(name)
        pins = list(sym.iter("CIITPinSymbolComp"))
        byname = {p.get("PinName")[4:]: p for p in pins}
        if name == "0" and len(pins) == 1:
            self.grounds.append((x, y))
        elif set(byname) not in ({"A", "K"}, {"1", "2"}) or name[0] not in "RCD":
            raise ValueError("暂不支持重排 " + name)
        r = "hvlu".index(orient)
        a, b, d, e = [(1, 0, 0, 1), (0, 1, -1, 0), (-1, 0, 0, -1), (0, -1, 1, 0)][r]

        def point(pin):
            c = pin.find(".//CIITPinConnectorComp")
            u, v = int(c.get("ptCenterX")), int(c.get("ptCenterY"))
            return a * u + d * v, b * u + e * v

        origin = point(byname["A" if "A" in byname else "1"])
        tx = x * 9 - origin[0]
        ty = y * 9 - origin[1]
        tr(sym, (1, 0, 0, 1, tx, ty))
        sym.set("UserDefinedLabelPos", "1")
        sym.set("OrientationFlip", str(r))
        ends = []
        for pin in pins:
            u, v = point(pin)
            if (tx + u) % 9 or (ty + v) % 9:
                raise ValueError("引脚没有对齐网格 " + name)
            pos = ((tx + u) // 9, (ty + v) // 9)
            if pos in self.connect:
                raise ValueError("引脚位置重复 " + name)
            net = self.ports[pin.get("PortID")]
            if net is None:
                raise ValueError("悬空引脚 " + name)
            c = pin.find(".//CIITPinConnectorComp")
            reset(c.find("ConnectList"))
            self.connect[pos] = (net, c.getparent())
            short(self.refs, c.getparent())
            ends.append(pos)
        x1, y1 = map(min, zip(*ends))
        x2, y2 = map(max, zip(*ends))
        if name == "0":
            self.reserve(name, x - 1, y, x + 1, y + 2)
        else:
            self.reserve(
                name,
                x1 - int(x1 == x2),
                y1 - int(y1 == y2),
                x2 + int(x1 == x2),
                y2 + int(y1 == y2),
            )
            lx, ly = label or ((x1 + 2, y1 + 1) if x1 == x2 else (x1, y1 - 5))
            w = width or max(len(name), 12 if name[0] == "D" else 6)
            self.reserve(name, lx, ly, lx + w - 1, ly + 3)
        for item in sym.find("Objects"):
            z = item[0]
            if z.tag.startswith("CIITSymTextComp"):
                if name == "0":
                    continue
                z.set("HorizontalAlign", "0")
                tr(
                    z,
                    (
                        1,
                        0,
                        0,
                        1,
                        lx * 9 - tx,
                        ly * 9 - ty + (16 if z.tag != "CIITSymTextCompName" else 0),
                    ),
                )
            else:
                tr(z, (a, b, d, e, 0, 0))

    def wire_path(self, net, *pts):
        self.manual.append((net, list(pts)))

    def probe(self, net, p):
        xy(self.probe_syms[net], *pair(p))

    def finish(self, dest):
        if self.syms:
            raise ValueError("尚未定位 " + str(list(self.syms)))
        if len(self.grounds) != 1:
            raise ValueError("需要单一地符号")
        router = Router(self, self.obstacles, self.width, self.height)
        paths = router.route(self.manual, list(self.probe_syms), self.hints)
        require(score(self.root))
        if E.tostring(self.elements) != self.old_elements:
            raise ValueError("电气元素发生变化")
        dest = Path(dest)
        if dest.exists():
            raise FileExistsError(dest)
        self.save(dest)
        if (
            E.tostring(parse(dest.read_bytes()).find(".//CIITDiagram/Elements"))
            != self.old_elements
        ):
            raise ValueError("写出后模型或引脚发生变化")
        return dict(
            old_bends=self.before,
            new_bends=sum(len(p) - 2 for _, p in paths),
            crossings=router.crossings,
            probes=list(self.probe_syms),
        )
