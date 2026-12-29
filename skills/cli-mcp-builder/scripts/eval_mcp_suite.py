#!/usr/bin/env python3
"""Comparador determinista de suites JSONL para servidores MCP y harnesses (stdlib only).

Compara una ejecución baseline frente a una candidata:
- Tasa de acierto (pass rate) y regresiones/mejoras caso por caso.
- Latencia p50 y p95 (ms).
- Media y p95 de llamadas a herramientas (tool_calls).
- Detección por regex de fugas de SQL, stack traces o fontanería MCP en respuestas a usuario final.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

PRIVILEGED_TRACE_ROLES = {"debug", "operator", "admin", "developer", "internal"}

LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "sql_query",
        re.compile(
            r"\b(?:SELECT\s+.{1,80}\s+FROM\s+\w+|INSERT\s+INTO\s+\w+|UPDATE\s+\w+\s+SET\s+|DELETE\s+FROM\s+\w+|(?:INNER|LEFT|RIGHT)\s+JOIN\s+\w+)",
            re.IGNORECASE,
        ),
    ),
    (
        "sql_schema_ref",
        re.compile(r"\b(?:dbo|pg_catalog|information_schema)\.[A-Za-z_][A-Za-z0-9_]*\b"),
    ),
    (
        "mcp_plumbing",
        re.compile(
            r"(?:\bmcp__[a-z0-9_]+|\"jsonrpc\"\s*:\s*\"2\.0\"|<function_calls>|\"tool_use_id\"|\btool_call_id\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "stack_trace",
        re.compile(
            r"(?:Traceback \(most recent call last\):|\b(?:SqlException|NpgsqlException|NullReferenceException)\b|\bat\s+[A-Za-z0-9_.]+\([^\)]*\)\s+in\s+\S+:line\s+\d+)",
        ),
    ),
    (
        "conn_string",
        re.compile(
            r"(?:(?:postgres(?:ql)?|mysql|sqlserver|mssql)://[^\s]+|\bServer=[^;\s]+;[^;\n]*Database=[^;\s]+)",
            re.IGNORECASE,
        ),
    ),
]


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    passed: bool
    latency_ms: float
    tool_calls: int
    role: str
    response: str
    leaks: list[str]


def detect_leaks(text: str, role: str, check_all_roles: bool) -> list[str]:
    if not text:
        return []
    if not check_all_roles and role.lower() in PRIVILEGED_TRACE_ROLES:
        return []
    found: list[str] = []
    for label, pattern in LEAK_PATTERNS:
        if pattern.search(text):
            found.append(label)
    return found


def _parse_bool_pass(raw: dict[str, Any]) -> bool:
    if "passed" in raw:
        return bool(raw["passed"])
    if "ok" in raw:
        return bool(raw["ok"])
    status = str(raw.get("status", "")).strip().lower()
    if status in {"pass", "passed", "ok", "success"}:
        return True
    return False


def _parse_tool_calls(raw: dict[str, Any]) -> int:
    val = raw.get("tool_calls", raw.get("tools_used", 0))
    if isinstance(val, list):
        return len(val)
    try:
        return max(0, int(val))
    except (TypeError, ValueError):
        return 0


def load_jsonl_run(path: Path, check_all_roles: bool) -> list[EvalCase]:
    cases: list[EvalCase] = []
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: JSON inválido ({exc})") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"{path}:{line_no}: cada línea JSONL debe ser un objeto")

        case_id = str(obj.get("id", obj.get("case_id", f"line-{line_no}")))
        passed = _parse_bool_pass(obj)
        raw_lat = obj.get("latency_ms", obj.get("duration_ms", 0.0))
        try:
            latency_ms = max(0.0, float(raw_lat))
        except (TypeError, ValueError):
            latency_ms = 0.0
        tool_calls = _parse_tool_calls(obj)
        role = str(obj.get("role", "end_user")).strip() or "end_user"
        response = str(obj.get("response", obj.get("output", obj.get("answer", ""))))
        leaks = detect_leaks(response, role=role, check_all_roles=check_all_roles)

        cases.append(
            EvalCase(
                case_id=case_id,
                passed=passed,
                latency_ms=latency_ms,
                tool_calls=tool_calls,
                role=role,
                response=response,
                leaks=leaks,
            )
        )
    return cases


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    frac = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def summarize_run(cases: list[EvalCase]) -> dict[str, Any]:
    total = len(cases)
    passed = sum(1 for c in cases if c.passed)
    latencies = [c.latency_ms for c in cases]
    tools = [float(c.tool_calls) for c in cases]
    leak_cases = [
        {"id": c.case_id, "role": c.role, "patterns": c.leaks}
        for c in cases
        if c.leaks
    ]
    return {
        "total": total,
        "passed": passed,
        "pass_rate_pct": round((passed / total) * 100.0, 2) if total else 0.0,
        "latency_p50_ms": round(percentile(latencies, 50.0), 2),
        "latency_p95_ms": round(percentile(latencies, 95.0), 2),
        "tool_calls_avg": round(sum(tools) / total, 2) if total else 0.0,
        "tool_calls_p95": round(percentile(tools, 95.0), 2),
        "leak_count": len(leak_cases),
        "leaks": leak_cases,
    }


def compare_runs(
    baseline: list[EvalCase],
    candidate: list[EvalCase],
    max_pass_drop: float = 0.0,
    max_p95_increase_pct: float = 20.0,
    fail_on_leak: bool = True,
) -> dict[str, Any]:
    base_summary = summarize_run(baseline)
    cand_summary = summarize_run(candidate)

    base_map = {c.case_id: c for c in baseline}
    cand_map = {c.case_id: c for c in candidate}
    shared_ids = sorted(set(base_map) & set(cand_map))

    regressions = [cid for cid in shared_ids if base_map[cid].passed and not cand_map[cid].passed]
    improvements = [cid for cid in shared_ids if not base_map[cid].passed and cand_map[cid].passed]

    pass_delta = round(cand_summary["pass_rate_pct"] - base_summary["pass_rate_pct"], 2)
    p50_delta = round(cand_summary["latency_p50_ms"] - base_summary["latency_p50_ms"], 2)
    p95_delta = round(cand_summary["latency_p95_ms"] - base_summary["latency_p95_ms"], 2)
    tools_avg_delta = round(cand_summary["tool_calls_avg"] - base_summary["tool_calls_avg"], 2)
    tools_p95_delta = round(cand_summary["tool_calls_p95"] - base_summary["tool_calls_p95"], 2)
    leak_delta = cand_summary["leak_count"] - base_summary["leak_count"]

    base_p95 = base_summary["latency_p95_ms"]
    p95_increase_pct = round(((p95_delta / base_p95) * 100.0), 2) if base_p95 > 0 else 0.0

    reasons: list[str] = []
    if pass_delta < -abs(max_pass_drop):
        reasons.append(f"Caída de tasa de acierto ({pass_delta:+.2f} pp, límite -{abs(max_pass_drop):.2f} pp)")
    if regressions and max_pass_drop == 0.0:
        reasons.append(f"{len(regressions)} caso(s) pasaron en baseline y fallan en candidato: {', '.join(regressions)}")
    if base_p95 > 0 and p95_increase_pct > max_p95_increase_pct:
        reasons.append(
            f"Aumento de latencia p95 ({p95_increase_pct:+.2f}%, límite +{max_p95_increase_pct:.2f}%)"
        )
    if fail_on_leak and cand_summary["leak_count"] > 0:
        reasons.append(f"{cand_summary['leak_count']} respuesta(s) del candidato filtran SQL o fontanería interna")

    ok = len(reasons) == 0
    return {
        "ok": ok,
        "verdict": "PASS" if ok else "REGRESSION",
        "reasons": reasons,
        "shared_cases": len(shared_ids),
        "baseline": base_summary,
        "candidate": cand_summary,
        "diff": {
            "pass_rate_pp": pass_delta,
            "latency_p50_ms": p50_delta,
            "latency_p95_ms": p95_delta,
            "latency_p95_pct": p95_increase_pct,
            "tool_calls_avg": tools_avg_delta,
            "tool_calls_p95": tools_p95_delta,
            "leak_count": leak_delta,
        },
        "case_regressions": regressions,
        "case_improvements": improvements,
    }


def format_diff_table(report: dict[str, Any]) -> str:
    b = report["baseline"]
    c = report["candidate"]
    d = report["diff"]
    rows = [
        ("Pass rate (%)", f"{b['pass_rate_pct']:.2f}% ({b['passed']}/{b['total']})", f"{c['pass_rate_pct']:.2f}% ({c['passed']}/{c['total']})", f"{d['pass_rate_pp']:+.2f} pp"),
        ("Latency p50 (ms)", f"{b['latency_p50_ms']:.2f}", f"{c['latency_p50_ms']:.2f}", f"{d['latency_p50_ms']:+.2f}"),
        ("Latency p95 (ms)", f"{b['latency_p95_ms']:.2f}", f"{c['latency_p95_ms']:.2f}", f"{d['latency_p95_ms']:+.2f} ({d['latency_p95_pct']:+.1f}%)"),
        ("Tool calls (avg)", f"{b['tool_calls_avg']:.2f}", f"{c['tool_calls_avg']:.2f}", f"{d['tool_calls_avg']:+.2f}"),
        ("Tool calls (p95)", f"{b['tool_calls_p95']:.2f}", f"{c['tool_calls_p95']:.2f}", f"{d['tool_calls_p95']:+.2f}"),
        ("Plumbing/SQL leaks", str(b["leak_count"]), str(c["leak_count"]), f"{d['leak_count']:+d}"),
    ]

    lines = [
        f"Verdict: {report['verdict']} (shared cases: {report['shared_cases']})",
        "",
        "| Metric | Baseline | Candidate | Delta |",
        "|---|---:|---:|---:|",
    ]
    for metric, bv, cv, dv in rows:
        lines.append(f"| {metric} | {bv} | {cv} | {dv} |")

    if report["case_improvements"]:
        lines.append(f"\nImprovements: {', '.join(report['case_improvements'])}")
    if report["case_regressions"]:
        lines.append(f"Regressions: {', '.join(report['case_regressions'])}")
    if c["leaks"]:
        lines.append("\nCandidate leaks detected:")
        for lk in c["leaks"]:
            lines.append(f"- {lk['id']} ({lk['role']}): {', '.join(lk['patterns'])}")
    if report["reasons"]:
        lines.append("\nBlocking reasons:")
        for r in report["reasons"]:
            lines.append(f"- {r}")
    return "\n".join(lines)


def _write_jsonl(path: Path, items: list[dict[str, Any]]) -> None:
    path.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")


def run_self_test(as_json: bool) -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        base_file = root / "baseline.jsonl"
        good_file = root / "cand_good.jsonl"
        bad_file = root / "cand_bad.jsonl"

        _write_jsonl(
            base_file,
            [
                {"id": "q1", "passed": True, "latency_ms": 500, "tool_calls": 3, "role": "end_user", "response": "Hay 12 facturas abiertas."},
                {"id": "q2", "passed": False, "latency_ms": 900, "tool_calls": 4, "role": "end_user", "response": "No se pudo resolver el cliente."},
                {"id": "q3", "passed": True, "latency_ms": 600, "tool_calls": 2, "role": "debug", "response": "SELECT id FROM dbo.orders"},
            ],
        )
        _write_jsonl(
            good_file,
            [
                {"id": "q1", "passed": True, "latency_ms": 420, "tool_calls": 2, "role": "end_user", "response": "Hay 12 facturas abiertas."},
                {"id": "q2", "passed": True, "latency_ms": 650, "tool_calls": 2, "role": "end_user", "response": "Cliente resuelto: cuenta 402."},
                {"id": "q3", "passed": True, "latency_ms": 520, "tool_calls": 1, "role": "debug", "response": "SELECT id FROM dbo.orders"},
            ],
        )
        _write_jsonl(
            bad_file,
            [
                {"id": "q1", "passed": False, "latency_ms": 1200, "tool_calls": 6, "role": "end_user", "response": "Error ejecutando mcp__erp_read: SELECT id FROM dbo.orders"},
                {"id": "q2", "passed": False, "latency_ms": 1300, "tool_calls": 5, "role": "end_user", "response": "Traceback (most recent call last): fail"},
                {"id": "q3", "passed": True, "latency_ms": 700, "tool_calls": 2, "role": "end_user", "response": "Sin datos."},
            ],
        )

        # 1. Mejora limpia (y rol debug permitido sin fuga)
        rep_good = compare_runs(
            load_jsonl_run(base_file, check_all_roles=False),
            load_jsonl_run(good_file, check_all_roles=False),
        )
        if not rep_good["ok"] or rep_good["verdict"] != "PASS":
            failures.append(f"cand_good debió pasar: {rep_good}")
        if rep_good["case_improvements"] != ["q2"]:
            failures.append(f"cand_good debió registrar mejora q2: {rep_good['case_improvements']}")
        if rep_good["candidate"]["leak_count"] != 0:
            failures.append(f"rol debug no debió contar como fuga end_user: {rep_good['candidate']['leaks']}")

        # 2. Regresión funcional + latencia + fugas SQL/MCP/traceback en end_user
        rep_bad = compare_runs(
            load_jsonl_run(base_file, check_all_roles=False),
            load_jsonl_run(bad_file, check_all_roles=False),
        )
        if rep_bad["ok"] or rep_bad["verdict"] != "REGRESSION":
            failures.append(f"cand_bad debió fallar como REGRESSION: {rep_bad}")
        if rep_bad["case_regressions"] != ["q1"]:
            failures.append(f"cand_bad debió detectar regresión en q1: {rep_bad['case_regressions']}")
        if rep_bad["candidate"]["leak_count"] != 2:
            failures.append(f"cand_bad debió detectar 2 fugas end_user: {rep_bad['candidate']['leaks']}")

        # 3. check_all_roles debe detectar SQL en rol debug
        rep_all = summarize_run(load_jsonl_run(good_file, check_all_roles=True))
        if rep_all["leak_count"] != 1:
            failures.append(f"check_all_roles debió detectar 1 fuga en q3 debug: {rep_all}")

    payload = {"self_test": "eval_mcp_suite.py", "ok": not failures, "failures": failures}
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        if failures:
            print("SELF-TEST FAIL:")
            for f in failures:
                print(f"- {f}")
        else:
            print("SELF-TEST OK: pass rate, p50/p95, tool_calls, regresiones y fugas SQL/MCP por rol.")
    return 0 if not failures else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compara trazas/evals JSONL baseline vs candidate para servidores MCP y harnesses."
    )
    parser.add_argument("--baseline", help="Archivo JSONL de la ejecución base")
    parser.add_argument("--candidate", help="Archivo JSONL de la ejecución candidata")
    parser.add_argument("--max-pass-drop", type=float, default=0.0, help="Caída máxima tolerada en pass rate (pp)")
    parser.add_argument(
        "--max-p95-increase-pct",
        type=float,
        default=20.0,
        help="Aumento máximo tolerado en latencia p95 (%%)",
    )
    parser.add_argument("--allow-leaks", action="store_true", help="No fallar por fugas de SQL/fontanería")
    parser.add_argument(
        "--check-all-roles",
        action="store_true",
        help="Aplicar chequeo de fugas también a roles debug/operator",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Salida estructurada en JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas internas")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(as_json=args.as_json)

    if not args.baseline or not args.candidate:
        parser.error("Se requieren --baseline y --candidate (o usar --self-test).")

    base_path = Path(args.baseline).expanduser().resolve()
    cand_path = Path(args.candidate).expanduser().resolve()
    for p in (base_path, cand_path):
        if not p.is_file():
            msg = f"Archivo JSONL no encontrado: {p}"
            if args.as_json:
                print(json.dumps({"ok": False, "error": msg}, indent=2, ensure_ascii=False))
            else:
                print(msg, file=sys.stderr)
            return 2

    try:
        base_cases = load_jsonl_run(base_path, check_all_roles=args.check_all_roles)
        cand_cases = load_jsonl_run(cand_path, check_all_roles=args.check_all_roles)
    except ValueError as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2, ensure_ascii=False))
        else:
            print(str(exc), file=sys.stderr)
        return 2

    report = compare_runs(
        base_cases,
        cand_cases,
        max_pass_drop=args.max_pass_drop,
        max_p95_increase_pct=args.max_p95_increase_pct,
        fail_on_leak=not args.allow_leaks,
    )

    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_diff_table(report))

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
