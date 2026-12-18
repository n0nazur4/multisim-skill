"""Measurements on the actual COM samples. Plotting is optional."""

import csv
import math
from statistics import StatisticsError, correlation, median


def read(folder):
    with (folder / "wave.csv").open(encoding="utf8", newline="") as f:
        r = csv.reader(f)
        labels = next(r)
        cols = list(zip(*(list(map(float, row)) for row in r)))
    if len(labels) != len(cols) or len(set(labels)) != len(labels) or len(cols) < 2:
        raise ValueError("波形列数或名称异常")
    return cols[0], dict(zip(labels[1:], cols[1:]))


def analyze(folder, settle, checks):
    t, signals = read(folder)
    first = next(i for i, x in enumerate(t) if x >= settle - 1e-8 * t[1])
    t = t[first:]
    stats = {}
    for label, ys in signals.items():
        y = ys[first:]
        lo = min(y)
        hi = max(y)
        threshold = lo + (hi - lo) / 2
        crossings = []
        falling = []
        if hi - lo > 1e-9 * max(abs(hi), abs(lo), 1):
            for i in range(1, len(y)):
                if (y[i - 1] < threshold) != (y[i] < threshold):
                    edges = crossings if y[i] >= threshold else falling
                    edges.append(
                        t[i - 1]
                        + (t[i] - t[i - 1]) * (threshold - y[i - 1]) / (y[i] - y[i - 1])
                    )
        freq = duty = spread = None
        if len(crossings) >= 3:
            periods = [b - a for a, b in zip(crossings, crossings[1:])]
            period = median(periods)
            if period > 0:
                freq = 1 / period
                spread = (max(periods) - min(periods)) / period
                falling = [v for v in falling if crossings[0] < v < crossings[-1]]
                if len(falling) == len(periods):
                    duty = median(
                        (v - a) / p for v, a, p in zip(falling, crossings, periods)
                    )
        stats[label] = dict(
            min=lo,
            max=hi,
            vpp=hi - lo,
            mean=math.fsum(y) / len(y),
            frequency=freq,
            duty=duty,
            period_spread=spread,
            periods=max(0, len(crossings) - 1),
        )
    verdicts = []
    for c in checks:
        node, other, m = c["node"], c["other"], c["metric"]
        if m == "corr":
            try:
                v = correlation(signals[node][first:], signals[other][first:])
            except StatisticsError:
                v = None
        elif m == "ratio":
            ref = stats[other]["vpp"]
            v = stats[node]["vpp"] / ref if ref > 1e-12 else None
        else:
            v = stats[node][m]
        passed = v is not None and c["low"] <= v <= c["high"]
        verdicts.append(dict(**c, actual=v, passed=passed))
    return stats, verdicts


def plot(folder, info):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mt
    from matplotlib.font_manager import fontManager

    families = {f.name for f in fontManager.ttflist}
    font = next(
        (
            n
            for n in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "SimSun")
            if n in families
        ),
        "DejaVu Sans",
    )
    plt.rcParams.update(
        {"font.family": font, "axes.unicode_minus": False, "font.size": 10}
    )
    t, y = read(folder)
    duration = info["duration"]
    unit, scale = next(
        (u, s)
        for u, s in [("s", 1), ("ms", 1e3), ("μs", 1e6), ("ns", 1e9)]
        if duration * s >= 0.99
    )
    t = [i * scale for i in t]
    colors = ["#1462AD", "#00836D", "#AE5611", "#674AB1", "#AA3A52", "#247185"]
    n = len(y)
    height = 1.38 + n * 1.86
    fig, axes = plt.subplots(
        n, 1, figsize=(10.4, height), sharex=True, squeeze=False, facecolor="white"
    )
    fig.subplots_adjust(
        left=0.095,
        right=0.971,
        top=1 - 0.99 / height,
        bottom=0.58 / height,
        hspace=0.49,
    )
    head = "#162B45"
    fig.text(
        0.032, 1 - 0.33 / height, info["title"], size=15, weight="bold", color=head
    )
    fig.text(
        0.966,
        1 - 0.31 / height,
        "MULTISIM   /   TRANSIENT",
        size=10,
        ha="right",
        color="#5A7089",
        weight="bold",
    )
    settle = info.get("settle", 0)
    summary = f"瞬态仿真    ·    每路 {len(t):,} 点    ·    采样间隔 {1e6 * duration / len(t):.5g} μs    ·    统计区间 {settle * scale:g}–{duration * scale:g} {unit}"
    fig.text(0.033, 1 - 0.595 / height, summary, size=9.5, color="#526782")
    for i, (key, series) in enumerate(y.items()):
        ax = axes[i][0]
        color = colors[i % len(colors)]
        ax.set_facecolor("#F7FAFD")
        if settle:
            ax.axvspan(0, settle * scale, color="#E7EDF3", lw=0)
        ax.grid(True, color="#DCE5EF", lw=0.65)
        ax.set_axisbelow(True)
        ax.set_xlim(0, duration * scale)
        r = info["signals"][key]
        if r["vpp"] < max(1, abs(r["mean"])) * 1e-9:
            pad = max(
                0.05,
                0.05 * abs(r["mean"]),
                max(abs(v - r["mean"]) for v in series) * 1.1,
            )
            ax.set_ylim(r["mean"] - pad, r["mean"] + pad)
        else:
            ax.margins(y=0.1)
        ax.plot(t, series, color=color, lw=1.6)
        ax.set_title(key, loc="left", color=color, weight="bold", fontsize=11, pad=7)
        freq = r["frequency"]
        label = f"{r['min']:.4g} 至 {r['max']:.4g} V   ·   {r['vpp']:.5g} Vpp"
        if freq:
            label += f"   ·   {freq:,.5g} Hz"
        ax.set_title(label, loc="right", color=head, size=9.5, pad=7)
        ax.yaxis.set_major_locator(mt.MaxNLocator(5, min_n_ticks=3))
        ax.set_ylabel("V", rotation=0, labelpad=10, color="#4D657F")
        ax.tick_params(colors="#4D657F", labelsize=9, length=0, pad=6)
        for spine in ax.spines.values():
            spine.set_visible(False)
    axes[-1][0].set_xlabel(f"时间  ({unit})", color="#4D657F", labelpad=5)
    fig.savefig(folder / "wave.png", dpi=165)
    plt.close(fig)
