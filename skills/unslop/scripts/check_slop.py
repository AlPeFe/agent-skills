#!/usr/bin/env python3
"""Comprobación determinista de patrones de prosa IA (unslop) en archivos Markdown."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

AI_PHRASES = [
    # Español
    r"\bcabe destacar\b",
    r"\bes fundamental\b",
    r"\bcrucial\b",
    r"\bpotenciar\b",
    r"\bfomentar\b",
    r"\bsin lugar a dudas\b",
    r"\ben el panorama actual\b",
    r"\ben constante evoluci[oó]n\b",
    r"\badentrarse en\b",
    r"\bun abanico de\b",
    r"\bsentar las bases\b",
    r"\bhuella imborrable\b",
    r"\bse erige como\b",
    r"\bjugar un rol\b",
    r"\bhacer sentido\b",
    r"\ben orden a\b",
    r"\bes importante se[nñ]alar que\b",
    r"\bdebido al hecho de que\b",
    r"\ba d[ií]a de hoy\b",
    r"\bno es solo\b.{1,60}\bsino\b",
    r"\bno se trata solo de\b.{1,60}\bsino\b",
    r"\bsinergia\b",
    r"\b¡espero que te sirva!?\b",
    r"\bsi necesitas algo m[aá]s,\s*d[ií]melo\b",
    r"\b¡excelente pregunta!?\b",
    r"\b¡tienes toda la raz[oó]n!?\b",
    # Inglés
    r"\badditionally\b",
    r"\bdelve\b",
    r"\benhance\b",
    r"\bfoster\b",
    r"\bshowcase\b",
    r"\bvibrant\b",
    r"\btapestry\b",
    r"\bpivotal\b",
    r"\bunderscore\b",
    r"\btestament to\b",
    r"\bvibrant landscape\b",
    r"\butilize\b",
    r"\bleverage\b",
    r"\bnorth star\b",
    r"\bflywheel\b",
    r"\bi hope this helps!?\b",
    r"\blet me know if you need\b",
]

ATTRIBUTION_PATTERNS = [
    r"co-authored-by:\s*(claude|anthropic|copilot|gemini|openai|cursor|antigravity)",
    r"generated with\s+(claude|anthropic|copilot|gemini|openai|cursor|antigravity)",
]

COMPILED_PHRASES = [re.compile(p, re.IGNORECASE) for p in AI_PHRASES]
COMPILED_ATTRIBUTION = [re.compile(p, re.IGNORECASE) for p in ATTRIBUTION_PATTERNS]
INLINE_CODE_RE = re.compile(r"`[^`]*`")
EN_DASH_ASIDE_RE = re.compile(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü,.)]\s+–\s+[A-Za-zÁÉÍÓÚáéíóúÑñÜü]")


@dataclass
class Finding:
    file: str
    line: int
    rule: str
    message: str
    match: str


def strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def scan_file(path: Path, check_em_dash: bool = True) -> list[Finding]:
    findings: list[Finding] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [Finding(file=str(path), line=0, rule="read-error", message=f"no se pudo leer ({exc})", match="")]

    in_fence = False
    in_frontmatter = False
    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if idx == 1 and stripped == "---":
            in_frontmatter = True
            continue
        if in_frontmatter:
            if stripped == "---":
                in_frontmatter = False
            continue

        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        clean = strip_inline_code(raw)

        for pat in COMPILED_ATTRIBUTION:
            m = pat.search(clean)
            if m:
                findings.append(
                    Finding(
                        file=str(path),
                        line=idx,
                        rule="ai-attribution",
                        message=f"atribución a IA detectada ({m.group(0)!r})",
                        match=m.group(0),
                    )
                )

        if check_em_dash and "—" in clean:
            findings.append(
                Finding(
                    file=str(path),
                    line=idx,
                    rule="em-dash",
                    message="raya larga '—' en prosa (usar punto o coma)",
                    match="—",
                )
            )

        if check_em_dash:
            en_m = EN_DASH_ASIDE_RE.search(clean)
            if en_m:
                findings.append(
                    Finding(
                        file=str(path),
                        line=idx,
                        rule="en-dash-aside",
                        message="semirraya '–' usada como inciso en prosa (usar punto o coma)",
                        match="–",
                    )
                )

        for pat in COMPILED_PHRASES:
            m = pat.search(clean)
            if m:
                findings.append(
                    Finding(
                        file=str(path),
                        line=idx,
                        rule="ai-phrase",
                        message=f"patrón de prosa IA ({m.group(0)!r})",
                        match=m.group(0),
                    )
                )

    return findings


def check_file(path: Path, check_em_dash: bool = True) -> list[str]:
    return [
        f"{f.file}:{f.line}: {f.message}" if f.line else f"{f.file}: {f.message}"
        for f in scan_file(path, check_em_dash=check_em_dash)
    ]


def run_self_test(as_json: bool = False) -> int:
    errors: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)

        bad_md = root / "bad.md"
        bad_md.write_text(
            "\n".join(
                [
                    "---",
                    "description: crucial — ignorado en frontmatter",
                    "---",
                    "Cabe destacar que es crucial potenciar y fomentar este flujo — sin rodeos.",
                    "Este texto – usado como inciso – rompe la regla 13.",
                    "Additionally, it can enhance and foster a vibrant showcase.",
                    "Co-Authored-By: Claude <noreply@anthropic.com>",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        clean_md = root / "clean.md"
        clean_md.write_text(
            "\n".join(
                [
                    "# Guía técnica",
                    "Soporta entre 10–20 conexiones y cubre las reglas 3–33 sin relleno.",
                    "En código en línea `crucial — potenciar – inciso` se ignora.",
                    "```markdown",
                    "Cabe destacar — dentro de un bloque de código.",
                    "```",
                    "Escribe frases cortas, concretas y directas.",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        bad_findings = scan_file(bad_md)
        bad_rules = {f.rule for f in bad_findings}
        for expected_rule in ("em-dash", "en-dash-aside", "ai-phrase", "ai-attribution"):
            if expected_rule not in bad_rules:
                errors.append(f"bad.md no detectó regla esperada: {expected_rule}")

        for f in bad_findings:
            if f.rule == "em-dash" and "paréntesis" in f.message.lower():
                errors.append("el mensaje de em-dash contradice la regla 13 sugiriendo paréntesis")
            if f.line <= 3:
                errors.append(f"frontmatter YAML no debería generar hallazgos: {f}")

        matched_words = {f.match.lower() for f in bad_findings if f.rule == "ai-phrase"}
        for word in ("cabe destacar", "crucial", "potenciar", "fomentar", "additionally", "enhance", "foster", "vibrant", "showcase"):
            if word not in matched_words:
                errors.append(f"bad.md no detectó término de regla 7: {word}")

        clean_findings = scan_file(clean_md)
        if clean_findings:
            errors.append(f"clean.md produjo falsos positivos: {[asdict(f) for f in clean_findings]}")

    if as_json:
        print(json.dumps({"ok": not errors, "self_test": True, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        if errors:
            for e in errors:
                print(f"FAIL: {e}", file=sys.stderr)
        else:
            print("OK: check_slop.py self-test superado (reglas 7 y 13, rangos numéricos y atribución verificados).")
    return 0 if not errors else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Detecta patrones de prosa IA en archivos Markdown.")
    parser.add_argument("files", nargs="*", help="Archivos .md a revisar")
    parser.add_argument("--allow-em-dash", action="store_true", help="No marcar rayas largas '—' ni incisos con '–'")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emitir salida en formato JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas internas del detector")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(as_json=args.as_json)

    if not args.files:
        parser.error("indica al menos un archivo .md o usa --self-test")

    scanned = 0
    all_findings: list[Finding] = []
    for raw_path in args.files:
        p = Path(raw_path)
        if not p.is_file():
            continue
        scanned += 1
        all_findings.extend(scan_file(p, check_em_dash=not args.allow_em_dash))

    if args.as_json:
        payload = {
            "ok": len(all_findings) == 0,
            "files_scanned": scanned,
            "findings": [asdict(f) for f in all_findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for f in all_findings:
            print(f"{f.file}:{f.line}: {f.message}" if f.line else f"{f.file}: {f.message}")

    return 1 if all_findings else 0


if __name__ == "__main__":
    sys.exit(main())
