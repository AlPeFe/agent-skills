#!/usr/bin/env python3
"""Diagnóstico de salud, seguridad y estado de configuración para AYN Thor vía ADB (USB o Wi-Fi)."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG = SCRIPT_DIR.parent / "resources" / "catalog.json"

ARCH_INSTALL_CMD = (
    "sudo pacman -S android-tools android-udev && "
    "sudo udevadm control --reload-rules && "
    "sudo udevadm trigger"
)

USB_VENDOR_IDS = {"05c6", "18d1", "2a70", "0e8d"}
USB_KEYWORD_RE = re.compile(r"\b(qualcomm|android|ayn|thor)\b", re.IGNORECASE)

SOC_MAP = {
    "kalama": "Snapdragon 8 Gen 2 (Base/Pro/Max)",
    "kona": "Snapdragon 865 (Lite)",
}

ROOT_PACKAGES = {
    "com.topjohnwu.magisk",
    "me.weishu.kernelsu",
    "me.bmax.apatch",
}

INSTALLER_ALLOWLIST = {
    "dev.imranr.obtainium",
    "com.android.vending",
    "com.google.android.packageinstaller",
    "com.android.packageinstaller",
}
INSTALLER_PREFIX_ALLOWLIST = ("com.ayn.", "com.odin.", "com.qualcomm.")

ROM_FOLDER_CANDIDATES = ("ROMs", "Roms", "BIOS", "ES-DE", "RetroArch")

SEVERITY_ORDER = {"OK": 0, "AVISO": 1, "ALERTA": 2}


def run_cmd(cmd: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def find_usb_candidates(lsusb_output: str) -> list[str]:
    matches: list[str] = []
    for line in lsusb_output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        id_match = re.search(r"ID\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})", stripped)
        vendor = id_match.group(1).lower() if id_match else ""
        if vendor in USB_VENDOR_IDS or USB_KEYWORD_RE.search(stripped):
            matches.append(stripped)
    return matches


def detect_connection_type(serial: str) -> str:
    """Devuelve 'wifi' si el serial corresponde a IP:puerto o mDNS TLS, o 'usb' en caso contrario."""
    if ":" in serial or "_adb-tls-connect._tcp" in serial:
        return "wifi"
    return "usb"


def find_adb_binary() -> str | None:
    """Localiza el binario `adb` en PATH o en ubicaciones estándar del SDK de Android."""
    in_path = shutil.which("adb")
    if in_path:
        return in_path
    candidates: list[Path] = []
    for env_key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        sdk = os.environ.get(env_key, "").strip()
        if sdk:
            candidates.append(Path(sdk).expanduser() / "platform-tools" / "adb")
    candidates.append(Path.home() / "Android" / "Sdk" / "platform-tools" / "adb")
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def connect_adb_wifi(endpoint: str, adb_bin: str | None = None) -> tuple[bool, str]:
    """Ejecuta `adb connect <endpoint>` y comprueba si la conexión tuvo éxito."""
    exe = adb_bin or find_adb_binary() or "adb"
    res = run_cmd([exe, "connect", endpoint], timeout=15)
    output = f"{res.stdout}\n{res.stderr}".strip()
    lower = output.lower()
    failed = (
        res.returncode != 0
        or "failed to connect" in lower
        or "cannot connect" in lower
        or "unable to connect" in lower
        or "refused" in lower
        or "no route to host" in lower
        or ("connected to" not in lower and "already connected to" not in lower)
    )
    if failed:
        return False, output or f"No se pudo conectar por Wi-Fi a {endpoint}."
    return True, output


def parse_adb_devices(output: str) -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        meta: dict[str, str] = {}
        for token in parts[2:]:
            if ":" in token:
                k, v = token.split(":", 1)
                meta[k] = v
        devices.append({"serial": serial, "state": state, "meta": meta})
    return devices


def parse_getprop(output: str) -> dict[str, str]:
    props: dict[str, str] = {}
    for line in output.splitlines():
        m = re.match(r"^\[([^\]]+)\]:\s*\[(.*)\]\s*$", line.strip())
        if m:
            props[m.group(1)] = m.group(2)
    return props


def parse_displays(output: str) -> dict[str, Any]:
    resolutions: list[str] = []
    physical_ids: set[str] = set()

    for m in re.finditer(r'mBaseDisplayInfo=DisplayInfo\{.*?real\s+(\d+\s*x\s*\d+)', output):
        res = m.group(1).replace(" ", "")
        resolutions.append(res)

    for m in re.finditer(r"PhysicalDisplayId\{[^}]*\}", output):
        physical_ids.add(m.group(0))

    if not physical_ids:
        for m in re.finditer(r"DisplayDeviceInfo\{([^}]+)\}", output):
            chunk = m.group(1)
            unique_m = re.search(r'uniqueId="([^"]+)"', chunk)
            if unique_m and "virtual" not in unique_m.group(1).lower():
                physical_ids.add(unique_m.group(1))
            elif "internal" in chunk.lower() or "external" in chunk.lower():
                physical_ids.add(chunk[:40])

    if not resolutions:
        for m in re.finditer(r"\b(\d{3,4})\s*x\s*(\d{3,4})\b", output):
            w, h = int(m.group(1)), int(m.group(2))
            if w >= 480 and h >= 320:
                res = f"{w}x{h}"
                if res not in resolutions:
                    resolutions.append(res)

    count = max(len(physical_ids), len(resolutions) if len(resolutions) <= 4 else 0)
    if count == 0 and resolutions:
        count = 1
    return {
        "physical_count": count,
        "resolutions": resolutions,
        "matches_thor_dual_panel": ("1920x1080" in resolutions and "1240x1080" in resolutions),
    }


def detect_thor(props: dict[str, str], display_info: dict[str, Any]) -> dict[str, Any]:
    platform = props.get("ro.board.platform", "").strip().lower()
    soc_label = SOC_MAP.get(platform, f"Desconocido ({platform or 'n/d'})")
    id_blob = " ".join(
        props.get(k, "")
        for k in (
            "ro.product.manufacturer",
            "ro.product.brand",
            "ro.product.model",
            "ro.product.device",
            "ro.product.name",
        )
    ).lower()
    name_matches = ("ayn" in id_blob) or ("thor" in id_blob)
    dual_display = int(display_info.get("physical_count", 0)) >= 2
    confirmed = name_matches or dual_display
    reason = []
    if name_matches:
        reason.append("props coinciden con AYN/Thor")
    if dual_display:
        reason.append(f"{display_info.get('physical_count')} pantallas físicas detectadas")
    return {
        "is_thor_confirmed": confirmed,
        "reason": "; ".join(reason) if reason else "ni props ni recuento de pantallas confirman AYN Thor",
        "manufacturer": props.get("ro.product.manufacturer", ""),
        "brand": props.get("ro.product.brand", ""),
        "model": props.get("ro.product.model", ""),
        "device": props.get("ro.product.device", ""),
        "name": props.get("ro.product.name", ""),
        "platform": platform,
        "soc": soc_label,
        "build_id": props.get("ro.build.display.id", ""),
        "android_version": props.get("ro.build.version.release", ""),
        "security_patch": props.get("ro.build.version.security_patch", ""),
    }


def parse_battery(output: str) -> dict[str, Any]:
    level: int | None = None
    temp_c: float | None = None
    health_code: int | None = None
    status_code: int | None = None
    ac = usb = wireless = False

    for raw in output.splitlines():
        line = raw.strip()
        if line.startswith("level:"):
            try:
                level = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("temperature:"):
            try:
                raw_t = float(line.split(":", 1)[1].strip())
                temp_c = round(raw_t / 10.0, 1) if raw_t >= 100 or raw_t <= -100 else round(raw_t, 1)
            except ValueError:
                pass
        elif line.startswith("health:"):
            try:
                health_code = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("status:"):
            try:
                status_code = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("AC powered:"):
            ac = line.split(":", 1)[1].strip().lower() == "true"
        elif line.startswith("USB powered:"):
            usb = line.split(":", 1)[1].strip().lower() == "true"
        elif line.startswith("Wireless powered:"):
            wireless = line.split(":", 1)[1].strip().lower() == "true"

    health_map = {1: "unknown", 2: "good", 3: "overheat", 4: "dead", 5: "over_voltage", 6: "failure", 7: "cold"}
    status_map = {1: "unknown", 2: "charging", 3: "discharging", 4: "not_charging", 5: "full"}
    warnings: list[str] = []
    if level is not None and level < 20:
        warnings.append(f"Batería baja ({level}% < 20%). Cargar antes de instalar APKs.")
    if temp_c is not None and temp_c > 42.0:
        warnings.append(f"Temperatura elevada de batería ({temp_c} °C > 42 °C).")
    return {
        "level_percent": level,
        "temperature_c": temp_c,
        "health": health_map.get(health_code or 0, "unknown"),
        "charging_status": status_map.get(status_code or 0, "unknown"),
        "ac_powered": ac,
        "usb_powered": usb,
        "wireless_powered": wireless,
        "warnings": warnings,
    }


def parse_meminfo(output: str) -> dict[str, Any]:
    total_kb = avail_kb = None
    for line in output.splitlines():
        if line.startswith("MemTotal:"):
            m = re.search(r"(\d+)", line)
            if m:
                total_kb = int(m.group(1))
        elif line.startswith("MemAvailable:"):
            m = re.search(r"(\d+)", line)
            if m:
                avail_kb = int(m.group(1))
    return {
        "total_gb": round(total_kb / (1024 * 1024), 2) if total_kb is not None else None,
        "available_gb": round(avail_kb / (1024 * 1024), 2) if avail_kb is not None else None,
    }


def parse_df_k(output: str) -> list[dict[str, Any]]:
    volumes: list[dict[str, Any]] = []
    seen_mounts: set[str] = set()
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("Filesystem"):
            continue
        parts = stripped.split()
        if len(parts) < 6:
            continue
        try:
            total_kb = int(parts[1])
            used_kb = int(parts[2])
            avail_kb = int(parts[3])
        except ValueError:
            continue
        mount = parts[5]
        if mount in seen_mounts:
            continue
        seen_mounts.add(mount)
        total_gb = round(total_kb / (1024 * 1024), 2)
        free_gb = round(avail_kb / (1024 * 1024), 2)
        used_pct = round((used_kb / total_kb) * 100.0, 1) if total_kb > 0 else 0.0
        free_pct = round(100.0 - used_pct, 1)
        low_space = (free_pct < 10.0) or (free_gb < 5.0)
        volumes.append(
            {
                "filesystem": parts[0],
                "mount": mount,
                "total_gb": total_gb,
                "free_gb": free_gb,
                "used_percent": used_pct,
                "free_percent": free_pct,
                "low_space_warning": low_space,
            }
        )
    return volumes


def parse_security_patch_age(patch_date: str, today: datetime.date | None = None) -> int | None:
    if not patch_date:
        return None
    try:
        dt = datetime.date.fromisoformat(patch_date.strip())
    except ValueError:
        return None
    ref = today or datetime.date.today()
    return max((ref - dt).days, 0)


def parse_appops_packages(output: str) -> list[str]:
    pkgs: list[str] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("No ", "Error", "Exception")):
            continue
        if re.match(r"^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$", stripped):
            if stripped not in pkgs:
                pkgs.append(stripped)
        else:
            m = re.search(r"package=([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)", stripped)
            if m and m.group(1) not in pkgs:
                pkgs.append(m.group(1))
    return sorted(pkgs)


def parse_third_party_packages(output: str) -> list[str]:
    pkgs: list[str] = []
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("package:"):
            pkg = stripped.split(":", 1)[1].strip()
            if pkg and pkg not in pkgs:
                pkgs.append(pkg)
    return sorted(pkgs)


def is_allowlisted_installer(pkg: str) -> bool:
    if pkg in INSTALLER_ALLOWLIST:
        return True
    return any(pkg.startswith(prefix) for prefix in INSTALLER_PREFIX_ALLOWLIST)


def load_catalog(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def classify_packages(
    installed_third_party: list[str],
    catalog: dict[str, Any],
) -> dict[str, Any]:
    pkg_to_entry: dict[str, dict[str, Any]] = {}
    for section in ("emulators", "launchers", "utilities"):
        for item in catalog.get(section, []):
            pid = item.get("package_id")
            if pid:
                pkg_to_entry[pid] = {
                    "slug": item.get("slug"),
                    "name": item.get("name"),
                    "section": section,
                    "package_id": pid,
                }

    recognized: dict[str, list[dict[str, Any]]] = {
        "emulators": [],
        "launchers": [],
        "utilities": [],
    }
    unknown: list[str] = []
    for pkg in installed_third_party:
        if pkg in pkg_to_entry:
            entry = pkg_to_entry[pkg]
            recognized[entry["section"]].append(entry)
        else:
            unknown.append(pkg)

    return {
        "recognized": recognized,
        "unknown": unknown,
        "root_packages": sorted(p for p in installed_third_party if p in ROOT_PACKAGES),
    }


def evaluate_security(
    *,
    props: dict[str, str],
    tcp_port: str,
    http_proxy: str,
    private_dns_mode: str,
    accessibility_services: str,
    device_admins: list[str],
    install_packages_allowed: list[str],
    unknown_packages: list[str],
    unknown_sensitive_perms: dict[str, list[str]],
    root_packages: list[str],
    today: datetime.date | None = None,
) -> dict[str, Any]:
    alerts: list[str] = []
    warnings: list[str] = []

    vb_state = props.get("ro.boot.verifiedbootstate", "")
    flash_locked = props.get("ro.boot.flash.locked", "")
    debuggable = props.get("ro.debuggable", "")
    secure = props.get("ro.secure", "")
    patch_str = props.get("ro.build.version.security_patch", "")
    patch_age = parse_security_patch_age(patch_str, today=today)

    if vb_state and vb_state.lower() != "green":
        warnings.append(f"Verified Boot en estado '{vb_state}' (esperado: green).")
    if flash_locked == "0":
        warnings.append("Bootloader desbloqueado (ro.boot.flash.locked=0).")
    if debuggable == "1":
        alerts.append("Build con ro.debuggable=1.")
    if secure == "0":
        alerts.append("Build con ro.secure=0.")
    if root_packages:
        warnings.append(f"Paquetes de root detectados: {', '.join(root_packages)}.")

    if patch_age is not None and patch_age > 180:
        warnings.append(f"Parche de seguridad antiguo: {patch_str} ({patch_age} días > 180).")

    clean_tcp = tcp_port.strip()
    adb_tcp_active = clean_tcp not in ("", "0", "-1")
    if adb_tcp_active:
        warnings.append(
            f"ADB TCP legado activo en puerto {clean_tcp}. "
            "Se recomienda ejecutar 'adb usb' en redes públicas o no confiables."
        )

    clean_proxy = http_proxy.strip()
    proxy_active = clean_proxy.lower() not in ("", "null", ":0")
    if proxy_active:
        alerts.append(f"Proxy HTTP global activo: {clean_proxy}.")

    clean_acc = accessibility_services.strip()
    acc_enabled = [] if clean_acc.lower() in ("", "null") else [s for s in clean_acc.split(":") if s]

    suspicious_installers = [p for p in install_packages_allowed if not is_allowlisted_installer(p)]
    if suspicious_installers:
        warnings.append(
            f"Apps fuera de lista permitida con REQUEST_INSTALL_PACKAGES: {', '.join(suspicious_installers)}."
        )

    flagged_unknown_perms = {pkg: perms for pkg, perms in unknown_sensitive_perms.items() if perms}
    if flagged_unknown_perms:
        details = ", ".join(f"{pkg} ({'/'.join(perms)})" for pkg, perms in sorted(flagged_unknown_perms.items()))
        alerts.append(f"Apps de terceros desconocidas con permisos sensibles: {details}.")

    return {
        "verified_boot_state": vb_state or "unknown",
        "flash_locked": flash_locked or "unknown",
        "ro_debuggable": debuggable or "unknown",
        "ro_secure": secure or "unknown",
        "root_packages": root_packages,
        "security_patch": patch_str or "unknown",
        "security_patch_age_days": patch_age,
        "adb_tcp_port": clean_tcp or None,
        "adb_tcp_active": adb_tcp_active,
        "http_proxy": clean_proxy if proxy_active else None,
        "private_dns_mode": private_dns_mode.strip() or "default",
        "accessibility_services": acc_enabled,
        "device_admins": device_admins,
        "request_install_packages_allowed": install_packages_allowed,
        "suspicious_installers": suspicious_installers,
        "unknown_third_party_count": len(unknown_packages),
        "unknown_sensitive_permissions": flagged_unknown_perms,
        "alerts": alerts,
        "warnings": warnings,
    }


def evaluate_setup_state(
    classified_packages: dict[str, Any],
    rom_folders_found: list[str],
    device_info: dict[str, Any],
    health: dict[str, Any],
    security: dict[str, Any],
) -> dict[str, Any]:
    launchers_count = len(classified_packages.get("recognized", {}).get("launchers", []))
    emulators_count = len(classified_packages.get("recognized", {}).get("emulators", []))
    utilities_count = len(classified_packages.get("recognized", {}).get("utilities", []))
    has_rom_dirs = any(
        Path(p).name.lower() == "roms" for p in rom_folders_found
    )

    needs_initial_setup = (launchers_count == 0) and (emulators_count <= 1) and (not has_rom_dirs)

    warnings: list[str] = list(security.get("warnings", [])) + list(health.get("battery", {}).get("warnings", []))
    alerts: list[str] = list(security.get("alerts", []))

    if not device_info.get("is_thor_confirmed", False):
        warnings.append("Dispositivo NO confirmado como AYN Thor.")

    for vol in health.get("storage", []):
        if vol.get("low_space_warning"):
            warnings.append(
                f"Poco espacio en {vol['mount']} ({vol['free_gb']} GB libres, {vol['free_percent']}%)."
            )

    if alerts:
        traffic_light = "ALERTA"
    elif warnings:
        traffic_light = "AVISO"
    else:
        traffic_light = "OK"

    recommendation = (
        "Ejecutar flujo de Setup inicial"
        if needs_initial_setup
        else "Ejecutar revisión de actualizaciones"
    )

    return {
        "needs_initial_setup": needs_initial_setup,
        "state": "needs_setup" if needs_initial_setup else "configured",
        "counts": {
            "launchers": launchers_count,
            "emulators": emulators_count,
            "utilities": utilities_count,
            "rom_folders": len(rom_folders_found),
        },
        "traffic_light": traffic_light,
        "recommendation": recommendation,
        "warnings": warnings,
        "alerts": alerts,
    }


def adb_shell(serial: str, cmd: str, timeout: int = 20, adb_bin: str | None = None) -> str:
    exe = adb_bin or find_adb_binary() or "adb"
    res = run_cmd([exe, "-s", serial, "shell", cmd], timeout=timeout)
    return res.stdout if res.returncode == 0 else res.stdout + res.stderr


def find_external_sd_mounts(serial: str) -> list[str]:
    raw = adb_shell(serial, "ls -1 /storage 2>/dev/null || true")
    mounts: list[str] = []
    for line in raw.splitlines():
        name = line.strip()
        if not name or name in ("self", "emulated", "knox-emulated", "sdcard0"):
            continue
        if name.startswith("ls:") or "Permission denied" in name:
            continue
        mounts.append(f"/storage/{name}")
    return mounts


def check_rom_folders(serial: str, roots: list[str]) -> list[str]:
    found: list[str] = []
    for root in roots:
        checks = " ; ".join(
            f'[ -d "{root}/{folder}" ] && echo "{root}/{folder}"'
            for folder in ROM_FOLDER_CANDIDATES
        )
        raw = adb_shell(serial, checks)
        for line in raw.splitlines():
            p = line.strip()
            if p.startswith("/") and p not in found:
                found.append(p)
    return found


def parse_device_admins(output: str) -> list[str]:
    admins: list[str] = []
    in_section = False
    for line in output.splitlines():
        if "Enabled Device Admins" in line:
            in_section = True
            continue
        if in_section:
            if line.strip() == "" or line.lstrip().startswith("mPassword"):
                in_section = False
                continue
            m = re.search(r"([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+/[^\s:]+)", line)
            if m and m.group(1) not in admins:
                admins.append(m.group(1))
    return admins


def get_install_packages_allowed(serial: str) -> list[str]:
    raw = adb_shell(serial, "appops query-op REQUEST_INSTALL_PACKAGES allow 2>/dev/null || true")
    pkgs = parse_appops_packages(raw)
    if pkgs:
        return pkgs
    fallback = adb_shell(
        serial,
        "dumpsys package | grep -E 'pkg=Package\\{|android.permission.REQUEST_INSTALL_PACKAGES: granted=true' || true",
    )
    current = ""
    found: list[str] = []
    for line in fallback.splitlines():
        m = re.search(r"Package\{[0-9a-fA-F]+\s+([a-zA-Z0-9_.]+)\}", line)
        if m:
            current = m.group(1)
        elif "REQUEST_INSTALL_PACKAGES: granted=true" in line and current:
            if current not in found:
                found.append(current)
    return sorted(found)


def check_sensitive_perms_for_unknowns(serial: str, unknown_packages: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    if not unknown_packages:
        return result

    raw_overlay = adb_shell(serial, "appops query-op SYSTEM_ALERT_WINDOW allow 2>/dev/null || true")
    overlay_set = set(parse_appops_packages(raw_overlay))

    raw_storage = adb_shell(serial, "appops query-op MANAGE_EXTERNAL_STORAGE allow 2>/dev/null || true")
    storage_set = set(parse_appops_packages(raw_storage))

    for pkg in unknown_packages:
        perms: list[str] = []
        if pkg in overlay_set:
            perms.append("SYSTEM_ALERT_WINDOW")
        if pkg in storage_set:
            perms.append("MANAGE_EXTERNAL_STORAGE")
        if perms:
            result[pkg] = perms
    return result


def emit_output(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return

    status = data.get("status", "unknown")
    if status != "ok":
        print(f"Estado: {status}")
        if data.get("message"):
            print(data["message"])
        if data.get("install_command"):
            print(f"Comando CachyOS/Arch: {data['install_command']}")
        if data.get("usb_candidates"):
            print("Candidatos USB (lsusb):")
            for item in data["usb_candidates"]:
                print(f"  - {item}")
        if data.get("devices"):
            print("Dispositivos detectados:")
            for d in data["devices"]:
                print(f"  - {d['serial']} ({d['state']})")
        return

    dev = data["device"]
    health = data["health"]
    sec = data["security"]
    setup = data["setup_state"]
    print(f"=== Diagnóstico AYN Thor [{setup['traffic_light']}] ===")
    print(f"Serial: {data['serial']} ({data.get('connection_type', 'unknown')}) | Confirmado Thor: {dev['is_thor_confirmed']} ({dev['reason']})")
    print(f"Modelo: {dev['manufacturer']} {dev['model']} ({dev['device']}) | SoC: {dev['soc']}")
    print(f"Android: {dev['android_version']} | Build: {dev['build_id']} | Parche: {dev['security_patch']}")
    bat = health["battery"]
    print(f"Batería: {bat['level_percent']}% | {bat['temperature_c']} °C | {bat['charging_status']} ({bat['health']})")
    mem = health["memory"]
    print(f"RAM: {mem['available_gb']} GB libres / {mem['total_gb']} GB total")
    disp = health["displays"]
    print(f"Pantallas físicas: {disp['physical_count']} | Resoluciones: {', '.join(disp['resolutions']) or 'n/d'}")
    for vol in health["storage"]:
        flag = " [BAJO]" if vol["low_space_warning"] else ""
        print(f"Almacenamiento {vol['mount']}: {vol['free_gb']} GB libres / {vol['total_gb']} GB ({vol['used_percent']}% usado){flag}")
    print(f"Carpetas ROM/BIOS: {', '.join(health['rom_folders']) or 'ninguna detectada'}")
    print(f"Verified Boot: {sec['verified_boot_state']} | Flash locked: {sec['flash_locked']} | ADB TCP: {sec['adb_tcp_port'] or 'off'} | Proxy: {sec['http_proxy'] or 'off'}")
    print(f"Apps catálogo: launchers={setup['counts']['launchers']}, emulators={setup['counts']['emulators']}, utilities={setup['counts']['utilities']} | Desconocidas: {sec['unknown_third_party_count']}")
    if setup["alerts"]:
        print("ALERTAS:")
        for a in setup["alerts"]:
            print(f"  [ALERTA] {a}")
    if setup["warnings"]:
        print("AVISOS:")
        for w in setup["warnings"]:
            print(f"  [AVISO] {w}")
    print(f"Recomendación: {setup['recommendation']}")


def run_self_test() -> int:
    # 1. Detección Thor vs no-Thor
    thor_props = {
        "ro.product.manufacturer": "AYN",
        "ro.product.brand": "AYN",
        "ro.product.model": "Thor",
        "ro.product.device": "thor",
        "ro.product.name": "thor",
        "ro.board.platform": "kalama",
        "ro.build.display.id": "1.0.0",
        "ro.build.version.release": "13",
        "ro.build.version.security_patch": "2026-10-01",
    }
    thor_disp = parse_displays("DisplayDeviceInfo{uniqueId=\"local:0\"} real 1920 x 1080\nDisplayDeviceInfo{uniqueId=\"local:1\"} real 1240 x 1080")
    assert thor_disp["physical_count"] >= 2, f"Esperaba >=2 pantallas: {thor_disp}"
    dev_thor = detect_thor(thor_props, thor_disp)
    assert dev_thor["is_thor_confirmed"] is True
    assert dev_thor["soc"] == "Snapdragon 8 Gen 2 (Base/Pro/Max)"

    generic_props = {
        "ro.product.manufacturer": "Generic",
        "ro.product.brand": "Generic",
        "ro.product.model": "PhoneX",
        "ro.product.device": "phonex",
        "ro.product.name": "phonex",
        "ro.board.platform": "sm8450",
    }
    generic_disp = parse_displays("DisplayDeviceInfo{uniqueId=\"local:0\"} real 2400 x 1080")
    dev_generic = detect_thor(generic_props, generic_disp)
    assert dev_generic["is_thor_confirmed"] is False

    # 2. Consola vacía vs configurada
    catalog = {
        "launchers": [{"slug": "cocoon", "name": "Cocoon FE", "package_id": "rip.moth.cocoonshell"}],
        "emulators": [
            {"slug": "azahar", "name": "Azahar", "package_id": "org.azahar_emu.azahar"},
            {"slug": "watermelonds", "name": "WatermelonDS", "package_id": "me.magnum.melondualds"},
        ],
        "utilities": [{"slug": "obtainium", "name": "Obtainium", "package_id": "dev.imranr.obtainium"}],
    }
    empty_cls = classify_packages([], catalog)
    ok_sec = evaluate_security(
        props={"ro.boot.verifiedbootstate": "green", "ro.boot.flash.locked": "1", "ro.debuggable": "0", "ro.secure": "1", "ro.build.version.security_patch": "2026-11-01"},
        tcp_port="",
        http_proxy="null",
        private_dns_mode="opportunistic",
        accessibility_services="null",
        device_admins=[],
        install_packages_allowed=["dev.imranr.obtainium"],
        unknown_packages=[],
        unknown_sensitive_perms={},
        root_packages=[],
        today=datetime.date(2026, 12, 21),
    )
    ok_health = {
        "battery": parse_battery("level: 80\ntemperature: 310\nhealth: 2\nstatus: 2\nUSB powered: true\n"),
        "storage": parse_df_k("Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/fuse 100000000 20000000 80000000 20% /storage/emulated\n"),
    }
    empty_state = evaluate_setup_state(empty_cls, [], dev_thor, ok_health, ok_sec)
    assert empty_state["needs_initial_setup"] is True
    assert empty_state["traffic_light"] == "OK"
    assert empty_state["recommendation"] == "Ejecutar flujo de Setup inicial"

    cfg_cls = classify_packages(["rip.moth.cocoonshell", "org.azahar_emu.azahar", "me.magnum.melondualds"], catalog)
    cfg_state = evaluate_setup_state(cfg_cls, ["/storage/emulated/0/ROMs"], dev_thor, ok_health, ok_sec)
    assert cfg_state["needs_initial_setup"] is False
    assert cfg_state["state"] == "configured"
    assert cfg_state["recommendation"] == "Ejecutar revisión de actualizaciones"

    # 3. Alertas de seguridad y batería
    bad_bat = parse_battery("level: 14\ntemperature: 455\nhealth: 3\nstatus: 3\n")
    assert len(bad_bat["warnings"]) == 2, f"Esperaba 2 avisos batería: {bad_bat}"
    bad_sec = evaluate_security(
        props={"ro.boot.verifiedbootstate": "orange", "ro.boot.flash.locked": "0", "ro.debuggable": "0", "ro.secure": "1", "ro.build.version.security_patch": "2025-01-01"},
        tcp_port="5555",
        http_proxy="127.0.0.1:8080",
        private_dns_mode="off",
        accessibility_services="com.unknown.app/.Svc",
        device_admins=[],
        install_packages_allowed=["com.evil.installer"],
        unknown_packages=["com.evil.installer"],
        unknown_sensitive_perms={"com.evil.installer": ["SYSTEM_ALERT_WINDOW"]},
        root_packages=[],
        today=datetime.date(2026, 12, 21),
    )
    assert bad_sec["adb_tcp_active"] is True
    assert any("5555" in w for w in bad_sec["warnings"]), f"Esperaba aviso suave por TCP 5555: {bad_sec['warnings']}"
    assert not any("5555" in a for a in bad_sec["alerts"]), f"TCP 5555 no debe estar en alerts: {bad_sec['alerts']}"
    assert bad_sec["http_proxy"] == "127.0.0.1:8080"
    assert bad_sec["security_patch_age_days"] > 180
    assert "com.evil.installer" in bad_sec["suspicious_installers"]
    assert "com.evil.installer" in bad_sec["unknown_sensitive_permissions"]
    bad_state = evaluate_setup_state(empty_cls, [], dev_generic, {"battery": bad_bat, "storage": []}, bad_sec)
    assert bad_state["traffic_light"] == "ALERTA"

    # 3b. Wi-Fi TLS limpio vs ADB TCP legado (IP de documentación RFC 5737)
    assert detect_connection_type("192.0.2.50:41235") == "wifi"
    assert detect_connection_type("adb-THOR-xyz._adb-tls-connect._tcp") == "wifi"
    assert detect_connection_type("THOR12345") == "usb"
    wifi_tls_sec = evaluate_security(
        props={"ro.boot.verifiedbootstate": "green", "ro.boot.flash.locked": "1", "ro.debuggable": "0", "ro.secure": "1", "ro.build.version.security_patch": "2026-11-01"},
        tcp_port="",
        http_proxy="null",
        private_dns_mode="opportunistic",
        accessibility_services="null",
        device_admins=[],
        install_packages_allowed=["dev.imranr.obtainium"],
        unknown_packages=[],
        unknown_sensitive_perms={},
        root_packages=[],
        today=datetime.date(2026, 12, 21),
    )
    assert wifi_tls_sec["adb_tcp_active"] is False
    assert wifi_tls_sec["alerts"] == [] and wifi_tls_sec["warnings"] == []
    wifi_tls_state = evaluate_setup_state(empty_cls, [], dev_thor, ok_health, wifi_tls_sec)
    assert wifi_tls_state["traffic_light"] == "OK"

    # 4. USB / Wi-Fi / sin adb / sin dispositivo (parsing sin traceback)
    cands = find_usb_candidates("Bus 001 Device 005: ID 05c6:9091 Qualcomm, Inc. Android Device")
    assert len(cands) == 1
    assert parse_adb_devices("List of devices attached\n\n") == []
    unauth = parse_adb_devices("List of devices attached\nTHOR123\tunauthorized usb:1-2\n")
    assert len(unauth) == 1 and unauth[0]["state"] == "unauthorized"

    # 5. Fallback de ~/Android/Sdk/platform-tools/adb cuando adb no está en PATH
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as td:
        fake_home = Path(td)
        fake_adb = fake_home / "Android" / "Sdk" / "platform-tools" / "adb"
        fake_adb.parent.mkdir(parents=True, exist_ok=True)
        fake_adb.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_adb.chmod(0o755)
        with patch.object(shutil, "which", return_value=None), patch.object(Path, "home", return_value=fake_home), patch.dict(
            os.environ, {"ANDROID_HOME": "", "ANDROID_SDK_ROOT": ""}, clear=False
        ):
            resolved = find_adb_binary()
            assert resolved == str(fake_adb), f"Fallback SDK adb falló: {resolved!r}"

    print("SELF-TEST OK: thor_check.py (6/6 escenarios verificados)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico completo de AYN Thor vía ADB (USB o Wi-Fi).")
    parser.add_argument("--serial", help="Serial ADB específico cuando hay varios dispositivos")
    parser.add_argument("--wifi", metavar="IP:PUERTO", help="Conectar por ADB inalámbrico (adb connect IP:PUERTO) antes de diagnosticar")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Ruta a resources/catalog.json")
    parser.add_argument("--json", action="store_true", help="Emitir salida en formato JSON")
    parser.add_argument("--force-device", action="store_true", help="No marcar bloqueo si no se confirma AYN Thor")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar autopruebas sin dispositivo físico")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    adb_bin = find_adb_binary()
    if adb_bin is None:
        usb_candidates: list[str] = []
        if shutil.which("lsusb") is not None:
            lsusb_res = run_cmd(["lsusb"])
            if lsusb_res.returncode == 0:
                usb_candidates = find_usb_candidates(lsusb_res.stdout)
        payload = {
            "status": "adb_missing",
            "message": "No se encontró 'adb' en PATH ni en ~/Android/Sdk/platform-tools/adb. Instala android-tools y reglas udev antes de continuar.",
            "install_command": ARCH_INSTALL_CMD,
            "usb_candidates": usb_candidates,
        }
        emit_output(payload, args.json)
        return 2

    requested_serial = args.serial
    if args.wifi:
        ok, wifi_msg = connect_adb_wifi(args.wifi, adb_bin=adb_bin)
        if not ok:
            emit_output(
                {
                    "status": "wifi_connect_failed",
                    "endpoint": args.wifi,
                    "message": f"Falló 'adb connect {args.wifi}': {wifi_msg}",
                },
                args.json,
            )
            return 2
        if not requested_serial:
            requested_serial = args.wifi

    dev_res = run_cmd([adb_bin, "devices", "-l"])
    if dev_res.returncode != 0:
        emit_output(
            {
                "status": "adb_error",
                "message": (dev_res.stderr or dev_res.stdout).strip() or "Error ejecutando adb devices -l",
            },
            args.json,
        )
        return 2

    devices = parse_adb_devices(dev_res.stdout)
    if not devices:
        emit_output(
            {
                "status": "no_device",
                "message": (
                    "No hay dispositivos Android detectados por ADB. "
                    "Conéctate por Wi-Fi (Depuración inalámbrica, --wifi IP:PUERTO) o por USB "
                    "(Depuración USB y modo 'Transferencia de archivos' MTP)."
                ),
            },
            args.json,
        )
        return 2

    if requested_serial:
        matched = [d for d in devices if d["serial"] == requested_serial]
        if not matched:
            emit_output(
                {
                    "status": "device_not_found",
                    "message": f"No se encontró el serial '{requested_serial}'.",
                    "devices": devices,
                },
                args.json,
            )
            return 2
        target = matched[0]
    elif len(devices) > 1:
        emit_output(
            {
                "status": "multiple_devices",
                "message": "Hay múltiples dispositivos conectados. Usa --serial <id>.",
                "devices": devices,
            },
            args.json,
        )
        return 2
    else:
        target = devices[0]

    serial = target["serial"]
    state = target["state"]
    if state == "unauthorized":
        emit_output(
            {
                "status": "unauthorized",
                "serial": serial,
                "message": "Dispositivo no autorizado. Acepta la huella RSA de Depuración USB en la pantalla de la AYN Thor.",
            },
            args.json,
        )
        return 2
    if state != "device":
        emit_output(
            {
                "status": state,
                "serial": serial,
                "message": f"Dispositivo en estado '{state}'. Reconecta el cable USB o reinicia el servidor ADB.",
            },
            args.json,
        )
        return 2

    catalog = load_catalog(args.catalog)
    props = parse_getprop(adb_shell(serial, "getprop"))
    display_info = parse_displays(adb_shell(serial, "dumpsys display"))
    device_info = detect_thor(props, display_info)

    battery = parse_battery(adb_shell(serial, "dumpsys battery"))
    memory = parse_meminfo(adb_shell(serial, "cat /proc/meminfo"))
    sd_mounts = find_external_sd_mounts(serial)
    df_targets = " ".join(["/data", "/storage/emulated", *sd_mounts])
    storage = parse_df_k(adb_shell(serial, f"df -k {df_targets} 2>/dev/null || df -k /data"))
    rom_folders = check_rom_folders(serial, ["/storage/emulated/0", *sd_mounts])

    health = {
        "battery": battery,
        "memory": memory,
        "displays": display_info,
        "storage": storage,
        "external_sd_mounts": sd_mounts,
        "rom_folders": rom_folders,
    }

    third_party = parse_third_party_packages(adb_shell(serial, "pm list packages -3"))
    classified = classify_packages(third_party, catalog)
    tcp_port = adb_shell(serial, "getprop service.adb.tcp.port")
    http_proxy = adb_shell(serial, "settings get global http_proxy")
    private_dns_mode = adb_shell(serial, "settings get global private_dns_mode")
    acc_services = adb_shell(serial, "settings get secure enabled_accessibility_services")
    device_admins = parse_device_admins(adb_shell(serial, "dumpsys device_policy"))
    installers_allowed = get_install_packages_allowed(serial)
    unknown_sensitive = check_sensitive_perms_for_unknowns(serial, classified["unknown"])

    security = evaluate_security(
        props=props,
        tcp_port=tcp_port,
        http_proxy=http_proxy,
        private_dns_mode=private_dns_mode,
        accessibility_services=acc_services,
        device_admins=device_admins,
        install_packages_allowed=installers_allowed,
        unknown_packages=classified["unknown"],
        unknown_sensitive_perms=unknown_sensitive,
        root_packages=classified["root_packages"],
    )

    setup_state = evaluate_setup_state(classified, rom_folders, device_info, health, security)
    result = {
        "status": "ok",
        "serial": serial,
        "connection_type": detect_connection_type(serial),
        "force_device": bool(args.force_device),
        "device": device_info,
        "health": health,
        "packages": classified,
        "security": security,
        "setup_state": setup_state,
    }
    emit_output(result, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
