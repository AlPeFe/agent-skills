#!/usr/bin/env python3
"""Benchmark determinista de latencia (p50/p95) y memoria RSS (pico y reposo).

Zero external dependencies (Python 3 stdlib only).
Envuelve cualquier comando de inferencia para medir:
- Latencia wall-clock por ejecución (min, media, p50, p95, max en ms).
- RSS pico mediante /proc/<pid>/status + os.wait4 (rusage.ru_maxrss).
- RSS en reposo tras finalizar (0.0 MB si el worker efímero sale limpiamente,
  o lectura real de --idle-pid si se monitoriza un proceso residente).
- Comparación antes/después contra un archivo --compare <baseline.json>.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return round(ordered[lo], 3)
    frac = rank - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 3)


def read_proc_rss_mb(pid: int) -> tuple[float | None, float | None]:
    """Return (vm_rss_mb, vm_hwm_mb) from /proc/<pid>/status on Linux."""
    status_path = Path(f"/proc/{pid}/status")
    try:
        text = status_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None, None

    vm_rss_kb: float | None = None
    vm_hwm_kb: float | None = None
    for line in text.splitlines():
        if line.startswith("VmRSS:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                vm_rss_kb = float(parts[1])
        elif line.startswith("VmHWM:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                vm_hwm_kb = float(parts[1])

    rss_mb = round(vm_rss_kb / 1024.0, 3) if vm_rss_kb is not None else None
    hwm_mb = round(vm_hwm_kb / 1024.0, 3) if vm_hwm_kb is not None else None
    return rss_mb, hwm_mb


def _rusage_maxrss_mb(raw_maxrss: int) -> float:
    # En Linux ru_maxrss viene en KiB; en macOS viene en bytes.
    if sys.platform == "darwin":
        return round(raw_maxrss / (1024.0 * 1024.0), 3)
    return round(raw_maxrss / 1024.0, 3)


def run_once(cmd: list[str], sample_interval_sec: float = 0.01) -> dict[str, Any]:
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    sampled_peak_mb = 0.0
    stop_evt = threading.Event()

    def _sampler() -> None:
        nonlocal sampled_peak_mb
        while not stop_evt.is_set():
            rss_mb, hwm_mb = read_proc_rss_mb(proc.pid)
            for val in (rss_mb, hwm_mb):
                if val is not None and val > sampled_peak_mb:
                    sampled_peak_mb = val
            stop_evt.wait(sample_interval_sec)

    sampler_thread = threading.Thread(target=_sampler, daemon=True)
    sampler_thread.start()

    stderr_bytes = b""
    try:
        if proc.stderr is not None:
            stderr_bytes = proc.stderr.read()
            proc.stderr.close()
        _, status, rusage = os.wait4(proc.pid, 0)
    finally:
        stop_evt.set()
        sampler_thread.join(timeout=0.5)

    t1 = time.perf_counter()
    if os.WIFEXITED(status):
        returncode = os.WEXITSTATUS(status)
    elif os.WIFSIGNALED(status):
        returncode = -os.WTERMSIG(status)
    else:
        returncode = 1

    # Sincroniza estado interno de Popen para evitar aviso de recurso abierto.
    proc.returncode = returncode

    rusage_peak_mb = _rusage_maxrss_mb(rusage.ru_maxrss)
    peak_rss_mb = round(max(sampled_peak_mb, rusage_peak_mb), 3)
    post_exit_alive = Path(f"/proc/{proc.pid}").exists() if sys.platform.startswith("linux") else False

    return {
        "returncode": returncode,
        "latency_ms": round((t1 - t0) * 1000.0, 3),
        "peak_rss_mb": peak_rss_mb,
        "rusage_rss_mb": rusage_peak_mb,
        "sampled_rss_mb": round(sampled_peak_mb, 3),
        "post_exit_alive": post_exit_alive,
        "stderr": stderr_bytes.decode("utf-8", errors="replace").strip()[:400],
    }


def benchmark_command(
    cmd: list[str],
    runs: int = 5,
    warmup: int = 0,
    sample_ms: float = 15.0,
    idle_pid: int | None = None,
    idle_wait: float = 0.2,
) -> dict[str, Any]:
    if not cmd:
        raise ValueError("Debes indicar un comando después de '--'.")
    if runs < 1:
        raise ValueError("--runs debe ser >= 1.")
    if warmup < 0:
        raise ValueError("--warmup debe ser >= 0.")

    sample_interval = max(0.002, sample_ms / 1000.0)

    for _ in range(warmup):
        w = run_once(cmd, sample_interval_sec=sample_interval)
        if w["returncode"] != 0:
            raise RuntimeError(f"Warmup falló (rc={w['returncode']}): {w['stderr']}")

    samples: list[dict[str, Any]] = []
    for _ in range(runs):
        res = run_once(cmd, sample_interval_sec=sample_interval)
        if res["returncode"] != 0:
            raise RuntimeError(f"Ejecución falló (rc={res['returncode']}): {res['stderr']}")
        samples.append(res)

    if idle_wait > 0:
        time.sleep(idle_wait)

    if idle_pid is not None:
        rss_now, _ = read_proc_rss_mb(idle_pid)
        idle_rss_mb = rss_now if rss_now is not None else 0.0
        idle_mode = f"resident-pid:{idle_pid}"
    else:
        any_alive = any(s["post_exit_alive"] for s in samples)
        idle_rss_mb = 0.0 if not any_alive else samples[-1]["peak_rss_mb"]
        idle_mode = "ephemeral-worker-exited" if not any_alive else "worker-still-alive"

    latencies = [s["latency_ms"] for s in samples]
    peaks = [s["peak_rss_mb"] for s in samples]

    return {
        "command": cmd,
        "runs": runs,
        "warmup": warmup,
        "latency_ms": {
            "min": round(min(latencies), 3),
            "mean": round(statistics.mean(latencies), 3),
            "p50": percentile(latencies, 50.0),
            "p95": percentile(latencies, 95.0),
            "max": round(max(latencies), 3),
        },
        "rss_mb": {
            "peak_max": round(max(peaks), 3),
            "peak_p50": percentile(peaks, 50.0),
            "idle": round(idle_rss_mb, 3),
            "idle_mode": idle_mode,
        },
        "samples": samples,
    }


def compare_reports(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    metrics = [
        ("p50_ms", baseline["latency_ms"]["p50"], current["latency_ms"]["p50"]),
        ("p95_ms", baseline["latency_ms"]["p95"], current["latency_ms"]["p95"]),
        ("peak_rss_mb", baseline["rss_mb"]["peak_max"], current["rss_mb"]["peak_max"]),
        ("idle_rss_mb", baseline["rss_mb"]["idle"], current["rss_mb"]["idle"]),
    ]
    rows: list[dict[str, Any]] = []
    for name, before, after in metrics:
        delta = round(after - before, 3)
        pct = round(((after - before) / before) * 100.0, 2) if before > 0 else None
        rows.append(
            {
                "metric": name,
                "before": before,
                "after": after,
                "delta": delta,
                "pct_change": pct,
            }
        )
    return {"metrics": rows}


def format_text(report: dict[str, Any]) -> str:
    lat = report["latency_ms"]
    rss = report["rss_mb"]
    lines = [
        f"Comando: {' '.join(report['command'])} (runs={report['runs']}, warmup={report['warmup']})",
        f"Latencia (ms): min={lat['min']} mean={lat['mean']} p50={lat['p50']} p95={lat['p95']} max={lat['max']}",
        f"RSS (MB): peak_max={rss['peak_max']} peak_p50={rss['peak_p50']} idle={rss['idle']} ({rss['idle_mode']})",
    ]
    comp = report.get("comparison")
    if comp:
        lines.append("")
        lines.append("| Métrica | Antes | Después | Delta | Cambio (%) |")
        lines.append("|---|---:|---:|---:|---:|")
        for row in comp["metrics"]:
            pct_str = f"{row['pct_change']:+.2f}%" if row["pct_change"] is not None else "n/a"
            lines.append(
                f"| {row['metric']} | {row['before']} | {row['after']} | {row['delta']:+.3f} | {pct_str} |"
            )
    return "\n".join(lines)


def run_self_test() -> int:
    snippet = "buf = bytearray(2 * 1024 * 1024); print(sum(buf[:16]))"
    cmd = [sys.executable, "-c", snippet]
    with tempfile.TemporaryDirectory() as td:
        base_file = Path(td) / "baseline.json"
        r1 = benchmark_command(cmd, runs=3, warmup=0, sample_ms=5.0, idle_wait=0.02)
        assert r1["latency_ms"]["p50"] > 0
        assert r1["latency_ms"]["p95"] >= r1["latency_ms"]["p50"]
        assert r1["rss_mb"]["peak_max"] > 0
        assert r1["rss_mb"]["idle"] == 0.0
        base_file.write_text(json.dumps(r1), encoding="utf-8")

        r2 = benchmark_command(cmd, runs=3, warmup=0, sample_ms=5.0, idle_wait=0.02)
        loaded = json.loads(base_file.read_text(encoding="utf-8"))
        r2["comparison"] = compare_reports(loaded, r2)
        metric_names = [m["metric"] for m in r2["comparison"]["metrics"]]
        assert metric_names == ["p50_ms", "p95_ms", "peak_rss_mb", "idle_rss_mb"]
        # Valida serialización JSON y salida tabular
        json.dumps(r2)
        table = format_text(r2)
        assert "| p50_ms |" in table and "| idle_rss_mb |" in table

    print("OK: bench_rss_latency.py self-test superado (latencia, RSS pico/reposo, compare).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mide latencia p50/p95 y RSS pico/reposo de un comando de inferencia."
    )
    parser.add_argument("--self-test", action="store_true", help="Ejecuta autocomprobación local.")
    parser.add_argument("--runs", type=int, default=5, help="Número de ejecuciones medidas (por defecto 5).")
    parser.add_argument("--warmup", type=int, default=0, help="Ejecuciones previas de calentamiento.")
    parser.add_argument("--sample-ms", type=float, default=15.0, help="Intervalo de muestreo /proc en ms.")
    parser.add_argument("--idle-pid", type=int, help="PID residente opcional para medir RSS en reposo.")
    parser.add_argument("--idle-wait", type=float, default=0.2, help="Espera en segundos antes de medir reposo.")
    parser.add_argument("--save", help="Guardar resultado JSON en esta ruta.")
    parser.add_argument("--compare", help="Archivo JSON baseline para calcular tabla antes/después.")
    parser.add_argument("--json", action="store_true", help="Salida en formato JSON.")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Comando a medir (precedido por '--').")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.print_help()
        return 2

    try:
        report = benchmark_command(
            cmd,
            runs=args.runs,
            warmup=args.warmup,
            sample_ms=args.sample_ms,
            idle_pid=args.idle_pid,
            idle_wait=args.idle_wait,
        )
        if args.compare:
            baseline = json.loads(Path(args.compare).read_text(encoding="utf-8"))
            report["comparison"] = compare_reports(baseline, report)
        if args.save:
            Path(args.save).write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    except (ValueError, OSError, json.JSONDecodeError, RuntimeError, KeyError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
