"""CLI entry point for native NI Multisim 14.3 drawings and simulation."""

import argparse
import datetime
import importlib.util
import json
import subprocess
import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf8")


def doctor():
    import struct

    from engine import EX, PY32
    from msfile import pack, unpack

    msg = dict(
        python=sys.executable,
        bits=8 * struct.calcsize("P"),
        py32=str(PY32),
        codec=unpack(pack(b"NI14" * 301000)) == b"NI14" * 301000,
        examples=len(list(EX.glob("*.mai"))),
        plot=bool(importlib.util.find_spec("matplotlib")),
    )
    code = "import pythoncom,win32com.client,struct;assert struct.calcsize('P')==4;print(pythoncom.MakeIID('MultisimInterface.MultisimApp'))"
    if not PY32.exists():
        raise RuntimeError("请设置 MULTISIM_PY32 指向装有 pywin32 的 32 位 python.exe")
    r = subprocess.run(
        [str(PY32), "-c", code],
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if r.returncode:
        raise RuntimeError(
            "32 位 Python、pywin32 或 Multisim COM 注册检查失败\n"
            + r.stderr.decode("utf8", "replace")
        )
    from parts import inventory

    msg["parts"] = inventory()
    msg["com"] = r.stdout.decode().strip()
    if not msg["codec"]:
        raise ValueError("压缩往返失败")
    return msg


def main():
    parser = argparse.ArgumentParser(
        description="生成、检查并仿真 Multisim 14.3 原生图纸"
    )
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("doctor", help="检查 Python、COM 注册和编解码器")
    setup = subs.add_parser("setup", help="从本地示例建立私有元件缓存")
    setup.add_argument("--samples", type=Path, help="NI 14.3 samples 文件夹")
    setup.add_argument(
        "--source",
        action="append",
        type=Path,
        default=[],
        help="补充本地元件的 .ms14，可以多次使用",
    )
    setup.add_argument("--empty", type=Path, help="本地空白单页工程，可省略")
    subs.add_parser("examples", help="列出内置电路")
    audit = subs.add_parser("audit", help="离线检查图纸是否有排版问题和占位电阻")
    audit.add_argument("source", type=Path)
    publish = subs.add_parser("export", help="仅导出通过检查并已查看原生截图的运行结果")
    publish.add_argument("folder", type=Path)
    publish.add_argument("-o", "--out", type=Path, required=True, help="新的成品目录")
    publish.add_argument(
        "--reviewed",
        action="store_true",
        required=True,
        help="已查看原生图并确认布局与器件合格",
    )
    for k, h in [
        ("check", "检查连接、布局、探针并显示引脚坐标"),
        ("build", "生成 .ms14，离线校验压缩"),
        ("run", "新建并运行瞬态仿真"),
        ("inspect", "用 Multisim 回读 .ms14 或 .mai 并导出原生截图"),
        ("simulate", "在副本上仿真已有 .ms14"),
    ]:
        a = subs.add_parser(k, help=h)
        a.add_argument("source", help="示例名、UTF-8 .mai 或已有 .ms14 路径")
        if k != "check":
            a.add_argument(
                "-o", "--out", type=Path, help="结果父目录，每次自动创建新子目录"
            )
        if k in ("run", "simulate"):
            a.add_argument("--no-plot", action="store_true", help="仅保存 CSV 和统计")
        if k == "simulate":
            a.add_argument("--duration", default="10m", help="秒，可带 SI 前缀")
            a.add_argument("--samples", default=3000, type=int, help="每路点数")
        if k in ("run", "inspect", "build", "check"):
            a.add_argument(
                "--rails", action="store_true", help="在新图中为全局电源增加电压探针"
            )
    a = parser.parse_args()
    if a.cmd == "setup":
        from parts import setup

        return setup(a.samples, a.source, a.empty)
    if a.cmd == "doctor":
        return doctor()
    if a.cmd == "audit":
        from quality import score
        from relayout import parse

        report = score(parse(a.source.read_bytes()))
        if report["status"] == "blocked":
            print(json.dumps(report, ensure_ascii=False, indent=2))
            sys.exit(2)
        return report
    if a.cmd == "export":
        from quality import export

        return export(a.folder, a.out)
    from design import POWER, Design, num
    from engine import EX, RUNS, execute

    if a.cmd == "examples":
        return {
            p.stem: dict(
                title=p.read_text("utf-8-sig").splitlines()[0].lstrip("* "), path=str(p)
            )
            for p in sorted(EX.glob("*.mai"))
        }
    src = Path(a.source)
    if not src.suffix and src.name == a.source and not src.is_file():
        src = EX / (src.name + ".mai")
    if not src.is_file():
        raise ValueError("找不到输入文件 " + str(src))
    out = (getattr(a, "out", None) or RUNS).resolve()

    def notify(s):
        print(s, file=sys.stderr, flush=True)

    if src.suffix.lower() == ".ms14":
        if a.cmd not in ("inspect", "simulate") or getattr(a, "rails", False):
            raise ValueError("现有图纸请使用 inspect 或 simulate。--rails 仅用于新图")
        target, data = execute(
            native=src,
            outdir=out,
            inspect=a.cmd == "inspect",
            duration=num(getattr(a, "duration", "10m")),
            samples=getattr(a, "samples", 3000),
            notify=notify,
            make_plot=not getattr(a, "no_plot", False),
        )
    else:
        if a.cmd == "simulate" or src.suffix.lower() != ".mai":
            raise ValueError("新图请用 .mai，simulate 需要 .ms14")
        text = src.read_text("utf-8-sig")
        plan = Design(text)
        if a.rails:
            rails = [
                k.lower()
                for k in POWER
                if k in plan.parts and k.lower() not in plan.probes
            ]
            if rails:
                import re

                lines = [
                    s
                    for s in text.splitlines()
                    if not re.match(r"^\s*\.(?:end|probe)(?:\s|;|$)", s, re.I)
                ]
                text = (
                    "\n".join(lines)
                    + "\n.probe "
                    + " ".join(plan.probes + rails)
                    + "\n.end\n"
                )
                plan = Design(text)
        if a.cmd in ("check", "build"):
            drawing = plan.build()
            data = dict(
                title=plan.title,
                status="checked",
                quality=plan.quality,
                notes=plan.notes,
                components=len(plan.parts),
                nets=len(plan.ends),
                crossings=plan.crossings,
                wires=len(plan.paths),
                bends=sum(len(p) - 2 for n, p in plan.paths),
                probes=drawing.probes,
                positions={
                    k + "." + p: v for (k, p), v in drawing.placed.items() if k != "0"
                },
                grounds=drawing.grounds,
            )
            if a.cmd == "check":
                return data
            stamp = (
                datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                + "-"
                + uuid.uuid4().hex[:5]
            )
            target = out / stamp
            target.mkdir(parents=True)
            drawing.save(target / "circuit.ms14")
            (target / "source.mai").write_text(text, "utf8")
            data["status"] = "built"
            (target / "result.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
            )
        else:
            target, data = execute(
                text,
                outdir=out,
                inspect=a.cmd == "inspect",
                notify=notify,
                make_plot=not getattr(a, "no_plot", False),
            )
    return dict(folder=str(target), **data)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2, allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(status="failed", error=str(exc)), ensure_ascii=False))
        sys.exit(1)
