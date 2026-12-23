#!/usr/bin/env python3
"""Actualización y bootstrap seguro de emuladores, launchers, utilidades y packs para AYN Thor vía ADB (USB o Wi-Fi)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG = SCRIPT_DIR.parent / "resources" / "catalog.json"
DOWNLOAD_DIR = Path("/tmp/ayn-thor-updates")

ALLOWED_DOWNLOAD_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "raw.githubusercontent.com",
    "release-assets.githubusercontent.com",
}

EXCLUDED_ASSET_SUFFIXES = (".aab", ".sha256", ".sha256sum", ".sig", ".idsig")
SUPPORTED_LAUNCHERS = ("cocoon", "console-launcher", "jarngreipr", "iisu", "daijisho")

ESSENTIAL_BASE = [
    "obtainium",
    "mjolnir",
    "watermelonds",
    "azahar",
    "flycast",
    "syncthing-fork",
]
FULL_EXTRA = [
    "azahar-rf",
    "cemu-ds",
    "bifrost",
    "clustertune",
    "pixel-guide",
    "vita3k",
]


def run_cmd(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def load_catalog(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_download_url(url: str) -> tuple[bool, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https":
        return False, f"Esquema no permitido ({parsed.scheme}); solo se admite https://"
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_DOWNLOAD_HOSTS:
        return False, f"Dominio no permitido ({host}); permitidos: {sorted(ALLOWED_DOWNLOAD_HOSTS)}"
    return True, "ok"


def normalize_version(ver: str | None) -> str:
    if not ver:
        return ""
    s = ver.strip().lower()
    s = re.sub(r"^(?:release|build|ver|v)[\s._-]*", "", s)
    return s


def _tokenize_version(ver: str) -> list[tuple[int, Any]]:
    norm = normalize_version(ver)
    tokens: list[tuple[int, Any]] = []
    for part in re.findall(r"\d+|[a-z]+", norm):
        if part.isdigit():
            tokens.append((1, int(part)))
        else:
            tokens.append((0, part))
    return tokens


def is_hex_commit(ver: str) -> bool:
    norm = normalize_version(ver)
    return bool(re.fullmatch(r"[0-9a-f]{7,40}", norm))


def compare_versions(installed: str | None, remote: str | None) -> str:
    """Devuelve: 'install_new', 'up_to_date', 'update_available', 'newer_local', o 'unknown'."""
    if not installed and remote:
        return "install_new"
    if not remote:
        return "unknown"
    ni = normalize_version(installed)
    nr = normalize_version(remote)
    if ni == nr:
        return "up_to_date"
    if is_hex_commit(ni) and is_hex_commit(nr):
        return "up_to_date" if ni.startswith(nr[:7]) or nr.startswith(ni[:7]) else "update_available"

    ti = _tokenize_version(ni)
    tr = _tokenize_version(nr)
    # Quita sufijos conocidos de build/prefix como 'beta' si ambas tienen estructura comparable
    for a, b in zip(ti, tr):
        if a[0] == b[0]:
            if a[1] < b[1]:
                return "update_available"
            if a[1] > b[1]:
                return "newer_local"
        else:
            return "update_available"
    if len(ti) < len(tr):
        return "update_available"
    if len(ti) > len(tr):
        return "newer_local"
    return "up_to_date"


def select_release_asset(
    assets: list[dict[str, Any]],
    primary_regex: str | None,
    fallback_regex: str | None = None,
) -> dict[str, Any] | None:
    if not assets or not primary_regex:
        return None

    def _filter(regex_str: str) -> list[dict[str, Any]]:
        pat = re.compile(regex_str, re.IGNORECASE)
        regex_mentions_x86 = "x86" in regex_str.lower()
        candidates: list[dict[str, Any]] = []
        for asset in assets:
            name = str(asset.get("name", ""))
            lower = name.lower()
            if lower.endswith(EXCLUDED_ASSET_SUFFIXES):
                continue
            if not regex_mentions_x86 and ("x86_64" in lower or re.search(r"(?:^|[-_.])x86(?:$|[-_.])", lower)):
                continue
            if pat.search(name):
                candidates.append(asset)
        return candidates

    matches = _filter(primary_regex)
    if not matches and fallback_regex:
        matches = _filter(fallback_regex)
    if not matches:
        return None

    def _score(asset: dict[str, Any]) -> tuple[int, int, str]:
        lower = str(asset.get("name", "")).lower()
        arm64 = 1 if ("arm64" in lower or "aarch64" in lower) else 0
        non_debug = 0 if "debug" in lower else 1
        return (arm64, non_debug, lower)

    matches.sort(key=_score, reverse=True)
    return matches[0]


def find_checksum_asset(assets: list[dict[str, Any]], target_name: str) -> dict[str, Any] | None:
    lower_target = target_name.lower()
    exact_names = {f"{lower_target}.sha256", f"{lower_target}.sha256sum"}
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if name in exact_names:
            return asset
    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if name.endswith((".sha256", ".sha256sum")) and lower_target.replace(".apk", "") in name:
            return asset
    return None


def parse_sha256_text(text: str, filename: str | None = None) -> str | None:
    target = filename.lower() if filename else None
    fallback: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m_pair = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line)
        if m_pair:
            digest = m_pair.group(1).lower()
            entry_name = Path(m_pair.group(2).strip()).name.lower()
            if target and entry_name == target:
                return digest
            if fallback is None:
                fallback = digest
            continue
        m_only = re.fullmatch(r"([0-9a-fA-F]{64})", line)
        if m_only and fallback is None:
            fallback = m_only.group(1).lower()
    return fallback


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sha256_file(file_path: Path, checksum_text: str) -> tuple[bool, str, str | None]:
    actual = compute_sha256(file_path)
    expected = parse_sha256_text(checksum_text, filename=file_path.name)
    if expected is None:
        return False, actual, None
    return (actual.lower() == expected.lower()), actual, expected


def build_bootstrap_slugs(profile: str, launcher: str) -> list[str]:
    if launcher not in SUPPORTED_LAUNCHERS:
        raise ValueError(f"Launcher no soportado: {launcher}. Opciones: {', '.join(SUPPORTED_LAUNCHERS)}")
    slugs = ["obtainium", "mjolnir", launcher, "watermelonds", "azahar", "flycast", "syncthing-fork"]
    if profile == "full":
        for extra in FULL_EXTRA:
            if extra not in slugs:
                slugs.append(extra)
    return slugs


def build_catalog_index(catalog: dict[str, Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for section in ("emulators", "launchers", "utilities", "drivers"):
        for item in catalog.get(section, []):
            entry = dict(item)
            entry["_section"] = section
            index[item["slug"]] = entry
    return index


def plan_updates(
    entries: list[dict[str, Any]],
    installed_versions: dict[str, str | None],
    remote_releases: dict[str, dict[str, Any] | None],
) -> list[dict[str, Any]]:
    plan: list[dict[str, Any]] = []
    for entry in entries:
        slug = entry["slug"]
        pkg = entry.get("package_id")
        installed = installed_versions.get(pkg) if pkg else None
        repo = entry.get("repo")
        regex = entry.get("apk_regex") or entry.get("asset_regex")
        fallback_regex = entry.get("apk_fallback_regex")

        if not repo or not regex:
            plan.append(
                {
                    "slug": slug,
                    "name": entry.get("name", slug),
                    "section": entry.get("_section", entry.get("category", "unknown")),
                    "package_id": pkg,
                    "installed_version": installed,
                    "remote_version": None,
                    "action": "manual_or_obtainium",
                    "url": entry.get("url"),
                    "save_warning": bool(entry.get("save_warning", False)),
                    "note": "Actualizar vía Obtainium (pack RJNY) o web oficial.",
                }
            )
            continue

        rel = remote_releases.get(slug)
        if not rel:
            plan.append(
                {
                    "slug": slug,
                    "name": entry.get("name", slug),
                    "section": entry.get("_section", entry.get("category", "unknown")),
                    "package_id": pkg,
                    "installed_version": installed,
                    "remote_version": None,
                    "action": "release_unavailable",
                    "url": entry.get("url"),
                    "save_warning": bool(entry.get("save_warning", False)),
                    "note": "No se pudo consultar una release válida en GitHub.",
                }
            )
            continue

        tag = rel.get("tag_name") or rel.get("name") or ""
        assets = rel.get("assets") or []
        asset = select_release_asset(assets, regex, fallback_regex)
        if not asset:
            plan.append(
                {
                    "slug": slug,
                    "name": entry.get("name", slug),
                    "section": entry.get("_section", entry.get("category", "unknown")),
                    "package_id": pkg,
                    "installed_version": installed,
                    "remote_version": tag,
                    "action": "manual_or_obtainium",
                    "url": entry.get("url"),
                    "save_warning": bool(entry.get("save_warning", False)),
                    "note": "La release no incluye un APK/asset directo coincidente (ej. parche/script).",
                }
            )
            continue

        checksum_asset = find_checksum_asset(assets, asset["name"])
        cmp_state = compare_versions(installed, tag)
        if entry.get("_section") == "drivers":
            action = "download_driver"
        elif cmp_state == "install_new":
            action = "install"
        elif cmp_state == "update_available":
            action = "update"
        else:
            action = "up_to_date" if cmp_state == "up_to_date" else cmp_state

        plan.append(
            {
                "slug": slug,
                "name": entry.get("name", slug),
                "section": entry.get("_section", entry.get("category", "unknown")),
                "package_id": pkg,
                "installed_version": installed,
                "remote_version": tag,
                "action": action,
                "asset_name": asset["name"],
                "asset_url": asset["browser_download_url"],
                "checksum_asset": checksum_asset["name"] if checksum_asset else None,
                "checksum_url": checksum_asset["browser_download_url"] if checksum_asset else None,
                "save_warning": bool(entry.get("save_warning", False)),
                "note": entry.get("dual_screen_note", ""),
            }
        )
    return plan


def gh_is_authenticated() -> bool:
    if shutil.which("gh") is None:
        return False
    res = run_cmd(["gh", "auth", "status"], timeout=10)
    return res.returncode == 0


def fetch_github_json(api_path: str, use_gh: bool) -> Any:
    if use_gh:
        res = run_cmd(["gh", "api", api_path], timeout=25)
        if res.returncode == 0:
            return json.loads(res.stdout)
    url = f"https://api.github.com/{api_path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ayn-thor-skill/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_release_for_entry(entry: dict[str, Any], use_gh: bool) -> dict[str, Any] | None:
    repo = entry.get("repo")
    if not repo:
        return None
    include_pre = bool(entry.get("include_prerelease", False))
    regex = entry.get("apk_regex") or entry.get("asset_regex")
    fallback_regex = entry.get("apk_fallback_regex")

    try:
        if not include_pre:
            try:
                latest = fetch_github_json(f"repos/{repo}/releases/latest", use_gh)
                if isinstance(latest, dict) and not latest.get("draft"):
                    return latest
            except Exception:
                pass
        releases = fetch_github_json(f"repos/{repo}/releases?per_page=10", use_gh)
        if not isinstance(releases, list):
            return None
        for rel in releases:
            if not isinstance(rel, dict) or rel.get("draft"):
                continue
            if not include_pre and rel.get("prerelease"):
                continue
            if not regex:
                return rel
            if select_release_asset(rel.get("assets") or [], regex, fallback_regex):
                return rel
        # Fallback: devuelve la primera no-draft (y no-prerelease si corresponde)
        for rel in releases:
            if isinstance(rel, dict) and not rel.get("draft") and (include_pre or not rel.get("prerelease")):
                return rel
    except Exception:
        return None
    return None


class _AllowlistedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request:
        ok, reason = validate_download_url(newurl)
        if not ok:
            raise urllib.error.URLError(f"Redirección bloqueada: {reason} ({newurl})")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_verified(url: str, dst: Path) -> Path:
    ok, reason = validate_download_url(url)
    if not ok:
        raise ValueError(f"URL rechazada: {reason} ({url})")
    dst.parent.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(_AllowlistedRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": "ayn-thor-skill/1.0"})
    with opener.open(req, timeout=60) as resp:
        final_url = resp.geturl()
        ok_final, reason_final = validate_download_url(final_url)
        if not ok_final:
            raise ValueError(f"URL final rechazada tras redirección: {reason_final} ({final_url})")
        with dst.open("wb") as out:
            shutil.copyfileobj(resp, out)
    return dst


def get_installed_version(serial: str, package_id: str) -> str | None:
    res = run_cmd(["adb", "-s", serial, "shell", f"dumpsys package {package_id} 2>/dev/null"])
    if res.returncode != 0:
        return None
    m_name = re.search(r"versionName=([^\s]+)", res.stdout)
    if m_name:
        return m_name.group(1).strip()
    m_code = re.search(r"versionCode=(\d+)", res.stdout)
    if m_code:
        return m_code.group(1).strip()
    return None


def get_battery_level(serial: str) -> int | None:
    res = run_cmd(["adb", "-s", serial, "shell", "dumpsys battery"])
    if res.returncode != 0:
        return None
    m = re.search(r"^\s*level:\s*(\d+)\s*$", res.stdout, re.MULTILINE)
    return int(m.group(1)) if m else None


def is_thor_device(serial: str) -> bool:
    props_out = run_cmd(["adb", "-s", serial, "shell", "getprop"]).stdout.lower()
    if "ayn" in props_out or "thor" in props_out:
        return True
    disp_out = run_cmd(["adb", "-s", serial, "shell", "dumpsys display"]).stdout
    phys = set(re.findall(r"PhysicalDisplayId\{[^}]*\}", disp_out))
    return len(phys) >= 2


def connect_adb_wifi(endpoint: str) -> tuple[bool, str]:
    """Ejecuta `adb connect <endpoint>` antes de seleccionar el serial ADB."""
    if shutil.which("adb") is None:
        return False, "No se encontró 'adb' en PATH."
    res = run_cmd(["adb", "connect", endpoint], timeout=15)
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


def pick_adb_serial(devices_output: str, requested: str | None) -> tuple[str | None, str | None]:
    """Selecciona un serial ADB online (USB, IP:puerto o mDNS TLS) desde la salida de `adb devices`."""
    online: list[str] = []
    for raw in devices_output.splitlines():
        line = raw.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            online.append(parts[0])
    if requested:
        return (requested, None) if requested in online else (None, f"Serial '{requested}' no disponible.")
    if not online:
        return None, "No hay dispositivos ADB en estado 'device'."
    if len(online) > 1:
        return None, f"Múltiples dispositivos ADB ({', '.join(online)}); usa --serial."
    return online[0], None


def select_adb_serial(requested: str | None) -> tuple[str | None, str | None]:
    if shutil.which("adb") is None:
        return None, "No se encontró 'adb' en PATH."
    res = run_cmd(["adb", "devices"])
    if res.returncode != 0:
        return None, (res.stderr or res.stdout).strip()
    return pick_adb_serial(res.stdout, requested)


def handle_obtainium_packs(catalog: dict[str, Any], use_gh: bool, apply: bool, serial: str | None) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for pack in catalog.get("obtainium_packs", []):
        repo = pack.get("repo")
        slug = pack.get("slug")
        url: str | None = pack.get("raw_url")
        filename = pack.get("raw_path") or f"{slug}.json"
        if not url and repo:
            rel = fetch_release_for_entry({"repo": repo, "include_prerelease": False, "asset_regex": pack.get("asset_regex")}, use_gh)
            if rel:
                asset = select_release_asset(rel.get("assets") or [], pack.get("asset_regex"))
                if asset:
                    url = asset["browser_download_url"]
                    filename = asset["name"]
        entry = {"slug": slug, "repo": repo, "filename": filename, "url": url, "status": "dry_run"}
        if apply and url and serial:
            dst = download_verified(url, DOWNLOAD_DIR / filename)
            sha = compute_sha256(dst)
            run_cmd(["adb", "-s", serial, "shell", "mkdir -p /sdcard/Download/Obtainium"])
            push = run_cmd(["adb", "-s", serial, "push", str(dst), f"/sdcard/Download/Obtainium/{filename}"])
            entry["sha256"] = sha
            entry["status"] = "pushed" if push.returncode == 0 else f"push_error: {(push.stderr or push.stdout).strip()}"
        elif not url:
            entry["status"] = "unavailable"
        results.append(entry)
    return results


def print_plan(payload: dict[str, Any]) -> None:
    mode = "APPLY" if payload["apply"] else "DRY-RUN"
    print(f"=== Plan de actualización AYN Thor [{mode}] ===")
    for item in payload["plan"]:
        inst = item.get("installed_version") or "-"
        rem = item.get("remote_version") or "-"
        extra = " [BACKUP SAVES]" if item.get("save_warning") and item["action"] in ("install", "update") else ""
        print(f"- {item['slug']:<20} {item['action']:<20} local={inst:<14} remoto={rem}{extra}")
        if item.get("result"):
            print(f"    -> {item['result']}")
        elif item["action"] == "manual_or_obtainium" and item.get("url"):
            print(f"    -> {item['note']} ({item['url']})")
    if payload.get("obtainium_packs"):
        print("Packs Obtainium:")
        for p in payload["obtainium_packs"]:
            print(f"- {p['slug']}: {p['status']} ({p.get('filename')})")


def run_self_test() -> int:
    # 1. Comparación de versiones
    assert compare_versions("v1.7.5", "v1.7.6") == "update_available"
    assert compare_versions("beta-3.12", "beta-3.13") == "update_available"
    assert compare_versions("2127.1.0", "2127.1.1") == "update_available"
    assert compare_versions("abc1234", "def5678") == "update_available"
    assert compare_versions("v1.7.6", "1.7.6") == "up_to_date"
    assert compare_versions(None, "v1.0.0") == "install_new"

    # 2. Selección de assets APK
    assets = [
        {"name": "app-x86_64-release.apk", "browser_download_url": "https://github.com/a/b/x86.apk"},
        {"name": "app-arm64-v8a-release.apk", "browser_download_url": "https://github.com/a/b/arm64.apk"},
        {"name": "app-arm64-v8a-release.apk.sha256", "browser_download_url": "https://github.com/a/b/arm64.sha256"},
        {"name": "app-release.aab", "browser_download_url": "https://github.com/a/b/app.aab"},
        {"name": "app-arm64-v8a-release.apk.idsig", "browser_download_url": "https://github.com/a/b/arm64.idsig"},
    ]
    sel = select_release_asset(assets, r"app-arm64-v8a-release\.apk$")
    assert sel is not None and sel["name"] == "app-arm64-v8a-release.apk"
    chk = find_checksum_asset(assets, sel["name"])
    assert chk is not None and chk["name"].endswith(".sha256")

    az_assets = [
        {"name": "azahar-android-googleplay-2127.1.1.apk", "browser_download_url": "https://github.com/a/b/gp.apk"},
        {"name": "azahar-android-vanilla-2127.1.1.apk", "browser_download_url": "https://github.com/a/b/van.apk"},
    ]
    az_sel = select_release_asset(az_assets, r"azahar-android-vanilla-.*\.apk$", r"azahar-android-googleplay-.*\.apk$")
    assert az_sel is not None and "vanilla" in az_sel["name"]

    # 3. Validación de URLs HTTPS y dominios
    assert validate_download_url("https://github.com/org/repo/releases/download/v1/app.apk")[0] is True
    assert validate_download_url("https://release-assets.githubusercontent.com/abc/app.apk")[0] is True
    assert validate_download_url("http://github.com/org/repo/app.apk")[0] is False
    assert validate_download_url("https://evil.example.com/app.apk")[0] is False

    # 4. Verificación SHA-256 válida e inválida
    tmp_file = DOWNLOAD_DIR / ".selftest-tmp.bin"
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    tmp_file.write_bytes(b"ayn-thor-checksum-test")
    good_hash = hashlib.sha256(b"ayn-thor-checksum-test").hexdigest()
    ok_pair, _, exp_pair = verify_sha256_file(tmp_file, f"{good_hash}  .selftest-tmp.bin\n")
    assert ok_pair is True and exp_pair == good_hash
    ok_only, _, _ = verify_sha256_file(tmp_file, f"{good_hash}\n")
    assert ok_only is True
    bad_ok, _, _ = verify_sha256_file(tmp_file, f"{'0' * 64}  .selftest-tmp.bin\n")
    assert bad_ok is False
    tmp_file.unlink(missing_ok=True)

    # 5. Plan dry-run y perfiles bootstrap
    ess = build_bootstrap_slugs("essential", "cocoon")
    assert ess == ["obtainium", "mjolnir", "cocoon", "watermelonds", "azahar", "flycast", "syncthing-fork"]
    full = build_bootstrap_slugs("full", "jarngreipr")
    assert "jarngreipr" in full and "cemu-ds" in full and "vita3k" in full

    sample_entries = [
        {"slug": "obtainium", "name": "Obtainium", "_section": "utilities", "package_id": "dev.imranr.obtainium", "repo": "ImranR98/Obtainium", "apk_regex": r"app-arm64-v8a-release\.apk$", "save_warning": False},
        {"slug": "dolphin", "name": "Dolphin", "_section": "emulators", "package_id": "org.dolphinemu.dolphinemu", "repo": None, "apk_regex": None, "url": "https://dolphin-emu.org/download/", "save_warning": True},
    ]
    plan = plan_updates(
        sample_entries,
        {"dev.imranr.obtainium": "v1.0.0", "org.dolphinemu.dolphinemu": "2409"},
        {"obtainium": {"tag_name": "v1.1.0", "assets": assets}},
    )
    assert plan[0]["action"] == "update"
    assert plan[1]["action"] == "manual_or_obtainium"

    # 6. Selección de seriales USB y Wi-Fi (IP:puerto y mDNS TLS)
    usb_out = "List of devices attached\nTHOR12345\tdevice\n"
    assert pick_adb_serial(usb_out, None) == ("THOR12345", None)
    wifi_ip_out = "List of devices attached\n192.168.1.50:41235\tdevice\n"
    assert pick_adb_serial(wifi_ip_out, None) == ("192.168.1.50:41235", None)
    assert pick_adb_serial(wifi_ip_out, "192.168.1.50:41235") == ("192.168.1.50:41235", None)
    wifi_mdns_out = "List of devices attached\nadb-THOR-xyz._adb-tls-connect._tcp\tdevice\n"
    assert pick_adb_serial(wifi_mdns_out, None) == ("adb-THOR-xyz._adb-tls-connect._tcp", None)
    mixed_out = (
        "List of devices attached\n"
        "THOR12345\tdevice\n"
        "192.168.1.50:41235\tdevice\n"
        "adb-THOR-xyz._adb-tls-connect._tcp\tdevice\n"
    )
    assert pick_adb_serial(mixed_out, None)[0] is None
    assert pick_adb_serial(mixed_out, "adb-THOR-xyz._adb-tls-connect._tcp") == ("adb-THOR-xyz._adb-tls-connect._tcp", None)
    assert pick_adb_serial(mixed_out, "192.168.1.99:41235")[0] is None

    print("SELF-TEST OK: thor_update.py (6/6 escenarios verificados)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Comprueba y aplica actualizaciones para AYN Thor vía ADB (USB o Wi-Fi).")
    parser.add_argument("--serial", help="Serial ADB específico (USB, IP:puerto o mDNS TLS)")
    parser.add_argument("--wifi", metavar="IP:PUERTO", help="Conectar por ADB inalámbrico (adb connect IP:PUERTO) antes de continuar")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Ruta a resources/catalog.json")
    parser.add_argument("--force-device", action="store_true", help="Permitir --apply aunque no se confirme AYN Thor")
    parser.add_argument("--category", choices=("all", "emulators", "launchers", "utilities", "drivers"), default="all")
    parser.add_argument("--only", help="Lista separada por comas de slugs a incluir")
    parser.add_argument("--apply", action="store_true", help="Aplicar descargas e instalaciones (por defecto: dry-run)")
    parser.add_argument("--bootstrap", action="store_true", help="Seleccionar perfil inicial recomendado")
    parser.add_argument("--profile", choices=("essential", "full"), default="essential")
    parser.add_argument("--launcher", choices=SUPPORTED_LAUNCHERS, default="cocoon")
    parser.add_argument("--push-obtainium-packs", action="store_true", help="Descargar y subir packs JSON de Obtainium")
    parser.add_argument("--push-drivers", action="store_true", help="Descargar y subir último ZIP de driver Turnip")
    parser.add_argument("--ignore-battery", action="store_true", help="Omitir comprobación de batería >= 20%%")
    parser.add_argument("--json", action="store_true", help="Emitir salida en formato JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar autopruebas sin red ni dispositivo")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    catalog = load_catalog(args.catalog)
    index = build_catalog_index(catalog)

    if args.bootstrap:
        selected_slugs = build_bootstrap_slugs(args.profile, args.launcher)
        entries = [index[s] for s in selected_slugs if s in index]
    elif args.only:
        requested = [s.strip() for s in args.only.split(",") if s.strip()]
        entries = [index[s] for s in requested if s in index]
    else:
        sections = ("emulators", "launchers", "utilities", "drivers") if args.category == "all" else (args.category,)
        entries = []
        for sec in sections:
            for item in catalog.get(sec, []):
                e = dict(item)
                e["_section"] = sec
                entries.append(e)

    if args.push_drivers and not any(e["_section"] == "drivers" for e in entries):
        for item in catalog.get("drivers", [])[:1]:
            e = dict(item)
            e["_section"] = "drivers"
            entries.append(e)

    requested_serial = args.serial
    if args.wifi:
        ok, wifi_msg = connect_adb_wifi(args.wifi)
        if not ok:
            msg = {"status": "wifi_connect_failed", "endpoint": args.wifi, "message": f"Falló 'adb connect {args.wifi}': {wifi_msg}"}
            print(json.dumps(msg, indent=2, ensure_ascii=False) if args.json else msg["message"])
            return 2
        if not requested_serial:
            requested_serial = args.wifi

    serial, adb_err = select_adb_serial(requested_serial)
    if args.apply and not serial:
        msg = {"status": "adb_error", "message": adb_err or "Sin dispositivo ADB"}
        print(json.dumps(msg, indent=2, ensure_ascii=False) if args.json else msg["message"])
        return 2

    if args.apply and serial:
        if not args.force_device and not is_thor_device(serial):
            msg = {"status": "not_thor", "message": "Dispositivo no confirmado como AYN Thor. Usa --force-device si es intencional."}
            print(json.dumps(msg, indent=2, ensure_ascii=False) if args.json else msg["message"])
            return 2
        if not args.ignore_battery:
            lvl = get_battery_level(serial)
            if lvl is not None and lvl < 20:
                msg = {"status": "low_battery", "message": f"Batería baja ({lvl}% < 20%). Carga el dispositivo o usa --ignore-battery."}
                print(json.dumps(msg, indent=2, ensure_ascii=False) if args.json else msg["message"])
                return 2

    use_gh = gh_is_authenticated()
    installed_versions: dict[str, str | None] = {}
    if serial:
        for e in entries:
            pkg = e.get("package_id")
            if pkg and pkg not in installed_versions:
                installed_versions[pkg] = get_installed_version(serial, pkg)

    remote_releases: dict[str, dict[str, Any] | None] = {}
    for e in entries:
        if e.get("repo") and (e.get("apk_regex") or e.get("asset_regex")):
            remote_releases[e["slug"]] = fetch_release_for_entry(e, use_gh)

    plan = plan_updates(entries, installed_versions, remote_releases)

    if args.apply and serial:
        for item in plan:
            if item["action"] not in ("install", "update", "download_driver"):
                continue
            try:
                dst = DOWNLOAD_DIR / item["asset_name"]
                download_verified(item["asset_url"], dst)
                sha = compute_sha256(dst)
                item["sha256"] = sha
                if item.get("checksum_url"):
                    chk_dst = DOWNLOAD_DIR / item["checksum_asset"]
                    download_verified(item["checksum_url"], chk_dst)
                    ok, actual, expected = verify_sha256_file(dst, chk_dst.read_text(encoding="utf-8"))
                    if not ok:
                        item["result"] = f"ABORTADO: SHA-256 no coincide (local={actual}, esperado={expected})"
                        continue
                    item["checksum_verified"] = True
                if item["action"] == "download_driver":
                    run_cmd(["adb", "-s", serial, "shell", "mkdir -p /sdcard/Download/AYN-Thor-Drivers"])
                    push = run_cmd(["adb", "-s", serial, "push", str(dst), f"/sdcard/Download/AYN-Thor-Drivers/{item['asset_name']}"])
                    item["result"] = f"driver subido (sha256={sha[:12]})" if push.returncode == 0 else f"error push: {push.stderr.strip()}"
                    continue
                if item.get("save_warning") and not args.json:
                    print(f"[AVISO SAVES] Haz backup de partidas de {item['name']} antes de continuar (sha256={sha[:12]}).")
                inst = run_cmd(["adb", "-s", serial, "install", "-r", str(dst)], timeout=120)
                combined = (inst.stdout + "\n" + inst.stderr).strip()
                if inst.returncode == 0 and "Success" in combined:
                    item["result"] = f"instalado (sha256={sha[:12]})"
                elif "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in combined:
                    item["result"] = (
                        "CONFLICTO DE FIRMA (INSTALL_FAILED_UPDATE_INCOMPATIBLE). "
                        "Exporta tus partidas antes de desinstalar la versión previa (ej. Play Store vs Buildbot) y reinstala."
                    )
                else:
                    item["result"] = f"error adb install: {combined}"
            except Exception as exc:
                item["result"] = f"error: {exc}"

    packs_out = (
        handle_obtainium_packs(catalog, use_gh, args.apply, serial)
        if args.push_obtainium_packs
        else []
    )

    payload = {
        "status": "ok",
        "apply": bool(args.apply),
        "serial": serial,
        "adb_warning": adb_err if not serial else None,
        "github_auth": use_gh,
        "plan": plan,
        "obtainium_packs": packs_out,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print_plan(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
