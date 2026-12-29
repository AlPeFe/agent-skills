#!/usr/bin/env python3
"""Comprobación determinista de patrones de slop visual en archivos UI."""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

UI_EXTENSIONS = {
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".jsx",
    ".tsx",
    ".js",
    ".ts",
    ".razor",
    ".cshtml",
    ".vue",
    ".svelte",
    ".astro",
}

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "target",
    "bin",
    "obj",
    "__pycache__",
    ".venv",
    "venv",
}

# 1. Bordes laterales de acento en cards/paneles
CSS_LEFT_ACCENT_RE = re.compile(
    r"\bborder-(?:left|inline-start)\s*:\s*(?:[2-9]|\d{2,})(?:\.\d+)?(?:px|rem|em)\s+solid\s+"
    r"(?!transparent\b|none\b|inherit\b|initial\b|unset\b)",
    re.IGNORECASE,
)
CSS_LEFT_WIDTH_RE = re.compile(
    r"\bborder-(?:left|inline-start)-width\s*:\s*(?:[2-9]|\d{2,})(?:\.\d+)?(?:px|rem|em)\b",
    re.IGNORECASE,
)
TW_LEFT_ACCENT_COLOR_RE = re.compile(
    r"\bborder-(?:l|s)-(?:red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|"
    r"violet|purple|fuchsia|pink|rose|primary|accent|brand|info|warn|warning|success|danger|error|"
    r"\[#[^\]]+\])",
    re.IGNORECASE,
)
TW_LEFT_THICK_RE = re.compile(r"\bborder-(?:l|s)-(?:2|4|8|\[[2-9]\d*px\])\b", re.IGNORECASE)
CARD_CONTEXT_RE = re.compile(r"\b(?:card|panel|tile|callout|stat|kpi|metric|feature|box)\b", re.IGNORECASE)
BLOCKQUOTE_RE = re.compile(r"\bblockquote\b", re.IGNORECASE)

# 2. Menús de navegación numerados (01, 02, ...)
NAV_OPEN_RE = re.compile(r"<nav\b|role\s*=\s*['\"]navigation['\"]", re.IGNORECASE)
NAV_CLOSE_RE = re.compile(r"</nav\s*>", re.IGNORECASE)
NAV_NUMBER_MARKUP_RE = re.compile(
    r">\s*0[1-9](?:\s*[\./:\-]\s*[A-Za-z0-9ÁÉÍÓÚáéíóúÑñ]|\s+[A-Za-zÁÉÍÓÚáéíóúÑñ]|\s*</(?:span|small|em|strong|b)>)",
)
NAV_INLINE_RE = re.compile(
    r"(?:class(?:Name)?\s*=\s*['\"][^'\"]*\b(?:nav|menu|sidebar)\b[^'\"]*['\"])",
    re.IGNORECASE,
)
NAV_ARRAY_NUMBER_RE = re.compile(
    r"(?:nav|menu|links|items)[^\n]{0,60}['\"]0[1-9](?:\s*[\./:\-]|\s+[A-Za-zÁÉÍÓÚáéíóúÑñ])",
    re.IGNORECASE,
)

# 3. Fotos o cards inclinadas / rotadas
CSS_TILT_RE = re.compile(
    r"rotate(?:Z)?\(\s*-?(?:0?\.[5-9]|[1-9]|[1-3]\d|4[0-4])(?:\.\d+)?deg\s*\)",
    re.IGNORECASE,
)
TW_TILT_RE = re.compile(
    r"(?:^|[\s'\":`])(?:-?rotate-(?:1|2|3|6|12)|-?rotate-\[-?(?:0?\.[5-9]|[1-9]|[1-3]\d|4[0-4])(?:\.\d+)?deg\])(?=$|[\s'\"`])",
)
MEDIA_OR_CARD_RE = re.compile(
    r"<(?:img|figure|picture|article)\b|\b(?:card|photo|polaroid|gallery|avatar|thumb|image|tile|media|portrait|snapshot)\b",
    re.IGNORECASE,
)
CSS_TILT_SELECTOR_RE = re.compile(
    r"\b(?:card|photo|polaroid|gallery|avatar|thumb|image|img|figure|picture|article|tile|media|portrait|snapshot|shot)\b",
    re.IGNORECASE,
)
DECORATIVE_TILT_RE = re.compile(
    r"(?:^|[\s.#\'\"-])(?:tape|washi|chevron|caret|arrow|spinner|icon|svg|star|badge-pin)(?:$|[\s.#\'\"-:{])",
    re.IGNORECASE,
)
ANY_ROTATE_RE = re.compile(r"rotate(?:Z)?\(\s*-?(?!0(?:deg)?\s*\)|90deg|180deg|270deg|360deg)", re.IGNORECASE)

# 4. Degradados, texto degradado y glows cliché de IA
TW_AI_GRADIENT_FROM_RE = re.compile(r"\bfrom-(?:purple|violet|indigo|fuchsia)-\d{2,3}\b", re.IGNORECASE)
TW_AI_GRADIENT_TO_RE = re.compile(r"\b(?:via|to)-(?:purple|violet|indigo|fuchsia|pink|cyan|blue)-\d{2,3}\b", re.IGNORECASE)
TW_GRADIENT_TEXT_CLIP_RE = re.compile(r"\bbg-clip-text\b", re.IGNORECASE)
TW_GRADIENT_TEXT_TRANS_RE = re.compile(r"\btext-transparent\b", re.IGNORECASE)
CSS_GRADIENT_TEXT_RE = re.compile(r"(?:-webkit-)?background-clip\s*:\s*text\b", re.IGNORECASE)
CSS_NEON_GLOW_RE = re.compile(
    r"box-shadow\s*:\s*0(?:px)?\s+0(?:px)?\s+(?:1[5-9]|[2-9]\d|\d{3,})px\b[^;]*(?:rgba?\(|#|hsl|purple|violet|indigo|cyan|magenta|neon)",
    re.IGNORECASE,
)
TW_NEON_GLOW_RE = re.compile(r"\b(?:drop-)?shadow-\[0_0_(?:1[5-9]|[2-9]\d|\d{3,})px_", re.IGNORECASE)
TW_BLUR_ORB_RE = re.compile(r"\bblur-(?:2xl|3xl)\b", re.IGNORECASE)

# 5. Emojis usados como logo o icono en chrome UI
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
LOGO_OR_CHROME_RE = re.compile(
    r"<(?:h1|header|nav|button)\b|\b(?:logo|brand|navbar-brand|site-title|icon-badge)\b",
    re.IGNORECASE,
)

# Atributos técnicos a excluir al buscar jerga visible al usuario
TECH_ATTR_RE = re.compile(
    r"\b(?:class|className|id|href|src|action|name|for|htmlFor|data-[\w-]+|aria-[\w-]+)\s*=\s*(?:\"[^\"]*\"|'[^']*')",
    re.IGNORECASE,
)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->")
CSS_COMMENT_RE = re.compile(r"/\*.*?\*/")
IMPORT_LINE_RE = re.compile(r"^\s*(?:import\b|export\s+from\b|from\s+['\"]|@import\b|@using\b|using\s+)", re.IGNORECASE)


@dataclass
class Finding:
    file: str
    line: int
    rule: str
    severity: str
    message: str
    snippet: str


def is_comment_only(line: str) -> bool:
    s = line.strip()
    return (
        not s
        or s.startswith("//")
        or s.startswith("/*")
        or s.startswith("*")
        or s.startswith("<!--")
        or s.startswith("@*")
    )


def strip_for_visible_text(line: str) -> str:
    cleaned = HTML_COMMENT_RE.sub(" ", line)
    cleaned = CSS_COMMENT_RE.sub(" ", cleaned)
    cleaned = TECH_ATTR_RE.sub(" ", cleaned)
    return cleaned


def collect_files(paths: list[str], exclude_globs: list[str]) -> list[Path]:
    result: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if not child.is_file():
                    continue
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.suffix.lower() not in UI_EXTENSIONS:
                    continue
                rel = str(child)
                if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(child.name, pat) for pat in exclude_globs):
                    continue
                resolved = child.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    result.append(child)
    return result


def scan_text(
    text: str,
    file_label: str,
    forbidden_patterns: list[tuple[str, re.Pattern[str]]],
    ignore_rules: set[str],
) -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    in_nav = False
    in_blockquote_rule = False
    in_style_comment = False
    current_css_selector = ""
    is_css_file = Path(file_label).suffix.lower() in {".css", ".scss", ".sass", ".less"}

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()

        # Seguimiento básico de comentarios CSS multilínea
        if in_style_comment:
            if "*/" in stripped:
                in_style_comment = False
            continue
        if stripped.startswith("/*") and "*/" not in stripped:
            in_style_comment = True
            continue

        if is_comment_only(raw):
            continue

        snippet = stripped[:140]

        # Seguimiento simple de bloques blockquote y selectores CSS
        line_css_selector = ""
        if "{" in stripped:
            before_brace = stripped.split("{", 1)[0].strip()
            if before_brace and not before_brace.startswith("@") and "<" not in before_brace:
                line_css_selector = before_brace
                if "}" not in stripped:
                    current_css_selector = before_brace
        active_css_selector = line_css_selector or current_css_selector

        if BLOCKQUOTE_RE.search(stripped) and "{" in stripped:
            in_blockquote_rule = True
        if in_blockquote_rule and "}" in stripped:
            in_blockquote_rule = False

        # 1. Bordes laterales de acento en cards/paneles
        if "left-accent-border" not in ignore_rules and not in_blockquote_rule and not BLOCKQUOTE_RE.search(raw):
            has_css_left = bool(CSS_LEFT_ACCENT_RE.search(raw))
            has_css_left_width = bool(CSS_LEFT_WIDTH_RE.search(raw))
            has_tw_left_color = bool(TW_LEFT_ACCENT_COLOR_RE.search(raw))
            has_tw_left_thick_card = bool(TW_LEFT_THICK_RE.search(raw) and CARD_CONTEXT_RE.search(raw))
            if has_css_left or has_css_left_width or has_tw_left_color or has_tw_left_thick_card:
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="left-accent-border",
                        severity="error",
                        message="Borde lateral de acento detectado (usar borde completo sutil, cambio de tono o icono inicial).",
                        snippet=snippet,
                    )
                )

        # 2. Menús de navegación numerados
        if NAV_OPEN_RE.search(raw):
            in_nav = True
        if "numbered-nav" not in ignore_rules:
            if (in_nav or NAV_INLINE_RE.search(raw)) and NAV_NUMBER_MARKUP_RE.search(raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="numbered-nav",
                        severity="error",
                        message="Elemento de navegación numerado (01/02...) detectado; quitar prefijos numéricos decorativos.",
                        snippet=snippet,
                    )
                )
            elif NAV_ARRAY_NUMBER_RE.search(raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="numbered-nav",
                        severity="error",
                        message="Lista de navegación numerada (01/02...) detectada.",
                        snippet=snippet,
                    )
                )
        if NAV_CLOSE_RE.search(raw):
            in_nav = False

        # 3. Fotos o cards inclinadas / rotadas
        if "tilted-card-or-photo" not in ignore_rules:
            has_css_tilt = False
            if CSS_TILT_RE.search(raw):
                if active_css_selector or is_css_file:
                    has_css_tilt = bool(CSS_TILT_SELECTOR_RE.search(active_css_selector))
                else:
                    has_css_tilt = bool(MEDIA_OR_CARD_RE.search(raw) or not DECORATIVE_TILT_RE.search(raw))
            has_tw_tilt = bool(
                TW_TILT_RE.search(raw) and (MEDIA_OR_CARD_RE.search(raw) or not DECORATIVE_TILT_RE.search(raw))
            )
            has_media_rotate = bool(MEDIA_OR_CARD_RE.search(raw) and ANY_ROTATE_RE.search(raw))
            if has_css_tilt or has_tw_tilt or has_media_rotate:
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="tilted-card-or-photo",
                        severity="error",
                        message="Rotación o inclinación decorativa detectada sobre foto o card.",
                        snippet=snippet,
                    )
                )

        if "}" in stripped and "{" not in stripped:
            current_css_selector = ""

        # 4. Degradados, texto degradado y halos neon cliché de IA
        if "ai-slop-gradient-or-glow" not in ignore_rules:
            if TW_AI_GRADIENT_FROM_RE.search(raw) and TW_AI_GRADIENT_TO_RE.search(raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="ai-slop-gradient-or-glow",
                        severity="warning",
                        message="Degradado genérico púrpura/índigo/neón detectado.",
                        snippet=snippet,
                    )
                )
            if (TW_GRADIENT_TEXT_CLIP_RE.search(raw) and TW_GRADIENT_TEXT_TRANS_RE.search(raw)) or CSS_GRADIENT_TEXT_RE.search(raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="ai-slop-gradient-or-glow",
                        severity="warning",
                        message="Texto con degradado (background-clip: text) detectado; usar peso o tamaño en su lugar.",
                        snippet=snippet,
                    )
                )
            if CSS_NEON_GLOW_RE.search(raw) or TW_NEON_GLOW_RE.search(raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="ai-slop-gradient-or-glow",
                        severity="warning",
                        message="Halo de brillo sin desplazamiento (glow neon) detectado.",
                        snippet=snippet,
                    )
                )
            if TW_BLUR_ORB_RE.search(raw) and "rounded-full" in raw and ("absolute" in raw or "pointer-events-none" in raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="ai-slop-gradient-or-glow",
                        severity="warning",
                        message="Orbe difuminado de fondo decorativo detectado.",
                        snippet=snippet,
                    )
                )

        # 5. Emojis como logo o icono en chrome UI
        if "emoji-logo-or-icon" not in ignore_rules:
            if LOGO_OR_CHROME_RE.search(raw) and EMOJI_RE.search(raw):
                findings.append(
                    Finding(
                        file=file_label,
                        line=idx,
                        rule="emoji-logo-or-icon",
                        severity="error",
                        message="Emoji usado como logo o icono en elemento de chrome UI; usar SVG limpio.",
                        snippet=snippet,
                    )
                )

        # 6. Jerga interna o de infraestructura configurable en texto visible
        if "forbidden-jargon" not in ignore_rules and forbidden_patterns and not IMPORT_LINE_RE.match(raw):
            visible = strip_for_visible_text(raw)
            for term, pat in forbidden_patterns:
                if pat.search(visible):
                    findings.append(
                        Finding(
                            file=file_label,
                            line=idx,
                            rule="forbidden-jargon",
                            severity="error",
                            message=f"Jerga interna o técnica prohibida en UI visible ({term!r}).",
                            snippet=snippet,
                        )
                    )

    return findings


def compile_forbidden_terms(terms: list[str]) -> list[tuple[str, re.Pattern[str]]]:
    compiled: list[tuple[str, re.Pattern[str]]] = []
    seen: set[str] = set()
    for raw in terms:
        for part in raw.split(","):
            term = part.strip()
            key = term.lower()
            if not term or key in seen:
                continue
            seen.add(key)
            compiled.append((term, re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)))
    return compiled


def run_self_test(as_json: bool) -> int:
    errors: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)

        bad_html = root / "bad.html"
        bad_html.write_text(
            "\n".join(
                [
                    '<header><a class="brand">🚀 Acme</a></header>',
                    "<nav>",
                    '  <a href="#work"><span>01</span> Work</a>',
                    '  <a href="#about">02. About</a>',
                    "</nav>",
                    '<div class="card border-l-4 border-l-indigo-500 p-4">',
                    '  <h2 class="bg-clip-text text-transparent bg-gradient-to-r from-purple-600 to-cyan-500">Title</h2>',
                    '  <img class="photo -rotate-2" src="pic.webp" alt="Photo" />',
                    "  <p>Powered by Kubernetes and Docker compose containers.</p>",
                    "</div>",
                    '<div class="absolute rounded-full blur-3xl pointer-events-none"></div>',
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        bad_css = root / "bad.css"
        bad_css.write_text(
            "\n".join(
                [
                    ".card { border-left: 4px solid var(--accent); }",
                    ".polaroid { transform: rotate(3deg); }",
                    ".cta { box-shadow: 0 0 28px rgba(139, 92, 246, 0.7); }",
                    "blockquote { border-left: 3px solid #ccc; }",
                    ".tape { position: absolute; transform: rotate(3deg); }",
                    ".photo-card {",
                    "  transform: rotate(-2.5deg);",
                    "}",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        clean_tsx = root / "clean.tsx"
        clean_tsx.write_text(
            "\n".join(
                [
                    'import { dockerClient } from "./lib/docker";',
                    "export function Page() {",
                    "  return (",
                    "    <main>",
                    '      <header><a className="brand"><svg aria-hidden="true" />Acme</a></header>',
                    '      <nav><a href="#work">Work</a><a href="#about">About</a></nav>',
                    '      <article className="rounded-lg border border-neutral-200 p-4">',
                    '        <img className="rounded-md" src="photo.webp" alt="Workshop" />',
                    '        <button type="button"><svg className="rotate-90" />Expand</button>',
                    "        <p>Manage notifications and billing from one screen.</p>",
                    "      </article>",
                    "    </main>",
                    "  );",
                    "}",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        terms = compile_forbidden_terms(["kubernetes", "docker"])

        bad_html_findings = scan_text(bad_html.read_text(encoding="utf-8"), str(bad_html), terms, set())
        bad_html_rules = {f.rule for f in bad_html_findings}
        expected_html_rules = {
            "emoji-logo-or-icon",
            "numbered-nav",
            "left-accent-border",
            "ai-slop-gradient-or-glow",
            "tilted-card-or-photo",
            "forbidden-jargon",
        }
        missing = expected_html_rules - bad_html_rules
        if missing:
            errors.append(f"bad.html no detectó reglas esperadas: {sorted(missing)}")

        bad_css_findings = scan_text(bad_css.read_text(encoding="utf-8"), str(bad_css), terms, set())
        bad_css_rules = {f.rule for f in bad_css_findings}
        for rule in ("left-accent-border", "tilted-card-or-photo", "ai-slop-gradient-or-glow"):
            if rule not in bad_css_rules:
                errors.append(f"bad.css no detectó {rule}")
        if any(f.line == 4 for f in bad_css_findings):
            errors.append("bad.css marcó erróneamente un blockquote legítimo")
        if any(f.line == 5 for f in bad_css_findings):
            errors.append("bad.css marcó erróneamente .tape decorativo con rotate(3deg)")
        if not any(f.line == 7 and f.rule == "tilted-card-or-photo" for f in bad_css_findings):
            errors.append("bad.css no detectó .photo-card multilínea con rotate(-2.5deg)")

        clean_findings = scan_text(clean_tsx.read_text(encoding="utf-8"), str(clean_tsx), terms, set())
        if clean_findings:
            errors.append(f"clean.tsx produjo falsos positivos: {[asdict(f) for f in clean_findings]}")

    if as_json:
        print(json.dumps({"ok": not errors, "self_test": True, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        if errors:
            for e in errors:
                print(f"FAIL: {e}", file=sys.stderr)
        else:
            print("OK: check_ui_slop.py self-test superado (todas las reglas verificadas, 0 falsos positivos).")
    return 0 if not errors else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detecta patrones de slop visual de IA en archivos HTML/CSS/JSX/TSX/Razor/Vue/Svelte."
    )
    parser.add_argument("paths", nargs="*", help="Archivos o carpetas UI a revisar")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emitir salida en formato JSON")
    parser.add_argument(
        "--forbidden-terms",
        action="append",
        default=[],
        help="Términos internos/infra prohibidos en texto visible (repetible o separados por coma)",
    )
    parser.add_argument("--config", help="Archivo JSON opcional con forbidden_terms, ignore_rules y exclude_globs")
    parser.add_argument("--ignore-rules", default="", help="Reglas a omitir separadas por coma")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas internas del detector")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(as_json=args.as_json)

    if not args.paths:
        parser.error("Indica al menos un archivo o carpeta, o usa --self-test.")

    forbidden_terms: list[str] = list(args.forbidden_terms)
    ignore_rules: set[str] = {r.strip() for r in args.ignore_rules.split(",") if r.strip()}
    exclude_globs: list[str] = []

    if args.config:
        cfg_path = Path(args.config)
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Error leyendo config {cfg_path}: {exc}", file=sys.stderr)
            return 2
        if not isinstance(cfg, dict):
            print(f"Config inválida en {cfg_path}: se esperaba un objeto JSON.", file=sys.stderr)
            return 2
        forbidden_terms.extend(str(t) for t in cfg.get("forbidden_terms", []))
        ignore_rules.update(str(r).strip() for r in cfg.get("ignore_rules", []) if str(r).strip())
        exclude_globs.extend(str(g) for g in cfg.get("exclude_globs", []))

    compiled_terms = compile_forbidden_terms(forbidden_terms)
    files = collect_files(args.paths, exclude_globs)

    all_findings: list[Finding] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            all_findings.append(
                Finding(
                    file=str(path),
                    line=0,
                    rule="read-error",
                    severity="error",
                    message=f"No se pudo leer el archivo ({exc})",
                    snippet="",
                )
            )
            continue
        all_findings.extend(scan_text(text, str(path), compiled_terms, ignore_rules))

    if args.as_json:
        payload = {
            "ok": len(all_findings) == 0,
            "files_scanned": len(files),
            "findings": [asdict(f) for f in all_findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for f in all_findings:
            print(f"{f.file}:{f.line}: [{f.rule}] ({f.severity}) {f.message}")

    return 1 if all_findings else 0


if __name__ == "__main__":
    sys.exit(main())
