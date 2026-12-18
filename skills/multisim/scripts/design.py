"""Small, deliberately strict component language. Every accepted line is drawn."""

import math
import re
from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from statistics import median

from native import ASC, Drawing
from quality import require, score

POWER = ("VDD", "VSS", "VEE", "VCC")
SCALE = {
    "": 1,
    "t": 1e12,
    "g": 1e9,
    "meg": 1e6,
    "k": 1e3,
    "m": 1e-3,
    "u": 1e-6,
    "n": 1e-9,
    "p": 1e-12,
    "f": 1e-15,
}
PIN = {
    "V": ["1", "2"],
    "VS": ["1", "2"],
    "C": ["1", "2"],
    "R": ["1", "2"],
    "D": ["A", "K"],
    "A": ["IN+", "IN-", "VS+", "VS-", "OUT"],
    "Q": ["C", "B", "E"],
    "T": ["GND", "TRI", "OUT", "RST", "CON", "THR", "DIS", "VCC"],
}


def num(s):
    s = str(s).strip().replace("μ", "u").replace("µ", "u")
    m = re.fullmatch(
        r"([+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?)(meg|[tgkmunpf]?)", s, re.I
    )
    if not m:
        raise ValueError("无法识别数值 " + s + "，请用 4.7k、100n、1meg 等写法")
    v = float(m[1]) * SCALE[m[2].lower()]
    if not math.isfinite(v):
        raise ValueError("数值超出范围")
    return v


def eng(v):
    if not v:
        return "0"
    for s in ["g", "meg", "k", "", "m", "u", "n", "p", "f"]:
        if abs(v) >= 0.9999999999 * SCALE[s]:
            return f"{v / SCALE[s]:.8g}" + s
    return f"{v:.7g}"


def name(s):
    if not re.fullmatch("[A-Za-z0-9_]{1,16}", s):
        raise ValueError("节点名需要 1 至 16 个英文字母、数字或下划线")
    return "0" if s.lower() == "gnd" else s.lower()


@dataclass
class Part:
    kind: str
    ref: str
    pins: dict
    values: dict
    place: tuple | None = None


class Design:
    def __init__(self, text):
        self.text = text
        self.parts = {}
        self.probes = []
        self.duration = 0.01
        self.samples = 3000
        self.title = "自定义电路"
        self.notes = []
        self.pos = {}
        self.hints = {}
        self.manual = []
        self.grounds = []
        self.ports = defaultdict(list)
        self.rails = []
        self.ends = defaultdict(list)
        self.freq = []
        self.settle = 0.0
        self.checks = []
        self.maxx, self.maxy = 106, 80
        if len(text) > 32000:
            raise ValueError("电路描述过长")
        ended = False
        for i, raw in enumerate(text.strip().splitlines(), 1):
            line = raw.split(";")[0].strip()
            if not line:
                continue
            if line.startswith("*"):
                if i == 1:
                    self.title = line[1:].strip()[:60]
                continue
            try:
                if ended:
                    raise ValueError("请将全部设置放在 .end 之前")
                if line.lower() == ".end":
                    ended = True
                else:
                    self.line(line)
            except (KeyError, IndexError, ValueError) as e:
                raise ValueError(f"第 {i} 行  {line[:60]}\n{e or '格式错误'}") from e
        self.validate()

    def line(self, line):
        cmd, *f = line.split()
        if cmd.lower() == ".settle":
            if len(f) != 1:
                raise ValueError("用法 .settle 1m")
            self.settle = num(f[0])
            return
        if cmd.lower() == ".expect":
            if len(f) not in (4, 5):
                raise ValueError(
                    "用法 .expect out vpp 1.95 2.05 或 .expect out corr vin -1 -0.98"
                )
            metric = f[1].lower()
            if metric not in (
                "min",
                "max",
                "vpp",
                "mean",
                "frequency",
                "duty",
                "period_spread",
                "corr",
                "ratio",
            ) or (len(f) == 5) != (metric in ("corr", "ratio")):
                raise ValueError("不支持该指标或参数数量有误")
            low, high = map(num, f[-2:])
            if low > high:
                raise ValueError("期望下限大于上限")
            self.checks.append(
                dict(
                    node=name(f[0]),
                    metric=metric,
                    other=name(f[2]) if len(f) == 5 else None,
                    low=low,
                    high=high,
                )
            )
            return
        if cmd.lower() == ".tran":
            if len(f) != 2:
                raise ValueError("用法 .tran 2u 10m")
            dt, self.duration = map(num, f)
            if not 1e-9 <= self.duration <= 120 or dt <= 0:
                raise ValueError("时长需要在 1 ns 至 120 s 之间，步长须为正")
            self.samples = round(self.duration / dt)
            if not 100 <= self.samples <= 100000:
                raise ValueError("时长除以步长需要在 100 至 100000 之间")
            return
        if cmd.lower() == ".probe":
            if not f:
                raise ValueError("请写出要采样的节点")
            self.probes += [name(re.sub(r"^[Vv]\((\w+)\)$", r"\1", n)) for n in f]
            return
        if cmd.lower() == ".place":
            if len(f) not in (4, 6) or f[3].lower() not in ("h", "v", "l", "u"):
                raise ValueError("用法 .place R1 30 20 h 或 .place R1 30 20 h -1 -5")
            k = f[0].upper()
            if k in self.pos:
                raise ValueError("重复定位 " + k)
            self.pos[k] = (
                int(f[1]),
                int(f[2]),
                "hvlu".index(f[3].lower()),
                tuple(map(int, f[4:])) or None,
            )
            return
        if cmd.lower() == ".sheet":
            if len(f) != 2:
                raise ValueError("用法 .sheet 106 80")
            self.maxx, self.maxy = map(int, f)
            if not (70 <= self.maxx <= 260 and 48 <= self.maxy <= 180):
                raise ValueError("画布宽 70~260 格，高 48~180 格")
            return
        if cmd.lower() == ".tap":
            if len(f) != 3:
                raise ValueError("用法 .tap out 68 20")
            self.hints[name(f[0])] = tuple(map(int, f[1:]))
            return
        if cmd.lower() == ".rail":
            if len(f) != 3 or f[0].upper() not in POWER:
                raise ValueError("用法 .rail VDD 95 16")
            self.rails.append((f[0].upper(), int(f[1]), int(f[2])))
            return
        if cmd.lower() == ".port":
            if len(f) != 3:
                raise ValueError("用法 .port clk 80 25")
            self.ports[name(f[0])].append(tuple(map(int, f[1:])))
            return
        if cmd.lower() == ".ground":
            if len(f) != 2:
                raise ValueError("用法 .ground 42 40")
            self.grounds.append(tuple(map(int, f)))
            return
        if cmd.lower() == ".wire":
            if len(f) < 5 or len(f) % 2 == 0:
                raise ValueError("用法 .wire 节点 x1 y1 x2 y2 ...")
            self.manual.append(
                (name(f[0]), list(zip(map(int, f[1::2]), map(int, f[2::2]))))
            )
            return
        ref = cmd.upper()
        if not re.fullmatch(r"[RVCDQUX][A-Z0-9_]{1,9}", ref):
            raise ValueError("支持 R、C、V、D、Q、U 或 X 开头的器件。标题请加 *")
        if ref in self.parts:
            raise ValueError("位号重复 " + ref)
        k = ref[0] if ref[0] not in "UX" else "T"
        if k == "T" and f and f[-1].upper() == "741":
            k = "A"
        n = len(PIN[k])
        nodes = [name(i) for i in f[:n]]
        if len(nodes) != n or len(f) <= n:
            raise ValueError(f"{ref} 需要 {n} 个节点和参数")
        if len(set(nodes)) < 2:
            raise ValueError(ref + " 的全部引脚短接")
        pars = " ".join(f[n:]).strip()
        vals = {}
        if k in ("R", "C"):
            val = num(pars)
            if not (1e-15 <= val <= 1e12):
                raise ValueError("阻容值须为有效正数")
            if pars.endswith("M"):
                self.notes.append(ref + " 的 M 按毫解释，兆请用 meg")
            vals = {1: (val, eng(val))}
        elif k == "V":
            sin = re.fullmatch(r"SIN\s*\(([^()]+)\)", pars, re.I)
            if sin:
                a = list(map(num, re.split(r"[\s,]+", sin[1].strip())))
                if len(a) != 3 or not (
                    0 < a[1] <= 100000 and 0 < a[2] <= 1e9 and abs(a[0]) <= 100000
                ):
                    raise ValueError("请用 SIN(偏置 峰值 频率)，峰值和频率须为正")
                k = "VS"
                vals = {i: (v, eng(v)) for i, v in zip((3, 1, 5), a)}
                self.freq.append(a[2])
            else:
                v = num(re.sub(r"^dc\s+", "", pars, flags=re.I))
                if abs(v) > 100000:
                    raise ValueError("电源电压超出范围")
                vals = {1: (v, eng(v))}
        elif pars.upper() != dict(A="741", D="1N4148", Q="2N2222A", T="LMC555CN")[k]:
            raise ValueError(
                "此器件仅支持 "
                + dict(A="741", D="1N4148", Q="2N2222A", T="LMC555CN")[k]
            )
        if ref in POWER:
            if k != "V" or nodes != [ref.lower(), "0"]:
                raise ValueError("电源符号写法为 VDD vdd 0 12 或 VSS vss 0 -12")
            self.parts[ref] = Part(ref, ref, {ref: ref.lower()}, vals)
            self.ends[ref.lower()].append(ref)
            return
        self.parts[ref] = Part(k, ref, dict(zip(PIN[k], nodes)), vals)
        for n in nodes:
            self.ends[n].append(ref)

    def validate(self):
        if not 2 <= len(self.parts) <= 48:
            raise ValueError("每张图需要 2 至 48 个器件")
        if "0" not in self.ends:
            raise ValueError("缺少参考地 0")
        if not any(p.kind in ("V", "VS", *POWER) for p in self.parts.values()):
            raise ValueError("缺少激励源 V")
        for n, refs in self.ends.items():
            if len(refs) < 2 and n != "0":
                raise ValueError(f"悬空节点 {n}，只接到 {refs[0]}")
        # Global sources are referenced to ground. At DC capacitors are open.
        known = {"0"} | {p.ref.lower() for p in self.parts.values() if p.kind in POWER}
        for _ in self.parts:
            for p in self.parts.values():
                if p.kind == "C":
                    continue
                s = set(p.pins.values())
                if known & s:
                    known |= s
        if set(self.ends) - known:
            raise ValueError(
                "断开电容后节点没有直流参考路径 " + str(sorted(set(self.ends) - known))
            )
        if not self.probes:
            self.probes = [
                "out" if "out" in self.ends else next(n for n in self.ends if n != "0")
            ]
        if len(self.probes) > 6 or len(set(self.probes)) != len(self.probes):
            raise ValueError("请选 1 至 6 个不同的电压探针")
        for n in self.probes:
            if n not in self.ends or n == "0":
                raise ValueError("测点不存在或为地 " + n)
        for n in self.hints:
            if n not in self.probes:
                raise ValueError(".tap 需要对应 .probe " + n)
        if not 0 <= self.settle <= self.duration * (1 - 10 / self.samples):
            raise ValueError("稳态统计至少要保留 10 个点")
        for c in self.checks:
            if c["node"] not in self.probes or (
                c["other"] and c["other"] not in self.probes
            ):
                raise ValueError(".expect 的节点必须加入 .probe")
        levels = {"0": 0.0}
        sources = {}
        groups = {n: {n} for n in self.ends}
        for p in self.parts.values():
            if p.kind in ("V", "VS", *POWER):
                ends = frozenset(
                    [p.kind.lower(), "0"] if p.kind in POWER else p.pins.values()
                )
                if ends in sources:
                    raise ValueError(
                        f"理想电压源并联 {sources[ends]} 与 {p.ref}，请检查是否重复供电"
                    )
                sources[ends] = p.ref
                a, b = ends
                if b in groups[a]:
                    raise ValueError("理想电压源构成闭合回路，请检查 " + p.ref)
                combined = groups[a] | groups[b]
                for node in combined:
                    groups[node] = combined
            if p.kind in POWER:
                levels[p.kind.lower()] = p.values[1][0]
            if p.kind == "V" and p.pins["2"] == "0":
                levels[p.pins["1"]] = p.values[1][0]
            if p.kind == "V" and p.pins["1"] == "0":
                levels[p.pins["2"]] = -p.values[1][0]
        for p in self.parts.values():
            if p.kind not in ("A", "T"):
                continue
            hi, lo = (
                p.pins[i] for i in (("VS+", "VS-") if p.kind == "A" else ("VCC", "GND"))
            )
            if hi == lo or (hi in levels and lo in levels and levels[hi] <= levels[lo]):
                raise ValueError(p.ref + " 供电极性错误，正电源电位须高于负电源")
            if hi not in levels or lo not in levels:
                self.notes.append(p.ref + " 供电电位未知，请加探针核对")
        for node, v in levels.items():
            if node in self.probes:
                for metric in ("min", "max"):
                    tol = max(1e-6, abs(v) * 1e-5)
                    self.checks.append(
                        dict(
                            node=node,
                            metric=metric,
                            other=None,
                            low=v - tol,
                            high=v + tol,
                        )
                    )
        if self.freq and self.duration * max(self.freq) > self.samples / 20:
            raise ValueError("采样不足，每个正弦周期至少需要 20 个点")
        if self.pos.keys() - self.parts.keys():
            raise ValueError(
                "定位了不存在的器件 " + str(self.pos.keys() - self.parts.keys())
            )
        if self.pos and self.parts.keys() - self.pos.keys():
            raise ValueError(
                "未定位 " + ", ".join(sorted(self.parts.keys() - self.pos.keys()))
            )
        self.ladder = not self.pos
        for rail, _, _ in self.rails:
            if rail not in self.parts or self.ladder:
                raise ValueError("重复电源符号须先定义并定位 " + rail)
        for net, points in self.ports.items():
            if (
                self.ladder
                or net not in self.ends
                or net == "0"
                or net.upper() in POWER
                or net.upper() in self.parts
            ):
                raise ValueError("同页连接器需要手工布局及已有的独立信号网名 " + net)
            if len(points) < 2 or len(set(points)) != len(points):
                raise ValueError("同页连接器必须在不同位置成组使用 " + net)
        if self.ladder:
            self.auto()

    def auto(self):
        # Physical placement for a chain, including parallel shunts on each tap.
        left = [
            p
            for p in self.parts.values()
            if p.kind in ("V", "VS") and p.pins["2"] == "0"
        ]
        if len(left) != 1 or any(
            p.kind not in ("V", "VS", "C", "R", "D") for p in self.parts.values()
        ):
            raise ValueError("复杂拓扑请给每个器件加 .place 定位，或用 AI 生成布局")
        src = left[0]
        self.pos[src.ref] = (12, 34, 1, None)
        pending = [p for p in self.parts.values() if p != src]
        net = src.pins["1"]
        x = 12
        while pending:
            choices = [p for p in pending if net in p.pins.values()]
            shunts = [p for p in choices if "0" in p.pins.values()]
            series = [p for p in choices if p not in shunts]
            if len(series) > 1 or not choices:
                raise ValueError("该拓扑有并行信号路径，请用 .place 指定布局")
            for j, p in enumerate(shunts):
                if x == 12 or j:
                    x += 18
                inv = p.pins.get("1", p.pins.get("A")) == "0"
                self.pos[p.ref] = (
                    x,
                    34 + (6 if p.kind == "D" else 5) * inv,
                    3 if inv else 1,
                    None,
                )
                pending.remove(p)
            if series:
                p = series[0]
                inv = p.pins.get("1", p.pins.get("A")) != net
                self.pos[p.ref] = (
                    x + 13 + (6 if p.kind == "D" else 5) * inv,
                    19,
                    2 if inv else 0,
                    None,
                )
                pending.remove(p)
                net = next(z for z in p.pins.values() if z != net)
                x += 32
        shift = max(0, (76 - x - 16) // 2)
        self.pos = {
            k: (i + shift, j, r, label) for k, (i, j, r, label) in self.pos.items()
        }
        self.maxx = max(76, x + shift + 16)
        self.maxy = 62
        if self.maxx > 260:
            raise ValueError("级数过多，请手工分行定位")

    def build(self):
        d = Drawing()
        for el in d.diagram.find("CircPrefs/CIITCircuitPrefs/Settings"):
            key = el.get("Key")[4:]
            values = {
                "Grid ON": "0",
                "Show Node Names": "0",
                "Sheet Width": 9 * self.maxx,
                "Sheet Height": 9 * self.maxy,
                "Sheet Width In Inch": 9 * self.maxx / 96,
                "Sheet Height In Inch": 9 * self.maxy / 96,
                "Sheet Size": "Custom",
            }
            if key in values:
                el[0].set("Value", ASC + str(values[key]))
        obstacles = set()
        bodies = set()
        labels = set()

        def box(x, y, r, b):
            return {(i, j) for i in range(x, r + 1) for j in range(y, b + 1)}

        placements = [(k, self.pos[k]) for k in self.parts]
        placements.extend((rail, (x, y, 1, None)) for rail, x, y in self.rails)
        for k, (x, y, r, label) in placements:
            p = self.parts[k]
            t = p.kind
            if t in POWER:
                r = 2 if t in ("VSS", "VEE") else 0
                left, top, right, bottom, default = (
                    (-2, 0, 2, 2, (3, 1)) if r else (-2, -2, 2, 0, (3, -4))
                )
            elif t in ("V", "VS", "Q", "T", "A"):
                if r not in (0, 1):
                    raise ValueError("电源、三极管、741 和 555 请用 v 方向")
                r = 0
                left, top, right, bottom, default = {
                    "V": (-2, 0, 2, 4, (3, 0)),
                    "VS": (-2, 0, 2, 6, (3, -1)),
                    "A": (-6, -6, 6, 6, (7, -6)),
                    "Q": (-3, -4, 1, 4, (2, -2)),
                    "T": (-6, -9, 6, 9, (7, -11)),
                }[t]
            else:
                span = 6 if t == "D" else 5
                dx, dy = [(span, 0), (0, span), (-span, 0), (0, -span)][r]
                left, top, right, bottom = (
                    min(0, dx) - int(not dx),
                    min(0, dy) - int(not dy),
                    max(0, dx) + int(not dx),
                    max(0, dy) + int(not dy),
                )
                default = (left + 3, top + 1) if dy else (left, top - 4)
            label = label or default
            partbox = box(x + left, y + top, x + right, y + bottom)
            lx, ly = x + label[0], y + label[1]
            width = max(
                len(k),
                {"V": 6, "VS": 10, "Q": 8, "D": 6, "T": 10}.get(
                    t, len(p.values.get(1, ("", ""))[1]) + 2
                ),
            )
            lb = box(lx, ly, lx + width - 1, ly + (7 if t == "VS" else 3))
            if partbox & obstacles or lb & obstacles or lb & partbox:
                raise ValueError("器件或标注重叠，请调整 .place " + k)
            if any(
                not (4 <= i <= self.maxx - 4 and 4 <= j <= self.maxy - 5)
                for i, j in partbox | lb
            ):
                raise ValueError("器件超出图框 " + k)
            obstacles |= partbox | lb
            bodies |= partbox
            labels |= lb
            d.part(t, k, p.pins, (x, y), p.values, r, label)
        g = [pt for pt, (net, _) in d.connect.items() if net == "0"]
        gx = int(median(x for x, y in g))
        gy = max(max(y for x, y in bodies | labels) + 10, self.maxy - 14)
        if not self.grounds and gy > self.maxy - 7:
            raise ValueError("图纸下方需要留出地线空间")
        self.g = (gx, gy)
        d.grounds = self.grounds or [self.g]
        if self.ladder and not self.manual:
            d.grounds = [(x, 49) for x, y in g]
        for x, y in d.grounds:
            gb = box(x - 1, y, x + 1, y + 2)
            if gb & obstacles or not (
                5 <= x <= self.maxx - 5 and 4 <= y <= self.maxy - 6
            ):
                raise ValueError("地符号超出图纸或与器件重叠")
            d.part("G", "0", {"1": "0"}, (x, y))
            obstacles |= gb
        for net, points in self.ports.items():
            half = max(2, (len(net) + 2) // 2)
            for x, y in points:
                area = box(x - half, y - 4, x + half, y)
                if area & obstacles or not (
                    4 + half <= x <= self.maxx - 4 - half and 8 <= y < self.maxy - 5
                ):
                    raise ValueError("同页连接器超出图纸或与器件重叠 " + net)
                d.port(net, (x, y))
                obstacles |= area
        router = Router(d, obstacles, self.maxx, self.maxy)
        manual = self.manual.copy()
        if self.ladder and not manual:
            if self.grounds:
                raise ValueError("指定接地位置时请同时通过 .place 定位器件")
            manual.extend(("0", [pt, (pt[0], 49)]) for pt in g)
            for net, pp in router.pins.items():
                if net == "0":
                    continue
                xs = [x for x, y in pp]
                if max(xs) != min(xs):
                    manual.append((net, [(min(xs), 19), (max(xs), 19)]))
                manual.extend((net, [pt, (pt[0], 19)]) for pt in pp if pt[1] != 19)
        self.paths = router.route(manual, self.probes, self.hints)
        self.crossings = router.crossings
        self.quality = score(d.root)
        require(self.quality)
        self.d = d
        return d


DIR = [(1, 0), (0, 1), (-1, 0), (0, -1)]


def plus(p, q):
    return p[0] + q[0], p[1] + q[1]


def dist(p, q):
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


def expand(pts):
    yield pts[0]
    for (x, y), (u, v) in zip(pts, pts[1:]):
        if (x == u) == (y == v):
            raise ValueError("只支持非零长度的水平或竖直走线")
        dx, dy = (u > x) - (u < x), (v > y) - (v < y)
        while (x, y) != (u, v):
            x += dx
            y += dy
            yield x, y


class Router:
    def __init__(self, d, obs, w, h):
        self.d = d
        self.obs = obs
        self.w = w
        self.h = h
        self.graph = defaultdict(lambda: defaultdict(set))
        self.used = defaultdict(set)
        self.pins = defaultdict(list)
        self.crossings = 0
        self.keepout = set()
        for p, (net, _) in d.connect.items():
            self.pins[net].append(p)
        for p in self.obs:
            for dr in DIR:
                self.keepout.add(plus(p, dr))

    def add(self, net, path):
        g = self.graph[net]
        for a, b in zip(path, path[1:]):
            g[a].add(b)
            g[b].add(a)
            self.used[a].add(net)
            self.used[b].add(net)

    def run(self, net, start, targets):
        g = self.graph[net]
        targets = set(targets)
        seq = count()
        queue = [(0, 0, next(seq), start, None, [])]
        seen = {}
        while queue:
            _, cost, _, p, last, prefix = heappop(queue)
            if (p, last) in seen:
                continue
            seen[p, last] = cost
            path = prefix + [p]
            if p in targets and p != start:
                return path
            for dr in DIR:
                if last and dr == (-last[0], -last[1]):
                    continue
                q = plus(p, dr)
                if not (4 <= q[0] < self.w - 4 and 4 <= q[1] < self.h - 4):
                    continue
                if q in self.obs and q not in targets:
                    continue
                if q in g and q not in targets:
                    continue
                if (q, dr) in seen:
                    continue
                if self.used.get(q, set()) - {net}:
                    continue
                near = 2 if q in self.keepout and q not in targets else 0
                score = cost + 5 + near + (39 if last and last != dr else 0)
                if q in targets and q in g:
                    if len(g[q]) >= 3:
                        score += 45
                    if len(g[q]) == 2 and not straight(q, g[q]):
                        score += 12
                # Only use a distance bound for a single target.
                if len(targets) == 1:
                    heuristic = 5 * dist(q, next(iter(targets)))
                else:
                    heuristic = 0
                heappush(queue, (score + heuristic, score, next(seq), q, dr, path))
        raise ValueError(f"无法为 {net} 走线，请增加器件间距或调整定位")

    def route(self, manual, probes, hints):
        for net, pts in manual:
            if net not in self.pins:
                raise ValueError("未知网络 " + net)
            if any(not (4 <= x < self.w - 4 and 4 <= y < self.h - 4) for x, y in pts):
                raise ValueError("导线超出图框")
            path = list(expand(pts))
            if any(self.used.get(p, set()) - {net} for p in path):
                raise ValueError("指定导线与其他网络交叉，请重排或用 .port 分区 " + net)
            if any(p in self.obs and p not in self.pins[net] for p in path):
                raise ValueError("指定导线经过器件或文字 " + net)
            self.add(net, path)
        order = sorted(self.pins, key=lambda n: (n == "0", -len(self.pins[n]), n))
        for net in order:
            g = self.graph[net]
            todo = [p for p in self.pins[net] if p not in g]
            if net == "0" and len(self.d.grounds) > 1:
                # Pair unused local ground symbols with nearby ground pins first.
                for symbol in self.d.grounds:
                    if symbol not in todo:
                        continue
                    pins = [q for q in todo if q not in self.d.grounds]
                    if not pins:
                        raise ValueError("存在没有对应端子的地符号 " + str(symbol))
                    target = min(pins, key=lambda q: dist(symbol, q))
                    self.add(net, self.run(net, symbol, [target]))
                    todo.remove(symbol)
                    todo.remove(target)
            if net in self.d.on_page:
                for pt in self.d.on_page[net]:
                    if pt in todo or (pt[0], pt[1] + 1) not in g[pt]:
                        raise ValueError(
                            "请用 .wire 从同页连接器向下接到本区支路 " + net
                        )
            if not g:
                if len(todo) < 2:
                    raise ValueError("无法布线，网络端点不足 " + net)
                a, b = min(
                    ((a, b) for a in todo for b in todo if a != b),
                    key=lambda ab: dist(*ab),
                )
                self.add(net, self.run(net, a, [b]))
                todo.remove(a)
                todo.remove(b)
            while todo:
                targets = [
                    t
                    for t in g
                    if t not in self.obs and len(g[t]) < 4 and len(self.used[t]) == 1
                ]
                if not targets:
                    raise ValueError("网络没有分支空间 " + net)
                s = min(todo, key=lambda p: min(dist(p, t) for t in targets))
                self.add(net, self.run(net, s, targets))
                todo.remove(s)
            reached = set()
            stack = [next(iter(g))]
            if net == "0":
                stack = list(self.d.grounds)
            if net in self.d.on_page or len(self.d.rails.get(net, [])) > 1:
                stack = list(self.d.on_page.get(net) or self.d.rails[net])
                for pt in stack:
                    island = set()
                    search = [pt]
                    while search:
                        pos = search.pop()
                        if pos not in island:
                            island.add(pos)
                            search.extend(g[pos])
                    if len(island.intersection(stack)) != 1 or not island.intersection(
                        set(self.pins[net]) - set(stack)
                    ):
                        raise ValueError(
                            "每处同页连接器或重复电源符号须接独立的本地器件支路 " + net
                        )
            while stack:
                p = stack.pop()
                if p in reached:
                    continue
                reached.add(p)
                stack.extend(g[p])
            if len(reached) != len(g):
                raise ValueError("指定走线未连成一体 " + net)
            if any(len(g[p]) != 1 for p in self.pins[net]) or any(
                len(g[p]) == 1 and p not in self.pins[net] for p in g
            ):
                raise ValueError("导线端点悬空或多个端点重合 " + net)
        result = []
        for net, g in self.graph.items():
            for p, ns in g.items():
                if len(self.used[p]) > 1 and not straight(p, ns):
                    raise ValueError("交叉位置存在转角或多路连接 " + net)
            # Split at junctions, collapse straight runs between corners.
            done = set()
            for start in sorted(g):
                if len(g[start]) == 2:
                    continue
                for q in sorted(g[start]):
                    if (start, q) in done:
                        continue
                    pts = [start]
                    p = start
                    while True:
                        done.update(((p, q), (q, p)))
                        if len(g[q]) != 2:
                            pts.append(q)
                            break
                        if not straight(q, g[q]):
                            pts.append(q)
                        p, q = q, next(iter(g[q] - {p}))
                    self.d.wire(net, pts)
                    result.append((net, pts))
            if len(done) != sum(len(v) for v in g.values()):
                raise ValueError("无法解析环形导线 " + net)
        self.crossings = sum(len(v) > 1 for v in self.used.values())
        occupied = set(self.used) | self.obs
        probe_pos = {}
        for net in probes:
            g = self.graph[net]
            options = []
            for p, ns in g.items():
                x, y = p
                if not straight(p, ns) or len(self.used[p]) != 1:
                    continue
                horizontal = (x + 1, y) in ns
                if y < 8 or x < 9 or x > self.w - 5:
                    continue
                # The native probe icon extends four cells above and left of its tip.
                bbox = {(i, j) for i in range(x - 4, x) for j in range(y - 4, y)}
                if bbox & occupied:
                    continue
                if net in hints and hints[net] != p:
                    continue
                clearance = min(
                    (dist(p, q) for q in g if not straight(q, g[q])), default=9
                )
                options.append(((horizontal, min(clearance, 6), x, -y), p, bbox))
            if not options:
                raise ValueError(
                    "探针没有足够空间 " + net + "，请移动相邻器件或调整 .tap"
                )
            _, pos, bb = max(options, key=lambda t: t[0])
            self.d.probe(net, pos)
            probe_pos[net] = pos
            occupied |= bb
        # Place net names in free space alongside a straight segment. Keep the
        # native node text associated with all branches of its own network.
        for node in sorted(self.graph, key=lambda k: (k not in probes, k)):
            label = self.d.texts[node][0]
            g = self.graph[node]
            choices = []
            width = max(3, len(node) + 1)
            for (x, y), adj in g.items():
                if not straight((x, y), adj):
                    continue
                horiz = (x + 1, y) in adj
                for side in (-1, 1):
                    left = (
                        x - width // 2 if horiz else (x + 1 if side == 1 else x - width)
                    )
                    top = (y - 3 if side == -1 else y + 1) if horiz else y - 1
                    if (
                        left < 4
                        or left + width > self.w - 4
                        or top < 4
                        or top + 3 > self.h - 4
                    ):
                        continue
                    area = {
                        (i, j)
                        for i in range(left, left + width)
                        for j in range(top, top + 3)
                    }
                    if occupied & area:
                        continue
                    room = min(
                        (dist((x, y), q) for q in g if not straight(q, g[q])), default=5
                    )
                    close = (
                        node in probe_pos
                        and horiz
                        and y == probe_pos[node][1]
                        and 0 <= probe_pos[node][0] - (left + width - 1) <= 3
                    )
                    choices.append(
                        (
                            (horiz, side == -1, close, min(room, 10), -y, -x),
                            left,
                            top,
                            area,
                        )
                    )
            if (
                not choices
                or node == "0"
                or node in self.d.on_page
                or (node.upper(), node.upper()) in self.d.placed
            ):
                label.set("Hidden", "1")
                label.set("Output", "")
                if node != "0":
                    self.d.texts[node][0].set("Transformer-M20", "-200")
                continue
            _, x, y, area = max(choices, key=lambda c: c[0])
            label.set("Output", ASC + node)
            label.set("Transformer-M20", str(x * 9))
            label.set("Transformer-M21", str(y * 9))
            occupied |= area
        return result


def straight(p, ns):
    return len(ns) == 2 and (
        all(t[0] == p[0] for t in ns) or all(t[1] == p[1] for t in ns)
    )
