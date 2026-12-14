#!/usr/bin/env python3
"""Comprobación determinista de patrones de prosa IA (unslop) en archivos Markdown."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

AI_PHRASES = [
    # Español
    r"\bcabe destacar\b",
    r"\bes fundamental\b",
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
    r"\bdelve\b",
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


def strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def check_file(path: Path, check_em_dash: bool = True) -> list[str]:
    issues: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [f"{path}: no se pudo leer ({exc})"]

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
                issues.append(f"{path}:{idx}: atribución a IA detectada ({m.group(0)!r})")

        if check_em_dash and "—" in clean:
            issues.append(f"{path}:{idx}: raya larga '—' en prosa (usar punto, coma o paréntesis)")

        for pat in COMPILED_PHRASES:
            m = pat.search(clean)
            if m:
                issues.append(f"{path}:{idx}: patrón de prosa IA ({m.group(0)!r})")

    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Detecta patrones de prosa IA en archivos Markdown.")
    parser.add_argument("files", nargs="+", help="Archivos .md a revisar")
    parser.add_argument("--allow-em-dash", action="store_true", help="No marcar rayas largas '—'")
    args = parser.parse_args()

    all_issues: list[str] = []
    for raw_path in args.files:
        p = Path(raw_path)
        if not p.is_file():
            continue
        all_issues.extend(check_file(p, check_em_dash=not args.allow_em_dash))

    if all_issues:
        for issue in all_issues:
            print(issue)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
