#!/usr/bin/env python3
"""Auditoría ADB de solo lectura, plan de debloat y aplicación reversible con restore.sh.

Zero external dependencies (Python 3 stdlib only).
- Autodescubre adb (flag --adb, PATH o ~/Android/Sdk/platform-tools/adb).
- audit: paquetes, usagestats, launcher activo y nivel DRM Widevine (L1/L3).
- plan: clasifica paquetes en Safe / Caution / Keep (dry-run).
- apply: requiere --apply y genera primero restore_YYYYMMDD_HHMMSS.sh antes de deshabilitar nada.
- --self-test: suite offline completa con runner simulado.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
SERIAL_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

KEEP_EXACT = {
    "android",
    "com.android.systemui",
    "com.android.settings",
    "com.android.phone",
    "com.android.shell",
    "com.android.vending",
    "com.android.bluetooth",
    "com.android.networkstack",
    "com.android.permissioncontroller",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.google.android.webview",
    "com.google.android.packageinstaller",
    "com.android.packageinstaller",
}

KEEP_PREFIXES = (
    "com.android.providers.",
    "com.android.inputmethod.",
    "com.android.server.",
    "com.android.internal.",
)

SAFE_BLOAT_EXACT = {
    "com.facebook.appmanager",
    "com.facebook.services",
    "com.facebook.system",
    "com.netflix.partner.activation",
    "com.google.android.feedback",
    "com.google.android.videos",
    "com.google.android.apps.tachyon",
    "com.miui.analytics",
    "com.miui.msa.global",
    "com.xiaomi.joyose",
    "com.samsung.android.bixby.agent",
    "com.amazon.appmanager",
    "com.microsoft.appmanager",
}

SAFE_BLOAT_PREFIXES = (
    "com.aura.oobe.",
    "com.ironsource.appcloud.",
    "com.dti.",
)

RunnerFn = Callable[[list[str]], tuple[int, str, str]]


def validate_package(pkg: str) -> str:
    if not PACKAGE_RE.match(pkg):
        raise ValueError(f"Nombre de paquete Android inválido: {pkg!r}")
    return pkg


def validate_serial(serial: str | None) -> str | None:
    if serial is None:
        return None
    if not SERIAL_RE.match(serial):
        raise ValueError(f"Serial ADB inválido: {serial!r}")
    return serial


def discover_adb(explicit: str | None = None, home_dir: Path | None = None) -> str:
    if explicit:
        p = Path(explicit).expanduser()
        if p.is_file():
            return str(p)
        raise FileNotFoundError(f"Binario adb indicado no encontrado: {p}")

    in_path = shutil.which("adb")
    if in_path:
        return in_path

    base_home = home_dir if home_dir is not None else Path.home()
    fallback = base_home / "Android" / "Sdk" / "platform-tools" / "adb"
    if fallback.is_file():
        return str(fallback)

    raise FileNotFoundError(
        "No se encontró 'adb' en PATH ni en ~/Android/Sdk/platform-tools/adb."
    )


def default_runner(cmd: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def adb_cmd(adb_bin: str, serial: str | None, *args: str) -> list[str]:
    cmd = [adb_bin]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return cmd


def parse_package_list(stdout: str) -> list[str]:
    pkgs: list[str] = []
    for line in stdout.splitlines():
        raw = line.strip()
        if raw.startswith("package:"):
            pkg = raw.split("package:", 1)[1].strip()
            if PACKAGE_RE.match(pkg):
                pkgs.append(pkg)
    return sorted(set(pkgs))


def parse_usagestats(stdout: str) -> list[str]:
    used: set[str] = set()
    pkg_pat = re.compile(r"\bpackage=([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)\b")
    for line in stdout.splitlines():
        m = pkg_pat.search(line)
        if not m:
            continue
        pkg = m.group(1)
        if "totalTime=" in line or "totalTimeUsed=" in line or "lastTime=" in line:
            if "totalTime=\"00:00\"" in line or "totalTime=0 " in line:
                continue
            used.add(pkg)
    return sorted(used)


def parse_active_launcher(shortcut_out: str, resolve_out: str) -> str | None:
    comp_re = re.compile(r"([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)/[^\s}]+")
    for blob in (shortcut_out, resolve_out):
        m = comp_re.search(blob)
        if m:
            return m.group(1)
    return None


def parse_widevine_level(drm_out: str, prop_out: str) -> dict[str, Any]:
    combined = f"{drm_out}\n{prop_out}"
    level = "unknown"
    if re.search(r"\bsecurityLevel\s*[:=]\s*L1\b|\bWidevine.*\bL1\b|^\s*L1\s*$", combined, re.IGNORECASE | re.MULTILINE):
        level = "L1"
    elif re.search(r"\bsecurityLevel\s*[:=]\s*L3\b|\bWidevine.*\bL3\b|^\s*L3\s*$", combined, re.IGNORECASE | re.MULTILINE):
        level = "L3"

    warning = None
    if level == "L1":
        warning = (
            "Widevine L1 activo: desbloquear el bootloader o instalar una custom ROM suele "
            "degradar DRM a L3 y limitar streaming HD."
        )
    return {"widevine_level": level, "drm_warning": warning}


def run_audit(
    adb_bin: str,
    serial: str | None = None,
    runner: RunnerFn = default_runner,
) -> dict[str, Any]:
    validate_serial(serial)

    rc_e, out_e, err_e = runner(adb_cmd(adb_bin, serial, "shell", "pm", "list", "packages", "-e"))
    if rc_e != 0:
        raise RuntimeError(f"Error consultando paquetes habilitados: {err_e.strip()}")
    enabled = parse_package_list(out_e)

    _, out_d, _ = runner(adb_cmd(adb_bin, serial, "shell", "pm", "list", "packages", "-d"))
    disabled = parse_package_list(out_d)

    _, out_u, _ = runner(adb_cmd(adb_bin, serial, "shell", "dumpsys", "usagestats"))
    recent_used = parse_usagestats(out_u)

    _, out_sc, _ = runner(adb_cmd(adb_bin, serial, "shell", "cmd", "shortcut", "get-default-launcher"))
    _, out_rs, _ = runner(
        adb_cmd(
            adb_bin,
            serial,
            "shell",
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "-a",
            "android.intent.action.MAIN",
            "-c",
            "android.intent.category.HOME",
        )
    )
    active_launcher = parse_active_launcher(out_sc, out_rs)

    _, out_drm, _ = runner(adb_cmd(adb_bin, serial, "shell", "dumpsys", "media.drm"))
    _, out_prop, _ = runner(adb_cmd(adb_bin, serial, "shell", "getprop", "ro.vendor.widevine.level"))
    drm = parse_widevine_level(out_drm, out_prop)

    _, out_model, _ = runner(adb_cmd(adb_bin, serial, "shell", "getprop", "ro.product.model"))

    return {
        "adb": adb_bin,
        "serial": serial,
        "device_model": out_model.strip() or "unknown",
        "enabled_count": len(enabled),
        "disabled_count": len(disabled),
        "enabled_packages": enabled,
        "disabled_packages": disabled,
        "recently_used_packages": recent_used,
        "active_launcher": active_launcher,
        "drm": drm,
    }


def classify_packages(audit: dict[str, Any], candidates: list[str] | None = None) -> dict[str, Any]:
    enabled = set(audit.get("enabled_packages") or [])
    recent = set(audit.get("recently_used_packages") or [])
    launcher = audit.get("active_launcher")

    pool = sorted(candidates) if candidates else sorted(enabled)
    safe: list[dict[str, str]] = []
    caution: list[dict[str, str]] = []
    keep: list[dict[str, str]] = []

    for pkg in pool:
        validate_package(pkg)
        if pkg == launcher:
            keep.append({"package": pkg, "reason": "launcher activo"})
        elif pkg in KEEP_EXACT or any(pkg.startswith(pfx) for pfx in KEEP_PREFIXES):
            keep.append({"package": pkg, "reason": "componente base del sistema"})
        elif pkg in recent:
            keep.append({"package": pkg, "reason": "uso reciente en usagestats"})
        elif pkg in SAFE_BLOAT_EXACT or any(pkg.startswith(pfx) for pfx in SAFE_BLOAT_PREFIXES):
            safe.append({"package": pkg, "reason": "bloatware/telemetría conocida sin uso"})
        else:
            caution.append({"package": pkg, "reason": "app de fabricante o terceros; revisar antes"})

    return {
        "dry_run": True,
        "device_model": audit.get("device_model"),
        "active_launcher": launcher,
        "drm": audit.get("drm"),
        "summary": {"safe": len(safe), "caution": len(caution), "keep": len(keep)},
        "safe": safe,
        "caution": caution,
        "keep": keep,
    }


def write_restore_script(
    restore_dir: Path,
    packages: list[str],
    adb_bin: str,
    serial: str | None,
    action: str,
    timestamp: str | None = None,
) -> Path:
    restore_dir.mkdir(parents=True, exist_ok=True)
    ts = timestamp or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
    script_path = restore_dir / f"restore_{ts}.sh"

    serial_flag = f"-s {shlex.quote(serial)} " if serial else ""
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f"# Script reversible generado antes de debloat ({action})",
        f"ADB_BIN=${{ADB_BIN:-{shlex.quote(adb_bin)}}}",
        "",
    ]
    for pkg in packages:
        validate_package(pkg)
        qpkg = shlex.quote(pkg)
        if action == "uninstall":
            lines.append(f"\"$ADB_BIN\" {serial_flag}shell cmd package install-existing --user 0 {qpkg}")
        lines.append(f"\"$ADB_BIN\" {serial_flag}shell pm enable --user 0 {qpkg}")

    script_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    script_path.chmod(0o755)
    if not script_path.is_file() or script_path.stat().st_size == 0:
        raise RuntimeError(f"No se pudo verificar el script de restauración: {script_path}")
    return script_path


def run_apply(
    adb_bin: str,
    packages: list[str],
    serial: str | None = None,
    action: str = "disable",
    restore_dir: Path = Path("."),
    apply_changes: bool = False,
    active_launcher: str | None = None,
    runner: RunnerFn = default_runner,
) -> dict[str, Any]:
    validate_serial(serial)
    clean_pkgs = [validate_package(p) for p in packages]
    if not clean_pkgs:
        raise ValueError("La lista de paquetes a modificar está vacía.")
    if active_launcher and active_launcher in clean_pkgs:
        raise ValueError(
            f"Bloqueado: '{active_launcher}' es el launcher activo. Cambia de launcher antes."
        )

    planned_cmds: list[list[str]] = []
    for pkg in clean_pkgs:
        if action == "uninstall":
            planned_cmds.append(
                adb_cmd(adb_bin, serial, "shell", "pm", "uninstall", "-k", "--user", "0", pkg)
            )
        else:
            planned_cmds.append(
                adb_cmd(adb_bin, serial, "shell", "pm", "disable-user", "--user", "0", pkg)
            )

    if not apply_changes:
        return {
            "applied": False,
            "dry_run": True,
            "action": action,
            "packages": clean_pkgs,
            "planned_commands": [shlex.join(c) for c in planned_cmds],
            "note": "Simulación sin cambios. Pasa --apply tras confirmación explícita del usuario.",
        }

    # Obligatorio: crear y verificar restore.sh ANTES de mutar el dispositivo.
    restore_path = write_restore_script(restore_dir, clean_pkgs, adb_bin, serial, action)

    results: list[dict[str, Any]] = []
    for pkg, cmd in zip(clean_pkgs, planned_cmds):
        rc, out, err = runner(cmd)
        results.append(
            {
                "package": pkg,
                "returncode": rc,
                "stdout": out.strip(),
                "stderr": err.strip(),
            }
        )

    return {
        "applied": True,
        "dry_run": False,
        "action": action,
        "restore_script": str(restore_path),
        "results": results,
    }


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        # 1. Prueba de autodescubrimiento ~/Android/Sdk/platform-tools/adb
        fake_adb = tdir / "Android" / "Sdk" / "platform-tools" / "adb"
        fake_adb.parent.mkdir(parents=True, exist_ok=True)
        fake_adb.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_adb.chmod(0o755)
        old_path = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = ""
            discovered = discover_adb(home_dir=tdir)
            assert discovered == str(fake_adb)
        finally:
            os.environ["PATH"] = old_path

        # 2. Mock runner para audit, plan y apply
        call_log: list[tuple[list[str], bool]] = []
        restore_out_dir = tdir / "restores"

        def mock_runner(cmd: list[str]) -> tuple[int, str, str]:
            joined = " ".join(cmd)
            restore_exists = restore_out_dir.is_dir() and any(restore_out_dir.glob("restore_*.sh"))
            call_log.append((cmd, restore_exists))
            if "pm list packages -e" in joined:
                return (
                    0,
                    "\n".join(
                        [
                            "package:com.android.systemui",
                            "package:com.example.launcher",
                            "package:com.example.usedapp",
                            "package:com.facebook.appmanager",
                            "package:com.oem.extra",
                        ]
                    ),
                    "",
                )
            if "pm list packages -d" in joined:
                return 0, "package:com.miui.analytics\n", ""
            if "dumpsys usagestats" in joined:
                return 0, '  package=com.example.usedapp totalTime="12:30" lastTime="2026-12-20"\n', ""
            if "get-default-launcher" in joined:
                return 0, "Launcher: ComponentInfo{com.example.launcher/com.example.launcher.Home}\n", ""
            if "dumpsys media.drm" in joined:
                return 0, "Widevine CDM securityLevel: L1\n", ""
            if "ro.product.model" in joined:
                return 0, "MockTablet 10\n", ""
            if "pm disable-user" in joined:
                return 0, "Package com.facebook.appmanager new state: disabled-user\n", ""
            return 0, "", ""

        audit = run_audit(str(fake_adb), serial="MOCK123", runner=mock_runner)
        assert audit["active_launcher"] == "com.example.launcher"
        assert audit["drm"]["widevine_level"] == "L1"
        assert audit["drm"]["drm_warning"] is not None
        assert "com.example.usedapp" in audit["recently_used_packages"]

        plan = classify_packages(audit)
        safe_pkgs = [x["package"] for x in plan["safe"]]
        keep_pkgs = [x["package"] for x in plan["keep"]]
        caution_pkgs = [x["package"] for x in plan["caution"]]
        assert safe_pkgs == ["com.facebook.appmanager"]
        assert "com.example.launcher" in keep_pkgs
        assert "com.example.usedapp" in keep_pkgs
        assert "com.android.systemui" in keep_pkgs
        assert caution_pkgs == ["com.oem.extra"]

        # 3. Dry-run apply: cero mutaciones
        before_calls = len(call_log)
        dry = run_apply(
            str(fake_adb),
            safe_pkgs,
            serial="MOCK123",
            restore_dir=restore_out_dir,
            apply_changes=False,
            active_launcher=audit["active_launcher"],
            runner=mock_runner,
        )
        assert dry["applied"] is False and len(call_log) == before_calls

        # 4. Real --apply: restore.sh DEBE existir antes de la llamada pm disable-user
        applied = run_apply(
            str(fake_adb),
            safe_pkgs,
            serial="MOCK123",
            restore_dir=restore_out_dir,
            apply_changes=True,
            active_launcher=audit["active_launcher"],
            runner=mock_runner,
        )
        assert applied["applied"] is True
        r_path = Path(applied["restore_script"])
        assert r_path.is_file()
        assert bool(stat.S_IMODE(r_path.stat().st_mode) & 0o100)
        assert "pm enable --user 0 com.facebook.appmanager" in r_path.read_text(encoding="utf-8")
        # Verifica que en el momento de la mutación, restore_*.sh ya existía en disco
        mut_calls = [(c, existed) for c, existed in call_log if "pm disable-user" in " ".join(c)]
        assert len(mut_calls) == 1 and mut_calls[0][1] is True

    print("OK: adb_debloat.py self-test superado (discover, audit, plan, restore.sh previo a apply).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Auditoría ADB de solo lectura, plan Safe/Caution/Keep y debloat reversible."
    )
    parser.add_argument("--self-test", action="store_true", help="Ejecuta autocomprobación offline.")
    sub = parser.add_subparsers(dest="command")

    for name, help_text in (
        ("audit", "Auditoría de solo lectura (paquetes, usagestats, launcher, Widevine)."),
        ("plan", "Planifica limpieza en modo dry-run (Safe/Caution/Keep)."),
        ("apply", "Aplica debloat (solo con --apply) generando restore.sh primero."),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--adb", help="Ruta explícita al binario adb.")
        p.add_argument("--serial", help="Serial del dispositivo ADB (opcional).")
        p.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")
        if name == "plan":
            p.add_argument("--from-audit", help="Cargar JSON de una auditoría previa.")
            p.add_argument("--packages", help="Lista separada por comas de paquetes a clasificar.")
        if name == "apply":
            p.add_argument("--plan", help="Archivo JSON generado por plan (toma los paquetes Safe).")
            p.add_argument("--packages", help="Lista separada por comas de paquetes objetivo.")
            p.add_argument("--action", choices=("disable", "uninstall"), default="disable")
            p.add_argument("--restore-dir", default=".", help="Carpeta donde guardar restore_<ts>.sh.")
            p.add_argument("--apply", action="store_true", help="Confirmar ejecución real en el dispositivo.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    if not args.command:
        parser.print_help()
        return 2

    try:
        if args.command == "audit":
            adb_bin = discover_adb(args.adb)
            res = run_audit(adb_bin, serial=args.serial)
        elif args.command == "plan":
            if args.from_audit:
                audit = json.loads(Path(args.from_audit).read_text(encoding="utf-8"))
            else:
                adb_bin = discover_adb(args.adb)
                audit = run_audit(adb_bin, serial=args.serial)
            candidates = [p.strip() for p in args.packages.split(",") if p.strip()] if args.packages else None
            res = classify_packages(audit, candidates=candidates)
        elif args.command == "apply":
            adb_bin = discover_adb(args.adb)
            pkgs: list[str] = []
            launcher = None
            if args.plan:
                pdata = json.loads(Path(args.plan).read_text(encoding="utf-8"))
                pkgs.extend(item["package"] for item in pdata.get("safe") or [])
                launcher = pdata.get("active_launcher")
            if args.packages:
                pkgs.extend(p.strip() for p in args.packages.split(",") if p.strip())
            res = run_apply(
                adb_bin,
                sorted(set(pkgs)),
                serial=args.serial,
                action=args.action,
                restore_dir=Path(args.restore_dir),
                apply_changes=args.apply,
                active_launcher=launcher,
            )
        else:
            parser.error(f"Subcomando desconocido: {args.command}")
            return 2
    except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError, RuntimeError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "json", False):
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if args.command == "audit":
            drm = res.get("drm") or {}
            print(
                f"Dispositivo: {res['device_model']} | enabled={res['enabled_count']} "
                f"disabled={res['disabled_count']} | launcher={res['active_launcher']} "
                f"| Widevine={drm.get('widevine_level')}"
            )
            if drm.get("drm_warning"):
                print(f"AVISO DRM: {drm['drm_warning']}")
        elif args.command == "plan":
            s = res["summary"]
            print(
                f"Plan (dry-run) {res['device_model']}: Safe={s['safe']} Caution={s['caution']} Keep={s['keep']}"
            )
            for item in res["safe"]:
                print(f"  [Safe] {item['package']} ({item['reason']})")
        else:
            if res.get("applied"):
                print(f"Aplicado ({res['action']}). Script de restauración: {res['restore_script']}")
            else:
                print(res.get("note", "Simulación sin cambios."))
                for cmd_line in res.get("planned_commands") or []:
                    print(f"  {cmd_line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
