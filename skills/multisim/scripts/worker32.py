"""Runs only in the x86 interpreter. A COM failure never shares a process with the calling process."""

import csv
import json
import math
import sys
import time
import traceback
from pathlib import Path

import win32com.client


def run():
    wd = Path.cwd()
    cfg = json.loads(Path("request.json").read_text("utf8"))

    def stage(s):
        Path("stage.txt").write_text(s, encoding="utf8")
        print(s, flush=True)

    stage("连接 Multisim")
    app = win32com.client.Dispatch("MultisimInterface.MultisimApp")
    app.Connect()
    try:
        if cfg.get("blank"):
            doc = app.NewFile()
            doc.SaveAs(str(wd / "empty.ms14"))
            return
        stage("打开图纸")
        c = app.OpenFile(str(wd / "circuit.ms14"))
        stage("回读元件与网络")
        refs = list(c.EnumComponents(0) or ())
        c.ReportNetlist(False, 1, str(wd / "nets.csv"))
        c.GetCircuitImage(0, str(wd / "native.png"))
        outputs = list(c.EnumOutputs(1) or ())
        values = {}
        for key, expected in cfg.get("values", {}).items():
            v = c._oleobj_.InvokeTypes(28, 0, 2, (5, 0), ((8, 1),), key)
            values[key] = v
            if not math.isclose(v, expected, rel_tol=2e-6, abs_tol=1e-20):
                raise ValueError(f"{key} 回读值 {v} 与设定值 {expected} 不符")
        info = dict(refs=refs, outputs=outputs, values=values)
        Path("readback.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8"
        )
        if "pins" in cfg:
            if sorted(
                k for k in cfg["pins"] if k not in ("VDD", "VSS", "VCC", "VEE")
            ) != sorted(refs):
                raise ValueError("元件列表与设计不一致 " + str(refs))
            found = {}
            rails = dict(cfg.get("rails", {}))
            with open("nets.csv", encoding="utf8", errors="replace", newline="") as f:
                rows = csv.reader(f)
                next(rows)
                for row in rows:
                    if len(row) < 4:
                        continue
                    net, _, part, pin = row[:4]
                    if part in cfg["pins"]:
                        if part in rails:
                            if part != pin or part != net.upper():
                                raise ValueError("电源符号接线异常 " + part)
                            rails[part] -= 1
                            found[part, pin] = net.lower()
                            continue
                        if (part, pin) in found:
                            raise ValueError("重复的引脚 " + part + "." + pin)
                        found[part, pin] = net.lower()
                    elif net != "0":
                        raise ValueError("意外的元件 " + part)
            if any(rails.values()):
                raise ValueError("电源符号数量不符 " + str(rails))
            expected = {
                (k, pin): net for k, p in cfg["pins"].items() for pin, net in p.items()
            }
            if found != expected:
                diff = [
                    (k, expected.get(k), found.get(k))
                    for k in set(expected) | set(found)
                    if expected.get(k) != found.get(k)
                ]
                raise ValueError("Multisim 网络回读不一致 " + str(diff[:5]))
        stage("图纸回读通过")
        if cfg.get("inspect"):
            return
        labels = cfg.get("probes") or {o: o for o in outputs}
        if set(outputs) != set(labels) or not outputs:
            raise ValueError("未找到匹配的电压探针 " + str(outputs))
        count = cfg["samples"]
        timebase = cfg["duration"]
        rate = count / timebase
        stage("运行瞬态仿真")
        for k in labels:
            c.SetOutputRequest(k, 1, rate, count, False)
        c.RunSimulation(timebase * 1.01, False)
        limit = time.monotonic() + cfg.get("probe_timeout", 255)
        while not all(
            c._oleobj_.InvokeTypes(12, 0, 2, (11, 0), ((8, 1),), k) for k in labels
        ):
            if time.monotonic() > limit:
                raise TimeoutError("等待探针超时，请减小时长或检查参数")
            time.sleep(0.03)
        stage("校验采样点")
        cols = []
        for k in labels:
            data, mode = c._oleobj_.InvokeTypes(
                13, 0, 1, (24, 0), ((8, 1), (16396, 2), (16387, 2)), k
            )
            if (
                mode != 1
                or len(data) < 2
                or len(data[0]) != count
                or len(data[1]) != count
            ):
                raise ValueError(f"{k} 返回不完整，要求 {count} 个点")
            times, ys = data[:2]
            if any(not math.isfinite(y) for y in ys):
                raise ValueError(k + " 含非有限值")
            if any(
                not math.isfinite(t)
                or abs(t - i / rate) > 0.005 / rate
                or (i and t <= times[i - 1])
                for i, t in enumerate(times)
            ):
                raise ValueError(k + " 采样时间间隔异常")
            if not cols:
                cols.append(times)
            cols.append(ys)
        with open("wave.csv", "w", encoding="utf8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time_s", *labels.values()])
            w.writerows(zip(*cols))
        stage("采样完成")
    finally:
        app.Disconnect()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    try:
        run()
    except Exception as e:
        Path("failure.txt").write_text(str(e), encoding="utf8")
        traceback.print_exc()
        sys.exit(1)
