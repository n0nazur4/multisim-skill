import ctypes
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from design import Design
from quality import score
from waveform import analyze, plot

ROOT = Path(__file__).resolve().parent
EX = ROOT.parent / "assets" / "examples"


PY32_CONF = (
    Path(os.environ.get("LOCALAPPDATA", Path.home())) / "multisim-skill" / "py32.txt"
)


def python32():
    if override := os.getenv("MULTISIM_PY32"):
        return Path(override)
    import sys

    candidates = [
        ROOT.parent / ".venv32" / "Scripts" / "python.exe",
    ]
    if PY32_CONF.is_file():
        saved = PY32_CONF.read_text("utf8", errors="ignore").strip()
        if saved:
            candidates.append(Path(saved))
    candidates.extend(
        [
            Path(sys.base_prefix).parent / "Python312-32" / "python.exe",
            Path(os.environ.get("LOCALAPPDATA", Path.home()))
            / "Programs/Python/Python312-32/python.exe",
        ]
    )
    if launcher := shutil.which("py"):
        try:
            result = subprocess.run(
                [launcher, "-0p"],
                capture_output=True,
                text=True,
                timeout=8,
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            for row in result.stdout.splitlines():
                if "-32" in row and ":" in row and "python.exe" in row.lower():
                    candidates.append(Path(row[row.rindex(":") - 1 :].strip()))
        except (OSError, subprocess.TimeoutExpired):
            pass
    return next((p for p in candidates if p.is_file()), candidates[0])


PY32 = python32()
RUNS = Path.cwd() / "work" / "multisim-runs"


def call_worker(folder, cfg, notify):
    if not PY32.is_file():
        raise RuntimeError("未找到 32 位 Python，请设置 MULTISIM_PY32")
    timeout = int(os.getenv("MULTISIM_TIMEOUT", "300"))
    if not 60 <= timeout <= 3600:
        raise ValueError("MULTISIM_TIMEOUT 请使用 60 到 3600 之间的整数秒")
    cfg["probe_timeout"] = timeout - 45
    (folder / "request.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf8"
    )
    mutex = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex.CreateMutexW.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(mutex.CreateMutexW(None, False, "Local\\MultisimAI-NI14"))
    if not handle:
        raise RuntimeError("无法创建任务锁")
    state = mutex.WaitForSingleObject(handle, 0)
    if state == 258:
        notify("已有 Multisim 任务，等待其完成")
        state = mutex.WaitForSingleObject(handle, 90000)
    if state not in (0, 128):
        mutex.CloseHandle(handle)
        raise RuntimeError("另一个仿真任务正在运行，请稍后再试")
    try:
        with (folder / "multisim.log").open("wb") as log:
            proc = subprocess.Popen(
                [str(PY32), str(ROOT / "worker32.py")],
                cwd=folder,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            start = time.monotonic()
            previous = ""
            try:
                while proc.poll() is None:
                    if time.monotonic() - start > timeout:
                        raise TimeoutError(
                            "Multisim 超时，已停止本次桥接进程。原文件和此前结果保留。"
                        )
                    try:
                        stage = (folder / "stage.txt").read_text("utf8")
                    except OSError:
                        stage = ""
                    if stage and stage != previous:
                        notify(stage)
                        previous = stage
                    time.sleep(0.12)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(5)
        if proc.returncode:
            error = folder / "failure.txt"
            raise RuntimeError(
                error.read_text("utf8")
                if error.exists()
                else f"Multisim 进程异常退出 {proc.returncode}，详见 multisim.log"
            )
    finally:
        mutex.ReleaseMutex(handle)
        mutex.CloseHandle(handle)


def execute(
    text=None,
    *,
    make_plot=True,
    native=None,
    outdir=None,
    inspect=False,
    duration=0.01,
    samples=3000,
    notify=print,
):
    stamp = (
        datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    )
    info = dict(
        status="pending", id=stamp, notes=[], inspect=inspect, existing=bool(native)
    )
    if native:
        native = Path(native).resolve()
        if native.suffix.lower() != ".ms14" or not native.is_file():
            raise ValueError("请选择本机 .ms14 图纸")
        if not 100 <= samples <= 100000 or not 1e-9 <= duration <= 120:
            raise ValueError("请检查时长和点数")
        cfg = dict(samples=samples, duration=duration, inspect=inspect)
        info.update(title=native.stem)
    else:
        notify("检查电路与布局")
        plan = Design(text)
        d = plan.build()
        cfg = dict(
            samples=plan.samples,
            duration=plan.duration,
            inspect=inspect,
            probes={"V(" + k + ")": v for k, v in d.probes.items()},
            pins={k: p.pins for k, p in plan.parts.items()},
            rails={net.upper(): len(points) for net, points in d.rails.items()},
            values={
                k: p.values[1][0] for k, p in plan.parts.items() if p.kind in ("R", "C")
            },
        )
        info.update(
            title=plan.title,
            quality=plan.quality,
            notes=plan.notes,
            components=len(plan.parts),
            crossings=plan.crossings,
            wires=len(plan.paths),
            bends=sum(len(points) - 2 for _, points in plan.paths),
            nets=len(plan.ends),
            on_page={net: len(points) for net, points in d.on_page.items()},
            pins=sum(len(p.pins) for p in plan.parts.values()),
        )
    result = Path(outdir or RUNS) / stamp
    result.mkdir(parents=True)
    info.update(duration=cfg["duration"], samples=cfg["samples"])

    def record():
        tmp = result / "status.tmp"
        tmp.write_text(
            json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf8",
        )
        tmp.replace(result / "result.json")

    record()
    if not native:
        (result / "source.mai").write_text(text, encoding="utf8")
    try:
        with tempfile.TemporaryDirectory(
            prefix="msai-", ignore_cleanup_errors=True
        ) as scratch:
            wd = Path(scratch)
            if native:
                shutil.copyfile(native, wd / "circuit.ms14")
                try:
                    from relayout import parse

                    xml = (wd / "circuit.ms14").read_bytes()
                    page = parse(xml)
                    info["quality"] = score(page)
                    if info["quality"]["status"] == "blocked":
                        info["notes"].extend(
                            ["旧图仅供诊断，不可交付", *info["quality"]["reasons"]]
                        )
                except Exception as exc:
                    info["quality"] = dict(
                        status="blocked", reasons=["无法读取原生几何信息"]
                    )
                    info["notes"].append("无法离线统计旧图布局 " + str(exc))
            else:
                d.save(wd / "circuit.ms14")
            info["sha256"] = hashlib.sha256(
                (wd / "circuit.ms14").read_bytes()
            ).hexdigest()
            try:
                call_worker(wd, cfg, notify)
            finally:
                for file in wd.iterdir():
                    if file.is_file() and file.suffix in (
                        ".json",
                        ".ms14",
                        ".txt",
                        ".log",
                        ".png",
                        ".csv",
                    ):
                        shutil.copyfile(file, result / file.name)
        if (
            not (result / "native.png").is_file()
            or not (result / "native.png").stat().st_size
            or not (result / "nets.csv").stat().st_size
        ):
            raise ValueError("原生图像或连接表缺失")
        if not inspect:
            info["settle"] = 0 if native else plan.settle
            info["signals"], info["checks"] = analyze(
                result, info["settle"], [] if native else plan.checks
            )
            if make_plot:
                try:
                    plot(result, info)
                except Exception as exc:
                    info["notes"].append("波形图生成失败 " + str(exc))
            failed = [c for c in info["checks"] if not c["passed"]]
            if failed:
                raise ValueError("波形不满足指标 " + str(failed))
            if not info["signals"]:
                raise ValueError("未取得任何波形")
        if (
            hashlib.sha256((result / "circuit.ms14").read_bytes()).hexdigest()
            != info["sha256"]
        ):
            raise ValueError("图纸内容在验证中发生变化")
        info["status"] = (
            "inspected" if inspect else ("verified" if info["checks"] else "sampled")
        )
        info["files"] = {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in result.iterdir()
            if f.name
            in (
                "circuit.ms14",
                "native.png",
                "nets.csv",
                "source.mai",
                "wave.csv",
                "wave.png",
                "readback.json",
            )
        }
    except Exception as e:
        info.update(status="failed", error=str(e))
        record()
        raise RuntimeError(str(e) + "\n诊断目录 " + str(result)) from e
    record()
    return result, info
