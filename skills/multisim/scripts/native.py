"""Assemble a Multisim 14.3 drawing from local component records."""

import gzip
import os
from copy import deepcopy
from itertools import count
from pathlib import Path
from uuid import uuid4

from lxml import etree as E
from msfile import pack, unpack

LIB = Path(
    os.environ.get("MULTISIM_PARTS")
    or Path(os.environ.get("LOCALAPPDATA", Path.home()))
    / "multisim-skill"
    / "14.3"
    / "parts-v1"
)
ASC = "&ASC"


def load(name):
    file = LIB / (name + ".gz")
    if not file.is_file():
        raise ValueError(
            f"缺少本地元件 {name}，请运行 multisim.py setup。可选型号用 setup --source 器件.ms14 导入"
        )
    return E.fromstring(
        gzip.decompress(file.read_bytes()),
        E.XMLParser(resolve_entities=False, no_network=True),
    )


def guid():
    return "{" + str(uuid4()).upper() + "}"


def xy(el, x, y):
    el.set("Transformer-M20", str(x))
    el.set("Transformer-M21", str(y))


def reset(el):
    del el[:]
    return el


def tr(el, m):
    for key, v in zip(("00", "01", "10", "11", "20", "21"), m):
        el.set("Transformer-M" + key, str(v))


def ref(el, cid):
    E.SubElement(el, "Item", CiID=cid)


def short(el, item):
    E.SubElement(el, "Item", ID=item.get("ID"), Class=item.get("Class"))


def pair(p):
    return tuple(i * 9 for i in p)


def center(p, x, y):
    p.set("CenterX", str(x))
    p.set("CenterY", str(y))


class Drawing:
    def __init__(self):
        self.root = load("base")[0]
        for node in self.root.iter():
            for key, val in node.attrib.items():
                if val == "&ASCempty":
                    node.set(key, "&ASCcircuit")
                if val == "&ASC#1/empty:":
                    node.set(key, "&ASC#1/circuit:")
        self.root.find("Project").set("ProjectID", guid())
        self.diagram = self.root.find(".//CIITDiagram")
        composite = self.diagram.find("Components/CODComposite")
        self.objects, self.refs = composite[:2]
        self.elements = self.diagram.find("Elements")
        self.circuit = self.elements[0][0]
        self.cid = self.elements[0].get("CiID")
        self.serial = count(710000001)
        self.kit = load("wires")
        self.nodes = {}
        self.connect = {}
        self.models = {}
        self.packages = {}
        self.sections = set()
        self.texts = {}
        self.placed = {}
        self.probes = {}
        self.on_page = {}
        self.rails = {}

    def uid(self):
        return str(next(self.serial))

    def obj(self, item):
        item.set("ID", self.uid())
        self.objects.append(item)
        return item

    def elem(self, item, group=None):
        uid = self.uid()
        item.set("CiID", uid)
        if group:
            ref(self.circuit.find(group), uid)
            item[0].set("Scope" if group == "Models" else "Circuit", self.cid)
        if "InstanceID" in item[0].attrib:
            item[0].set("InstanceID", guid())
        self.elements.append(item)
        return uid

    def node(self, name):
        if name not in self.nodes:
            n = deepcopy(self.kit[int(name != "0")])
            self.elem(n, "Nodes")
            n[0].set("LocalName", ASC + name)
            reset(n[0].find("Ports"))
            self.nodes[name] = n
        return self.nodes[name]

    def part(self, kind, name, pins, anchor, values=None, rotation=0, label=None):
        # Symbol origin and pin coordinates in 9-unit grid cells.
        from packages import prepare, attach_models

        s, c, *rest = list(load(kind))
        local_name, pins = prepare(self, kind, name, pins, s, c, rest)
        attach_models(self, c, rest)
        if kind.startswith("LM324"):
            label = label or (2, -5)
        if kind == "74LS74D":
            label = label or (-3, -9)
        # Custom captions on sample parts would otherwise be re-added on COM open.
        for caption in c.iter("CiaLabel"):
            caption.getparent().remove(caption)
        self.obj(s)
        cid = self.elem(c, "Components")
        c[0].set("SymCompID", s.get("ID"))
        c[0].set("LocalName", ASC + local_name)
        s[0].set("CiComponent", cid)
        s[0].set("FileDataPackageID", "")
        for modifier in s.iter("Item"):
            if modifier.get("Guid"):
                modifier.set("Guid", guid())
        if kind in ("VDD", "VSS", "VCC", "VEE"):
            self.rails.setdefault(kind.lower(), []).append(anchor)
        cports = reset(c[0].find("Ports"))
        remap = {}
        for item in rest:
            if item.get("Class") == "CiModel":
                continue
            old = item.get("CiID")
            uid = self.elem(item)
            remap[old] = uid
            item[0].set("Component", cid)
            ref(cports, uid)
            local = item[0].get("LocalName")[4:]
            if (kind == "A" and local.startswith("BAL")) or pins[local] is None:
                E.SubElement(reset(item[0].find("Nodes")), "Item")
                continue
            net = self.node(pins[local])
            ref(net[0].find("Ports"), uid)
            ref(reset(item[0].find("Nodes")), net.get("CiID"))
        for n in s.iter("Item"):
            if n is not s and n.get("ID"):
                n.set("ID", self.uid())
        title = s.find(".//CIITSymTextCompName")
        if kind != "G":
            title.set("Output", ASC + name)
        if kind in ("VDD", "VSS", "VEE", "VCC"):
            val = values[1][1]
            pars = c.find(".//CiaParamList")
            pars.find("parameters")[0].set("Value", ASC + val)
            s.find(".//CIITSymTextCompValue").set("Output", ASC + val + "V")
        elif values:
            pars = c.find(".//CiaParamList")
            for idx, (val, display) in values.items():
                pars.find("doubles")[idx].set("Value", str(val))
                if len(pars.find("parameters")) > idx:
                    pars.find("parameters")[idx].set("Value", ASC + display)
            v = values[1][1]
            if kind in ("R", "C"):
                val = (
                    "&UNI"
                    + v.replace("u", "_uc100b5")
                    + ("_uc103a9" if kind == "R" else "F")
                )
                c[0][0][41][0].set("String", ASC + v)
                c[0][0][42][0].set("String", val)
            elif kind == "VS":
                val = (
                    "&UNI"
                    + v
                    + "Vpk "
                    + chr(10)
                    + values[5][1]
                    + "Hz "
                    + chr(10)
                    + "0_uc100b0 "
                )
            else:
                val = ASC + v + "V"
            s.find(".//CIITSymTextCompValue").set("Output", val)
        a, b, d, e = [(1, 0, 0, 1), (0, 1, -1, 0), (-1, 0, 0, -1), (0, -1, 1, 0)][
            rotation
        ]
        s[0].set("OrientationFlip", str(rotation))
        s[0].set("UserDefinedLabelPos", "1")
        px, py = pair(anchor)
        # Local anchor = pin 1 for passives/sources, center for transistor/IC.
        u, v = {
            "LM324AJ": (63, 72),
            "LM324AD": (63, 72),
            "74LS74D": (81, 81),
            **dict(
                R=(36, 54),
                C=(36, 63),
                V=(63, 36),
                VS=(63, 36),
                G=(54, 36),
                D=(27, 54),
                T=(81, 108),
                Q=(63, 63),
                A=(81, 81),
                VDD=(63, 81),
                VSS=(63, 81),
                VCC=(63, 81),
                VEE=(63, 81),
            ),
        }[kind]
        if kind in ("C", "VDD", "VSS", "VCC", "VEE"):
            anchor_pin = "1" if kind == "C" else kind
            term = s.find(
                f'.//CIITPinSymbolComp[@PinName="&ASC{anchor_pin}"]//CIITPinConnectorComp'
            )
            u, v = int(term.get("ptCenterX")), int(term.get("ptCenterY"))
        tx = px - u * a - v * d
        ty = py - u * b - v * e
        tr(s[0], (1, 0, 0, 1, tx, ty))
        for item in s[0].find("Objects"):
            z = item[0]
            if z.tag.startswith("CIITSymTextComp"):
                lx, ly = label or (2, -1)
                xx = px + round(lx * 9) - tx
                yy = py + round(ly * 9) - ty
                if z.tag != "CIITSymTextCompName":
                    yy += 17
                z.set("HorizontalAlign", "0")
                tr(z, (1, 0, 0, 1, xx, yy))
            else:
                tr(z, (a, b, d, e, 0, 0))
        for pin in s.iter("CIITPinSymbolComp"):
            if kind == "T":
                pin.set("ShowNumber", "1")
                pin.set("ShowNumberUser", "1")
            pin.set("PortID", remap[pin.get("PortID")])
            conn = pin.find(".//CIITPinConnectorComp")
            reset(conn.find("ConnectList"))
            if kind == "A" and pin.get("PinName")[4:].startswith("BAL"):
                continue
            x, y = int(conn.get("ptCenterX")), int(conn.get("ptCenterY"))
            pos = ((tx + x * a + y * d) // 9, (ty + x * b + y * e) // 9)
            net = pins[pin.get("PinName")[4:]]
            if net is None:
                short(self.refs, conn.getparent())
                continue
            if pos in self.connect:
                raise ValueError("两个引脚位置冲突 " + str(pos))
            self.connect[pos] = (net, conn.getparent())
            self.placed[name, pin.get("PinName")[4:]] = pos
            short(self.refs, conn.getparent())
        return s

    def port(self, net, p):
        """Native upward on-page connector. The pin is five units below its origin."""
        sym, comp, port = list(load("port"))
        self.obj(sym)
        cid = self.elem(comp, "Components")
        pid = self.elem(port)
        comp[0].attrib.update(dict(SymCompID=sym.get("ID"), LocalName=ASC + net))
        ref(reset(comp[0].find("Ports")), pid)
        port[0].set("Component", cid)
        node = self.node(net)
        ref(reset(port[0].find("Nodes")), node.get("CiID"))
        ref(node[0].find("Ports"), pid)
        sym[0].set("CiComponent", cid)
        x, y = pair(p)
        xy(sym[0], x, y - 5)
        for item in sym[0].iter("Item"):
            if item.get("ID"):
                item.set("ID", self.uid())
        label = sym.find(".//CIITSymTextCompName")
        label.set("Output", ASC + net)
        xy(label, -4 * len(net), -26)
        pin = sym.find(".//CIITPinSymbolComp")
        pin.set("PortID", pid)
        mod = pin.find("ElectricalObject/ModifierInfo/Element/Item")
        mod.attrib.update(dict(Value=ASC + net, Guid=guid()))
        conn = pin.find(".//CIITPinConnectorComp")
        reset(conn.find("ConnectList"))
        short(self.refs, conn.getparent())
        if p in self.connect:
            raise ValueError("同页连接器位置冲突 " + str(p))
        self.connect[p] = (net, conn.getparent())
        self.on_page.setdefault(net, []).append(p)

    def junction(self, net, p):
        j = self.obj(deepcopy(self.kit[5]))
        j[0].set("Text", ASC + net)
        xy(j[0], 0, 0)
        center(j[0], *pair(p))
        reset(j[0].find("ConnectList"))
        self.connect[p] = (net, j)
        short(self.refs, j)

    def end(self, net, p):
        if p not in self.connect:
            self.junction(net, p)
        node, partner = self.connect[p]
        if node != net:
            raise ValueError(f"连接冲突 {p} {node}/{net}")
        endpoint = deepcopy(self.kit[6])
        endpoint.set("ID", self.uid())
        center(endpoint[0], *pair(p))
        short(reset(endpoint[0].find("ConnectList")), partner)
        short(partner[0].find("ConnectList"), endpoint)
        self.refs.append(endpoint)
        return endpoint.get("ID")

    def wire(self, net, points):
        first = net not in self.texts
        globalnode = net in self.on_page or (
            net.upper() in ("VDD", "VSS", "VCC", "VEE")
            and (net.upper(), net.upper()) in self.placed
        )
        ln = self.obj(
            deepcopy(self.kit[3 if net != "0" and first and not globalnode else 2])
        )
        if first:
            text = self.obj(deepcopy(self.kit[4]))
            reset(text[0].find("Links"))
            self.texts[net] = text
            short(self.refs, text)
            x, y = pair(points[0])
            xy(text[0], x + 4, y - 20)
        if net != "0" and first and not globalnode:
            ln.find(".//*[@NetModifier]").set("NetModifier", ASC + "NI_EWB_NET_NAME")
            ln.find(".//Element/Item").set("Value", ASC + net)
        for v in ln.iter("Item"):
            if v.get("Guid"):
                v.set("Guid", guid())
        text = self.texts[net]
        short(text[0].find("Links"), ln)
        short(self.refs, ln)
        ln[0].attrib.update(
            dict(
                Connect1=self.end(net, points[0]),
                Connect2=self.end(net, points[-1]),
                Node=self.node(net).get("CiID"),
                NodeText=text.get("ID"),
            )
        )
        ps = reset(ln[0].find("Points"))
        for pt in points:
            x, y = pair(pt)
            E.SubElement(ps, "Item", X=str(x), Y=str(y))

    def probe(self, net, p):
        symbol, c = list(load("probe"))
        self.obj(symbol)
        cid = self.elem(c, "ProbeExts")
        name = "PR" + str(len(self.probes) + 1)
        self.probes[name] = net
        c[0].set("LocalName", ASC + name)
        c[0].set("SymCompID", symbol.get("ID"))
        symbol[0].attrib.update(
            dict(
                CiProbeExtComp=cid,
                UniqueID=str(len(self.probes) + 3),
                FileDataPackageID=ASC + "X_MCP_" + symbol.get("ID"),
            )
        )
        symbol.find('.//Element[@Key="&ASCNI_EWB_COMPHANDLE_EXT"]/CDataElement').set(
            "Data", symbol.get("ID")
        )
        xy(symbol[0], *pair(p))

    def save(self, path):
        b = (
            E.tostring(self.root, encoding="ASCII", pretty_print=True)
            .split(b"?>", 1)[-1]
            .lstrip()
        )
        b = b'<?xml version="1.0" encoding="ASCII"?>\n' + b.replace(
            b"&#10;", b"\n"
        ).replace(b"&#13;", b"\r").replace(b"&#9;", b"\t")
        data = pack(b)
        if unpack(data) != b:
            raise RuntimeError("压缩后图纸校验失败")
        Path(path).write_bytes(data)
