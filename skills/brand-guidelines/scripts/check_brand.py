#!/usr/bin/env python3
"""Valida colores hex contra tokens.json, contraste WCAG 2.1 AA y auditoría estricta AA/AAA de marca."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b")
URL_FRAGMENT_RE = re.compile(r"(?:https?://|href=|url\()[^\s\"')>]*")

BG_KEYS = ("bg", "background", "bandBg", "surface", "tileBg", "card", "panel")
SURFACE_KEYS = ("surface", "tileBg", "card", "panel")
NORMAL_TEXT_KEYS = ("ink", "inkSoft", "text", "textPrimary", "textSecondary", "fg", "foreground")
LARGE_TEXT_KEYS = ("muted", "textMuted", "inkMuted", "subtle")
ACCENT_KEYS = ("accent", "link", "primary")

BRAND_AUDIT_PAIRS: tuple[tuple[str, str, str, str, str, float, str], ...] = (
    ("light.ink / light.bg", "light", "ink", "light", "bg", 7.0, "AAA normal"),
    ("light.ink / light.surface", "light", "ink", "light", "surface", 7.0, "AAA normal"),
    ("light.inkSoft / light.bg", "light", "inkSoft", "light", "bg", 4.5, "AA normal"),
    ("light.muted / light.bg", "light", "muted", "light", "bg", 4.5, "AA normal"),
    ("light.muted / light.surface", "light", "muted", "light", "surface", 4.5, "AA normal"),
    ("light.accentOnFill / light.accentFill", "light", "accentOnFill", "light", "accentFill", 4.5, "AA normal"),
    ("light.accentInk / light.bg", "light", "accentInk", "light", "bg", 4.5, "AA normal"),
    ("light.accentInk / light.surface", "light", "accentInk", "light", "surface", 4.5, "AA normal"),
    ("light.ledInk / light.surface", "light", "ledInk", "light", "surface", 4.5, "AA normal"),
    ("light.danger / light.surface", "light", "danger", "light", "surface", 4.5, "AA normal"),
    ("dark.ink / dark.bg", "dark", "ink", "dark", "bg", 7.0, "AAA normal"),
    ("dark.ink / dark.surface", "dark", "ink", "dark", "surface", 7.0, "AAA normal"),
    ("dark.inkSoft / dark.bg", "dark", "inkSoft", "dark", "bg", 7.0, "AAA normal"),
    ("dark.muted / dark.bg", "dark", "muted", "dark", "bg", 4.5, "AA normal"),
    ("dark.muted / dark.surface", "dark", "muted", "dark", "surface", 4.5, "AA normal"),
    ("dark.accentOnFill / dark.accentFill", "dark", "accentOnFill", "dark", "accentFill", 7.0, "AAA normal"),
    ("dark.accentInk / dark.bg", "dark", "accentInk", "dark", "bg", 7.0, "AAA normal"),
    ("dark.accentInk / dark.wellBg", "dark", "accentInk", "dark", "wellBg", 7.0, "AAA normal"),
    ("dark.ledInk / dark.bg", "dark", "ledInk", "dark", "bg", 4.5, "AA normal"),
    ("dark.danger / dark.surface", "dark", "danger", "dark", "surface", 4.5, "AA normal"),
)


def normalize_hex(value: str) -> str:
    h = value.upper()
    if len(h) == 4:
        return "#" + "".join(c * 2 for c in h[1:])
    return h


def is_opaque_hex(value: object) -> bool:
    if not isinstance(value, str):
        return False
    s = value.strip()
    if not HEX_RE.fullmatch(s):
        return False
    norm = normalize_hex(s)
    if len(norm) == 9 and norm[7:9] != "FF":
        return False
    return True


def hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    norm = normalize_hex(hex_color.strip())
    body = norm[1:7]
    return (
        int(body[0:2], 16) / 255.0,
        int(body[2:4], 16) / 255.0,
        int(body[4:6], 16) / 255.0,
    )


def relative_luminance(hex_color: str) -> float:
    def linearize(channel: float) -> float:
        if channel <= 0.04045:
            return channel / 12.92
        return ((channel + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * linearize(r) + 0.7152 * linearize(g) + 0.0722 * linearize(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def collect_tokens(obj: object, out: set[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            collect_tokens(v, out)
    elif isinstance(obj, list):
        for item in obj:
            collect_tokens(item, out)
    elif isinstance(obj, str) and HEX_RE.fullmatch(obj.strip()):
        out.add(normalize_hex(obj.strip()))


def extract_contrast_pairs(data: dict) -> list[tuple[str, str, str, float, str]]:
    """Devuelve tuplas (etiqueta, fg, bg, umbral_min, nivel)."""
    pairs: list[tuple[str, str, str, float, str]] = []
    colors = data.get("colors", data)
    if not isinstance(colors, dict):
        return pairs

    # 1. Temas light / dark (o bloque plano si define bg + ink directamente)
    themes: list[tuple[str, dict]] = []
    for theme_name in ("light", "dark"):
        block = colors.get(theme_name)
        if isinstance(block, dict):
            themes.append((theme_name, block))
    if not themes and any(k in colors for k in BG_KEYS):
        themes.append(("default", colors))

    for theme_name, block in themes:
        bgs = [(k, block[k]) for k in BG_KEYS if is_opaque_hex(block.get(k))]
        surfaces = [(k, block[k]) for k in SURFACE_KEYS if is_opaque_hex(block.get(k))]
        accent_bgs = surfaces if surfaces else bgs

        for fg_key in NORMAL_TEXT_KEYS:
            fg_val = block.get(fg_key)
            if not is_opaque_hex(fg_val):
                continue
            for bg_key, bg_val in bgs:
                pairs.append((f"{theme_name}.{fg_key} sobre {theme_name}.{bg_key}", fg_val, bg_val, 4.5, "AA normal"))

        for fg_key in LARGE_TEXT_KEYS:
            fg_val = block.get(fg_key)
            if not is_opaque_hex(fg_val):
                continue
            for bg_key, bg_val in bgs:
                pairs.append((f"{theme_name}.{fg_key} sobre {theme_name}.{bg_key}", fg_val, bg_val, 3.0, "AA large"))

        has_split_accent = is_opaque_hex(block.get("accentInk")) or (
            is_opaque_hex(block.get("accentFill")) and is_opaque_hex(block.get("accentOnFill"))
        )

        if is_opaque_hex(block.get("accentInk")):
            for bg_key, bg_val in bgs:
                pairs.append(
                    (f"{theme_name}.accentInk sobre {theme_name}.{bg_key}", block["accentInk"], bg_val, 4.5, "AA normal")
                )

        if is_opaque_hex(block.get("accentOnFill")) and is_opaque_hex(block.get("accentFill")):
            pairs.append(
                (
                    f"{theme_name}.accentOnFill sobre {theme_name}.accentFill",
                    block["accentOnFill"],
                    block["accentFill"],
                    4.5,
                    "AA normal",
                )
            )

        if is_opaque_hex(block.get("ledInk")):
            for bg_key, bg_val in accent_bgs:
                pairs.append(
                    (f"{theme_name}.ledInk sobre {theme_name}.{bg_key}", block["ledInk"], bg_val, 4.5, "AA normal")
                )

        for fg_key in ACCENT_KEYS:
            if fg_key == "accent" and has_split_accent:
                continue
            fg_val = block.get(fg_key)
            if not is_opaque_hex(fg_val):
                continue
            for bg_key, bg_val in accent_bgs:
                pairs.append((f"{theme_name}.{fg_key} sobre {theme_name}.{bg_key}", fg_val, bg_val, 3.0, "AA large"))

    # 2. Pills / badges con pares {bg, ink}
    pills = colors.get("pills")
    if isinstance(pills, dict):
        for pill_name, entry in pills.items():
            if not isinstance(entry, dict):
                continue
            bg_val = entry.get("bg") or entry.get("background")
            fg_val = entry.get("ink") or entry.get("fg") or entry.get("text")
            if is_opaque_hex(bg_val) and is_opaque_hex(fg_val):
                pairs.append((f"pills.{pill_name}", fg_val, bg_val, 4.5, "AA normal"))

    # 3. Pares explícitos opcionales en tokens.json (contrastPairs)
    custom = data.get("contrastPairs")
    if isinstance(custom, list):
        for idx, item in enumerate(custom, start=1):
            if not isinstance(item, dict):
                continue
            fg_val = item.get("fg")
            bg_val = item.get("bg")
            if not (is_opaque_hex(fg_val) and is_opaque_hex(bg_val)):
                continue
            level = str(item.get("level", "AA normal"))
            default_min = 3.0 if "large" in level.lower() else 4.5
            min_ratio = float(item.get("minRatio", default_min))
            label = str(item.get("name", f"contrastPairs[{idx}]"))
            pairs.append((label, fg_val, bg_val, min_ratio, level))

    return pairs


def check_contrast_detailed(data: dict) -> tuple[list[dict], list[str], list[str]]:
    pairs = extract_contrast_pairs(data)
    checks: list[dict] = []
    report: list[str] = []
    issues: list[str] = []
    if not pairs:
        issues.append("No se encontraron pares de texto/fondo para comprobar contraste WCAG 2.1")
        return checks, report, issues

    for label, fg_hex, bg_hex, min_ratio, level in pairs:
        ratio = contrast_ratio(fg_hex, bg_hex)
        fg_norm = normalize_hex(fg_hex)
        bg_norm = normalize_hex(bg_hex)
        ok = ratio >= min_ratio
        checks.append(
            {
                "label": label,
                "fg": fg_norm,
                "bg": bg_norm,
                "ratio": round(ratio, 2),
                "min_ratio": min_ratio,
                "level": level,
                "ok": ok,
            }
        )
        if ok:
            report.append(f"OK   {ratio:5.2f}:1 (>= {min_ratio:.1f} {level})  {label} ({fg_norm} / {bg_norm})")
        else:
            msg = f"FAIL {ratio:5.2f}:1 (<  {min_ratio:.1f} {level})  {label} ({fg_norm} / {bg_norm})"
            report.append(msg)
            issues.append(msg)
    return checks, report, issues


def check_contrast(data: dict) -> tuple[list[str], list[str]]:
    _, report, issues = check_contrast_detailed(data)
    return report, issues


def audit_tokens_detailed(data: dict) -> tuple[list[dict], list[str]]:
    """Auditoría estricta WCAG AA/AAA y profundidad de planos para tokens.json de marca."""
    checks: list[dict] = []
    issues: list[str] = []

    colors = data.get("colors")
    if not isinstance(colors, dict):
        issues.append("audit-tokens: falta el bloque 'colors' en tokens.json")
        return checks, issues

    light = colors.get("light")
    dark = colors.get("dark")
    pills = colors.get("pills")
    if not isinstance(light, dict) or not isinstance(dark, dict):
        issues.append("audit-tokens: se requieren bloques 'colors.light' y 'colors.dark'")
        return checks, issues

    themes = {"light": light, "dark": dark}
    for label, fg_theme, fg_key, bg_theme, bg_key, minimum, level in BRAND_AUDIT_PAIRS:
        fg_val = themes[fg_theme].get(fg_key)
        bg_val = themes[bg_theme].get(bg_key)
        if not (is_opaque_hex(fg_val) and is_opaque_hex(bg_val)):
            issues.append(f"audit-tokens: falta token hex válido para {label}")
            continue
        ratio = contrast_ratio(fg_val, bg_val)
        fg_norm = normalize_hex(fg_val)
        bg_norm = normalize_hex(bg_val)
        ok = ratio >= minimum
        checks.append(
            {
                "label": label,
                "fg": fg_norm,
                "bg": bg_norm,
                "ratio": round(ratio, 2),
                "min_ratio": minimum,
                "level": level,
                "ok": ok,
            }
        )
        if not ok:
            issues.append(f"contrast {label}: {ratio:.2f}:1 < {minimum:.1f}:1 ({fg_norm} vs {bg_norm})")

    if isinstance(pills, dict):
        for name, pill in pills.items():
            if not isinstance(pill, dict):
                continue
            fg_val = pill.get("ink")
            bg_val = pill.get("bg")
            if not (is_opaque_hex(fg_val) and is_opaque_hex(bg_val)):
                issues.append(f"audit-tokens: pill.{name} requiere hex válidos 'ink' y 'bg'")
                continue
            ratio = contrast_ratio(fg_val, bg_val)
            fg_norm = normalize_hex(fg_val)
            bg_norm = normalize_hex(bg_val)
            ok = ratio >= 7.0
            checks.append(
                {
                    "label": f"pill.{name}",
                    "fg": fg_norm,
                    "bg": bg_norm,
                    "ratio": round(ratio, 2),
                    "min_ratio": 7.0,
                    "level": "AAA normal",
                    "ok": ok,
                }
            )
            if not ok:
                issues.append(f"contrast pill.{name}: {ratio:.2f}:1 < 7.0:1 ({fg_norm} vs {bg_norm})")
    else:
        issues.append("audit-tokens: falta el bloque 'colors.pills' en tokens.json")

    well_bg = dark.get("wellBg")
    dark_surface = dark.get("surface")
    if is_opaque_hex(well_bg) and is_opaque_hex(dark_surface):
        well_lum = relative_luminance(well_bg)
        surf_lum = relative_luminance(dark_surface)
        plane_ok = well_lum < surf_lum
        checks.append(
            {
                "label": "plane depth: dark.wellBg < dark.surface",
                "fg": normalize_hex(well_bg),
                "bg": normalize_hex(dark_surface),
                "well_luminance": round(well_lum, 4),
                "surface_luminance": round(surf_lum, 4),
                "ok": plane_ok,
            }
        )
        if not plane_ok:
            issues.append(
                f"plane depth: dark.wellBg ({normalize_hex(well_bg)}) must be darker than dark.surface ({normalize_hex(dark_surface)})"
            )
    else:
        issues.append("audit-tokens: faltan tokens hex 'dark.wellBg' y 'dark.surface' para verificar profundidad de planos")

    return checks, issues


def audit_tokens(data: dict) -> list[str]:
    _, issues = audit_tokens_detailed(data)
    return issues


def check_file(path: Path, allowed: set[str]) -> list[str]:
    issues: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [f"{path}: no se pudo leer ({exc})"]

    for idx, raw in enumerate(lines, start=1):
        cleaned = URL_FRAGMENT_RE.sub("", raw)
        for match in HEX_RE.finditer(cleaned):
            raw_hex = match.group(0)
            norm = normalize_hex(raw_hex)
            if norm not in allowed:
                issues.append(
                    f"{path}:{idx}: color {raw_hex} fuera de tokens.json (usar token o variable CSS)"
                )
    return issues


def run_self_test(as_json: bool = False) -> int:
    errors: list[str] = []

    sample_tokens = {
        "colors": {
            "light": {
                "bg": "#D9DAD3",
                "surface": "#F4F4EF",
                "ink": "#1E1F1C",
                "muted": "#676962",
                "accent": "#2B7DE9",
            },
            "dark": {
                "bg": "#161715",
                "surface": "#20221E",
                "ink": "#E8E9E3",
                "muted": "#82857C",
                "accent": "#5AA2FF",
            },
        }
    }
    brand_v2_tokens = {
        "colors": {
            "light": {
                "bg": "#D9DAD3",
                "bandBg": "#D2D3CC",
                "surface": "#F4F4EF",
                "tileBg": "#F6F6F1",
                "wellBg": "#E7E8E2",
                "ink": "#1E1F1C",
                "inkSoft": "#43453F",
                "muted": "#595B55",
                "accent": "#E4B4CC",
                "accentFill": "#E4B4CC",
                "accentOnFill": "#1E1F1C",
                "accentInk": "#8C3964",
                "ledInk": "#1E7A4F",
                "danger": "#B83A1B",
            },
            "dark": {
                "bg": "#141513",
                "bandBg": "#10110F",
                "surface": "#1E201D",
                "tileBg": "#222420",
                "wellBg": "#0D0E0C",
                "ink": "#F4F5F0",
                "inkSoft": "#CFD2C9",
                "muted": "#989C92",
                "accent": "#F2B8D8",
                "accentFill": "#F2B8D8",
                "accentOnFill": "#141513",
                "accentInk": "#F2B8D8",
                "ledInk": "#49D18E",
                "danger": "#F26846",
            },
            "pills": {
                "amber": {"bg": "#E6C86E", "ink": "#1E1A0C"},
            },
        }
    }
    bad_contrast_tokens = {
        "colors": {
            "light": {
                "bg": "#CCCCCC",
                "ink": "#BBBBBB",
            }
        }
    }

    allowed: set[str] = set()
    collect_tokens(sample_tokens, allowed)

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        ok_css = root / "ok.css"
        ok_css.write_text(
            ".btn { color: #1E1F1C; background: #2B7DE9; }\n"
            "/* URL con fragmento */\n"
            "a { content: 'https://example.com/#123456'; }\n",
            encoding="utf-8",
        )
        bad_css = root / "bad.css"
        bad_css.write_text(".btn { color: #123456; }\n", encoding="utf-8")

        ok_issues = check_file(ok_css, allowed)
        if ok_issues:
            errors.append(f"ok.css produjo falsos positivos: {ok_issues}")

        bad_issues = check_file(bad_css, allowed)
        if len(bad_issues) != 1 or "#123456" not in bad_issues[0]:
            errors.append(f"bad.css no detectó #123456 como se esperaba: {bad_issues}")

    _, contrast_issues = check_contrast(sample_tokens)
    if contrast_issues:
        errors.append(f"sample_tokens falló contraste válido: {contrast_issues}")

    _, brand_contrast_issues = check_contrast(brand_v2_tokens)
    if brand_contrast_issues:
        errors.append(f"brand_v2_tokens falló --check-contrast: {brand_contrast_issues}")

    brand_audit_issues = audit_tokens(brand_v2_tokens)
    if brand_audit_issues:
        errors.append(f"brand_v2_tokens falló --audit-tokens: {brand_audit_issues}")

    bad_plane_tokens = json.loads(json.dumps(brand_v2_tokens))
    bad_plane_tokens["colors"]["dark"]["wellBg"] = "#2A2C28"
    bad_plane_issues = audit_tokens(bad_plane_tokens)
    if not any("plane depth" in msg for msg in bad_plane_issues):
        errors.append("audit_tokens no detectó dark.wellBg más claro que dark.surface")

    _, bad_contrast_issues = check_contrast(bad_contrast_tokens)
    if not bad_contrast_issues:
        errors.append("bad_contrast_tokens no detectó par de bajo contraste")

    repo_root = Path(__file__).resolve().parents[1]
    template_path = repo_root / "references" / "tokens.template.json"
    if template_path.is_file():
        tpl_data = json.loads(template_path.read_text(encoding="utf-8"))
        _, tpl_issues = check_contrast(tpl_data)
        if tpl_issues:
            errors.append(f"tokens.template.json falló contraste WCAG AA: {tpl_issues}")

    brand_tokens_path = repo_root / "tokens" / "tokens.json"
    if brand_tokens_path.is_file():
        brand_data = json.loads(brand_tokens_path.read_text(encoding="utf-8"))
        _, real_contrast_issues = check_contrast(brand_data)
        if real_contrast_issues:
            errors.append(f"tokens/tokens.json falló --check-contrast: {real_contrast_issues}")
        real_audit_issues = audit_tokens(brand_data)
        if real_audit_issues:
            errors.append(f"tokens/tokens.json falló --audit-tokens: {real_audit_issues}")

    if as_json:
        print(json.dumps({"ok": not errors, "self_test": True, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        if errors:
            for e in errors:
                print(f"FAIL: {e}", file=sys.stderr)
        else:
            print(
                "OK: check_brand.py self-test superado "
                "(tokens hex, fragmentos URL, contraste WCAG AA y auditoría AA/AAA + planos verificados)."
            )
    return 0 if not errors else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detecta colores hex fuera de tokens.json y audita contrastes WCAG AA/AAA y planos."
    )
    parser.add_argument("--tokens", help="Ruta al archivo tokens.json")
    parser.add_argument(
        "--check-contrast",
        action="store_true",
        help="Comprueba ratios de contraste WCAG 2.1 AA (>= 4.5 normal, >= 3.0 large) en tokens.json",
    )
    parser.add_argument(
        "--audit-tokens",
        action="store_true",
        help="Verifica contrastes estrictos WCAG AA/AAA y profundidad de planos en tokens.json",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emitir salida en formato JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas internas del validador")
    parser.add_argument("files", nargs="*", help="Archivos UI/CSS a validar")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(as_json=args.as_json)

    if not args.tokens:
        parser.error("--tokens es obligatorio salvo con --self-test")

    if not args.files and not args.check_contrast and not args.audit_tokens:
        parser.error("indica al menos un archivo a validar o pasa --check-contrast / --audit-tokens")

    tokens_path = Path(args.tokens)
    try:
        data = json.loads(tokens_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error leyendo {tokens_path}: {exc}", file=sys.stderr)
        return 2

    allowed: set[str] = set()
    collect_tokens(data, allowed)
    if not allowed:
        print(f"No se encontraron colores hex en {tokens_path}", file=sys.stderr)
        return 2

    file_issues: list[str] = []
    files_checked = 0
    for raw_file in args.files:
        p = Path(raw_file)
        if p.is_file():
            files_checked += 1
            file_issues.extend(check_file(p, allowed))

    contrast_checks: list[dict] = []
    contrast_report: list[str] = []
    contrast_issues: list[str] = []
    if args.check_contrast:
        contrast_checks, contrast_report, contrast_issues = check_contrast_detailed(data)

    audit_checks: list[dict] = []
    audit_issues: list[str] = []
    if args.audit_tokens:
        audit_checks, audit_issues = audit_tokens_detailed(data)

    all_issues = file_issues + contrast_issues + audit_issues

    if args.as_json:
        payload: dict[str, object] = {
            "ok": len(all_issues) == 0,
            "tokens": str(tokens_path),
            "files_checked": files_checked,
            "file_issues": file_issues,
            "contrast_checks": contrast_checks,
            "contrast_issues": contrast_issues,
        }
        if args.audit_tokens:
            payload["audit_checks"] = audit_checks
            payload["audit_issues"] = audit_issues
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if all_issues else 0

    if args.check_contrast:
        for line in contrast_report:
            print(line)

    if all_issues:
        for issue in file_issues:
            print(issue)
        if not args.check_contrast:
            for issue in contrast_issues:
                print(issue)
        else:
            for issue in contrast_issues:
                if not issue.startswith("FAIL "):
                    print(issue)
        for issue in audit_issues:
            print(issue)
        return 1

    if args.audit_tokens and not args.files and not args.check_contrast:
        print("OK: todos los pares de contraste WCAG y planos en tokens.json pasan validación")
    return 0


if __name__ == "__main__":
    sys.exit(main())
