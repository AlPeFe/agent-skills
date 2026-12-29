#!/usr/bin/env python3
"""Validador determinista de cobertura de triggers, frontmatter YAML y colisiones entre skills.

Cero dependencias externas (Python 3 stdlib). Si PyYAML está disponible, lo ejecuta
como validación complementaria además del parser YAML estricto integrado.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_MAX_SKILL_BYTES = 20480

TOP_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:[ \t]+(.*))?$")
BLOCK_HEADER_RE = re.compile(r"^([>|])([+-]?[1-9]?|[1-9]?[+-]?)(?:\s+#.*)?$")
PLAIN_COLON_SPACE_RE = re.compile(r":(?:\s|$)")
RESERVED_PLAIN_START_RE = re.compile(r"^(?:[*&!%@`]|,\s|\?\s|-\s)")

NEGATIVE_CUE_RE = re.compile(
    r"(?:"
    r"\bno\s+usar\b|"
    r"\bcu[aá]ndo\s+no\s+usar\b|"
    r"\bno\s+la\s+uses\b|"
    r"\bno\s+aplicar\b|"
    r"\bsolo\s+cubre\b|"
    r"\ben\s+lugar\s+de\b|"
    r"\ben\s+vez\s+de\b|"
    r"\bdo\s+not\s+use\b|"
    r"\bdon['’]t\s+use\b|"
    r"\bnot\s+for\b|"
    r"\bwhen\s+not\s+to\s+use\b|"
    r"\binstead\s+of\b|"
    r"\bevitar\s+usar\b|"
    r"\bpara\b[^\n]{0,80}\busar\b|"
    r"\busar\b[^\n]{0,40}\ben\s+su\s+lugar\b|"
    r"->|→"
    r")",
    re.IGNORECASE,
)

NEGATIVE_SECTION_HEADING_RE = re.compile(
    r"^#{2,4}\s*(?:cu[aá]ndo\s+no\s+usar|when\s+not\s+to\s+use|no\s+usar|fuera\s+de\s+alcance)\b",
    re.IGNORECASE,
)
ANY_HEADING_RE = re.compile(r"^#{1,6}\s+")


class FrontmatterError(ValueError):
    """Error de parseo estricto de frontmatter YAML."""


def _parse_quoted_scalar(raw: str, quote: str) -> str:
    """Valida y decodifica un escalar entre comillas simples o dobles en una línea."""
    text = raw.strip()
    if len(text) < 2 or not text.startswith(quote):
        raise FrontmatterError(f"Escalar entre comillas inválido: {raw!r}")
    out: list[str] = []
    i = 1
    closed = False
    while i < len(text):
        ch = text[i]
        if quote == '"':
            if ch == "\\" and i + 1 < len(text):
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                closed = True
                rest = text[i + 1 :].strip()
                if rest and not rest.startswith("#"):
                    raise FrontmatterError(f"Texto extra tras cierre de comillas: {raw!r}")
                break
        else:
            if ch == "'" and i + 1 < len(text) and text[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            if ch == "'":
                closed = True
                rest = text[i + 1 :].strip()
                if rest and not rest.startswith("#"):
                    raise FrontmatterError(f"Texto extra tras cierre de comillas: {raw!r}")
                break
        out.append(ch)
        i += 1
    if not closed:
        raise FrontmatterError(f"Comillas sin cerrar en frontmatter: {raw!r}")
    return "".join(out)


def _strip_inline_comment(val: str) -> str:
    """Elimina comentarios YAML al final de un escalar plano (' # ...')."""
    idx = val.find(" #")
    if idx != -1:
        return val[:idx].rstrip()
    return val.rstrip()


def _parse_yaml_frontmatter_stdlib(fm_text: str) -> dict[str, Any]:
    """Parser estricto en stdlib para el subconjunto YAML usado en SKILL.md."""
    lines = fm_text.split("\n")
    data: dict[str, Any] = {}
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        if line.startswith("\t"):
            raise FrontmatterError(f"Línea {i + 1}: tabulación prohibida en indentación YAML")
        if line[0] == " ":
            raise FrontmatterError(f"Línea {i + 1}: línea indentada inesperada sin clave padre: {line!r}")

        m = TOP_KEY_RE.match(line)
        if not m:
            raise FrontmatterError(f"Línea {i + 1}: clave YAML inválida: {line!r}")

        key = m.group(1)
        if key in data:
            raise FrontmatterError(f"Línea {i + 1}: clave duplicada '{key}'")

        raw_val = m.group(2)
        if raw_val is None or raw_val.strip() == "" or raw_val.strip().startswith("#"):
            # Bloque anidado o valor vacío
            i += 1
            nested_lines: list[str] = []
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    nested_lines.append("")
                    i += 1
                    continue
                if nxt.startswith("\t"):
                    raise FrontmatterError(f"Línea {i + 1}: tabulación prohibida en bloque '{key}'")
                if nxt[0] == " ":
                    nested_lines.append(nxt)
                    i += 1
                    continue
                break
            data[key] = "\n".join(nested_lines).strip()
            continue

        val = raw_val.strip()
        block_m = BLOCK_HEADER_RE.match(val)
        if block_m:
            style = block_m.group(1)
            i += 1
            block_lines: list[str] = []
            base_indent: int | None = None
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                    continue
                if nxt.startswith("\t"):
                    raise FrontmatterError(f"Línea {i + 1}: tabulación prohibida en bloque '{key}'")
                indent = len(nxt) - len(nxt.lstrip(" "))
                if indent == 0:
                    break
                if base_indent is None:
                    base_indent = indent
                elif indent < base_indent:
                    raise FrontmatterError(
                        f"Línea {i + 1}: indentación inconsistente en bloque escalar '{key}'"
                    )
                block_lines.append(nxt[base_indent:])
                i += 1
            if style == ">":
                # Folded scalar: unir líneas contiguas con espacio, preservar saltos de párrafo
                paragraphs: list[str] = []
                buf: list[str] = []
                for bl in block_lines:
                    if bl == "":
                        if buf:
                            paragraphs.append(" ".join(buf))
                            buf = []
                    else:
                        buf.append(bl.strip())
                if buf:
                    paragraphs.append(" ".join(buf))
                data[key] = "\n\n".join(paragraphs).strip()
            else:
                data[key] = "\n".join(block_lines).strip()
            continue

        if val[0] in ('"', "'"):
            data[key] = _parse_quoted_scalar(val, val[0])
            i += 1
            continue

        if val.startswith("["):
            cleaned = _strip_inline_comment(val)
            if not cleaned.endswith("]"):
                raise FrontmatterError(f"Línea {i + 1}: lista flow sin cierre ']' en '{key}'")
            inner = cleaned[1:-1].strip()
            data[key] = [item.strip() for item in inner.split(",")] if inner else []
            i += 1
            continue

        if val.startswith("{"):
            cleaned = _strip_inline_comment(val)
            if not cleaned.endswith("}"):
                raise FrontmatterError(f"Línea {i + 1}: mapa flow sin cierre '}}' en '{key}'")
            data[key] = cleaned
            i += 1
            continue

        # Escalar plano de una línea (con posible continuación indentada)
        cleaned = _strip_inline_comment(val)
        if RESERVED_PLAIN_START_RE.match(cleaned):
            raise FrontmatterError(
                f"Línea {i + 1}: escalar plano en '{key}' empieza con carácter reservado YAML sin comillas"
            )
        if PLAIN_COLON_SPACE_RE.search(cleaned):
            raise FrontmatterError(
                f"Línea {i + 1}: escalar plano en '{key}' contiene ':' seguido de espacio sin comillas o bloque '>-'"
            )

        parts = [cleaned]
        i += 1
        while i < n:
            nxt = lines[i]
            if not nxt.strip():
                i += 1
                continue
            if nxt.startswith("\t"):
                raise FrontmatterError(f"Línea {i + 1}: tabulación prohibida en continuación de '{key}'")
            if nxt[0] == " ":
                cont = _strip_inline_comment(nxt.strip())
                if PLAIN_COLON_SPACE_RE.search(cont):
                    raise FrontmatterError(
                        f"Línea {i + 1}: continuación plana de '{key}' contiene ': ' sin comillas"
                    )
                parts.append(cont)
                i += 1
                continue
            break
        data[key] = " ".join(parts).strip()

    return data


def parse_skill_markdown(path: Path) -> tuple[dict[str, Any], str]:
    """Lee un SKILL.md, parsea estrictamente su frontmatter YAML y devuelve (frontmatter, body)."""
    raw = path.read_text(encoding="utf-8")
    normalized = raw.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        raise FrontmatterError("falta apertura de frontmatter '---'")

    close_m = re.search(r"\n---(?:\n|$)", normalized[4:])
    if not close_m:
        raise FrontmatterError("falta cierre de frontmatter '---'")

    fm_text = normalized[4 : 4 + close_m.start()]
    body = normalized[4 + close_m.end() :]

    parsed = _parse_yaml_frontmatter_stdlib(fm_text)

    # Validación complementaria con PyYAML si está instalado (sin convertirlo en dependencia)
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        yaml = None

    if yaml is not None:
        try:
            pyyaml_data = yaml.safe_load(fm_text)
        except Exception as exc:  # noqa: BLE001
            raise FrontmatterError(f"PyYAML rechazó el frontmatter: {exc}") from exc
        if not isinstance(pyyaml_data, dict):
            raise FrontmatterError("el frontmatter YAML debe ser un mapeo clave-valor")

    return parsed, body


def extract_negative_sections(body: str) -> str:
    """Extrae bloques de secciones explícitas tipo '## Cuándo NO usar'."""
    chunks: list[str] = []
    collecting = False
    for line in body.splitlines():
        if NEGATIVE_SECTION_HEADING_RE.match(line.strip()):
            collecting = True
            chunks.append(line)
            continue
        if collecting and ANY_HEADING_RE.match(line.strip()):
            collecting = False
            continue
        if collecting:
            chunks.append(line)
    return "\n".join(chunks)


def has_sibling_negative_routing(description: str, body: str, target_skill: str) -> bool:
    """Comprueba que la skill documenta enrutado negativo/desambiguación hacia target_skill."""
    token_re = re.compile(rf"(?<![a-z0-9-]){re.escape(target_skill)}(?![a-z0-9-])", re.IGNORECASE)

    # 1. En description con señal negativa/de enrutado explícita
    if token_re.search(description) and NEGATIVE_CUE_RE.search(description):
        return True

    # 2. En una sección dedicada tipo "## Cuándo NO usar"
    neg_sections = extract_negative_sections(body)
    if neg_sections and token_re.search(neg_sections):
        return True

    # 3. En la misma línea o párrafo del cuerpo con señal explícita de desambiguación
    for paragraph in re.split(r"\n\s*\n", body):
        if token_re.search(paragraph) and NEGATIVE_CUE_RE.search(paragraph):
            return True

    return False


def evaluate_repo(root: Path, triggers_path: Path) -> dict[str, Any]:
    """Ejecuta toda la batería determinista de checks sobre el repositorio."""
    errors: list[str] = []
    warnings: list[str] = []

    if not triggers_path.is_file():
        return {
            "ok": False,
            "skills_checked": 0,
            "collision_pairs_checked": 0,
            "errors": [f"No existe el archivo de triggers: {triggers_path}"],
            "warnings": [],
            "details": {},
        }

    try:
        suite = json.loads(triggers_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "skills_checked": 0,
            "collision_pairs_checked": 0,
            "errors": [f"JSON inválido en {triggers_path}: {exc}"],
            "warnings": [],
            "details": {},
        }

    if not isinstance(suite, dict):
        errors.append("triggers.json debe ser un objeto JSON en la raíz")
        suite = {}

    max_bytes = int(suite.get("max_skill_md_bytes", DEFAULT_MAX_SKILL_BYTES))
    suite_skills = suite.get("skills")
    collision_pairs = suite.get("collision_pairs")

    if not isinstance(suite_skills, dict) or not suite_skills:
        errors.append("triggers.json debe contener un objeto 'skills' no vacío")
        suite_skills = {}
    if not isinstance(collision_pairs, list) or not collision_pairs:
        errors.append("triggers.json debe contener una lista 'collision_pairs' no vacía")
        collision_pairs = []

    skills_root = root / "skills"
    if not skills_root.is_dir():
        errors.append(f"No existe la carpeta de skills: {skills_root}")
        disk_dirs: list[Path] = []
    else:
        disk_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir())

    disk_skill_names = {p.name for p in disk_dirs}
    suite_skill_names = set(suite_skills.keys())

    # (a) Cobertura bidireccional: toda skill en disco debe estar en triggers.json y viceversa
    untested = sorted(disk_skill_names - suite_skill_names)
    for name in untested:
        errors.append(f"Skill sin cobertura en triggers.json: '{name}'")

    missing_on_disk = sorted(suite_skill_names - disk_skill_names)
    for name in missing_on_disk:
        errors.append(f"Skill declarada en triggers.json pero ausente en skills/: '{name}'")

    # Validar estructura de casos por skill en triggers.json
    for sname, cfg in sorted(suite_skills.items()):
        if not isinstance(cfg, dict):
            errors.append(f"triggers.json: entrada '{sname}' debe ser un objeto")
            continue
        positives = cfg.get("positive")
        negatives = cfg.get("negative")
        if not isinstance(positives, list) or len(positives) < 2 or not all(
            isinstance(x, str) and x.strip() for x in positives
        ):
            errors.append(f"triggers.json: '{sname}' necesita al menos 2 prompts en 'positive'")
        if not isinstance(negatives, list) or len(negatives) < 1:
            errors.append(f"triggers.json: '{sname}' necesita al menos 1 caso en 'negative'")
        else:
            for idx, neg in enumerate(negatives, start=1):
                if not isinstance(neg, dict) or not isinstance(neg.get("prompt"), str) or not neg["prompt"].strip():
                    errors.append(f"triggers.json: '{sname}'.negative[{idx}] requiere 'prompt' no vacío")
                if "expected_skill" not in neg:
                    errors.append(f"triggers.json: '{sname}'.negative[{idx}] requiere campo 'expected_skill'")
                elif neg["expected_skill"] is not None and neg["expected_skill"] not in suite_skill_names:
                    errors.append(
                        f"triggers.json: '{sname}'.negative[{idx}] referencia expected_skill desconocido '{neg['expected_skill']}'"
                    )

    # (b) Parseo estricto de YAML, nombre == carpeta, description no vacía y tamaño <= 20 KB
    parsed_skills: dict[str, dict[str, Any]] = {}
    for skill_dir in disk_dirs:
        sname = skill_dir.name
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"skills/{sname}: falta SKILL.md")
            continue

        size_bytes = skill_md.stat().st_size
        if size_bytes > max_bytes:
            errors.append(
                f"skills/{sname}/SKILL.md supera el límite de {max_bytes} bytes ({size_bytes} bytes)"
            )

        try:
            fm, body = parse_skill_markdown(skill_md)
        except FrontmatterError as exc:
            errors.append(f"skills/{sname}/SKILL.md: frontmatter YAML inválido ({exc})")
            continue

        fm_name = fm.get("name")
        if not isinstance(fm_name, str) or not fm_name.strip():
            errors.append(f"skills/{sname}/SKILL.md: falta campo 'name' en frontmatter")
        elif fm_name.strip() != sname:
            errors.append(
                f"skills/{sname}/SKILL.md: 'name' ({fm_name!r}) no coincide con la carpeta ({sname!r})"
            )

        fm_desc = fm.get("description")
        if not isinstance(fm_desc, str) or not fm_desc.strip():
            errors.append(f"skills/{sname}/SKILL.md: campo 'description' ausente o vacío")
            fm_desc_str = ""
        else:
            fm_desc_str = fm_desc.strip()
            if len(fm_desc_str) < 20:
                warnings.append(f"skills/{sname}/SKILL.md: 'description' demasiado corta ({len(fm_desc_str)} chars)")

        parsed_skills[sname] = {
            "bytes": size_bytes,
            "name": fm_name,
            "description": fm_desc_str,
            "body": body,
        }

    # (c) Validación de pares de colisión y enrutado negativo explícito
    pairs_checked = 0
    for idx, pair in enumerate(collision_pairs, start=1):
        if not isinstance(pair, dict):
            errors.append(f"collision_pairs[{idx}] debe ser un objeto")
            continue
        pair_id = str(pair.get("id", f"pair-{idx}"))
        pair_skills = pair.get("skills")
        if not isinstance(pair_skills, list) or len(pair_skills) != 2 or pair_skills[0] == pair_skills[1]:
            errors.append(f"collision_pairs '{pair_id}': 'skills' debe listar exactamente 2 skills distintas")
            continue

        s_a, s_b = pair_skills[0], pair_skills[1]
        missing_pair = [s for s in (s_a, s_b) if s not in parsed_skills]
        if missing_pair:
            errors.append(f"collision_pairs '{pair_id}': skills no parseadas o ausentes: {', '.join(missing_pair)}")
            continue

        req_from = pair.get("require_routing_from", [s_a, s_b])
        if not isinstance(req_from, list) or not req_from or not set(req_from).issubset({s_a, s_b}):
            errors.append(f"collision_pairs '{pair_id}': 'require_routing_from' inválido")
            continue

        cases = pair.get("disambiguation_cases")
        if not isinstance(cases, list) or len(cases) < 2:
            errors.append(f"collision_pairs '{pair_id}': requiere al menos 2 'disambiguation_cases'")
        else:
            for cidx, case in enumerate(cases, start=1):
                if not isinstance(case, dict):
                    errors.append(f"collision_pairs '{pair_id}'.disambiguation_cases[{cidx}] inválido")
                    continue
                exp = case.get("expected")
                not_exp = case.get("not_expected")
                if {exp, not_exp} != {s_a, s_b}:
                    errors.append(
                        f"collision_pairs '{pair_id}'.disambiguation_cases[{cidx}]: expected/not_expected deben cubrir {s_a} y {s_b}"
                    )

        for src in req_from:
            other = s_b if src == s_a else s_a
            info = parsed_skills[src]
            if not has_sibling_negative_routing(info["description"], info["body"], other):
                errors.append(
                    f"Colisión '{pair_id}': skills/{src}/SKILL.md no tiene enrutado negativo explícito hacia '{other}'"
                )

        pairs_checked += 1

    return {
        "ok": len(errors) == 0,
        "skills_checked": len(disk_dirs),
        "collision_pairs_checked": pairs_checked,
        "errors": errors,
        "warnings": warnings,
        "details": {
            "max_skill_md_bytes": max_bytes,
            "skills": {k: {"bytes": v["bytes"]} for k, v in sorted(parsed_skills.items())},
        },
    }


def _write_fixture_repo(base: Path, skills_content: dict[str, str], triggers: dict[str, Any]) -> Path:
    for sname, content in skills_content.items():
        sdir = base / "skills" / sname
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "SKILL.md").write_text(content, encoding="utf-8")
    evals_dir = base / "evals"
    evals_dir.mkdir(parents=True, exist_ok=True)
    tpath = evals_dir / "triggers.json"
    tpath.write_text(json.dumps(triggers, indent=2, ensure_ascii=False), encoding="utf-8")
    return tpath


def run_self_test() -> dict[str, Any]:
    """Verifica tanto el caso válido como la detección de fallos sintéticos."""
    checks: list[dict[str, Any]] = []

    base_triggers = {
        "schema_version": 1,
        "max_skill_md_bytes": 20480,
        "skills": {
            "alpha": {
                "positive": ["usa alpha para prosa", "limpia este texto con alpha"],
                "negative": [{"prompt": "arregla el CSS con beta", "expected_skill": "beta"}],
            },
            "beta": {
                "positive": ["usa beta para UI", "revisa el CSS con beta"],
                "negative": [{"prompt": "limpia este Markdown con alpha", "expected_skill": "alpha"}],
            },
        },
        "collision_pairs": [
            {
                "id": "alpha-vs-beta",
                "skills": ["alpha", "beta"],
                "require_routing_from": ["alpha", "beta"],
                "disambiguation_cases": [
                    {"prompt": "prosa", "expected": "alpha", "not_expected": "beta"},
                    {"prompt": "css", "expected": "beta", "not_expected": "alpha"},
                ],
            }
        ],
    }

    alpha_ok = (
        "---\n"
        "name: alpha\n"
        "description: >-\n"
        "  Skill para prosa y texto Markdown. No usar para CSS ni pantallas (usar beta).\n"
        "---\n\n"
        "# Alpha\n\n## Cuándo NO usar\n- Para interfaces y CSS usar `beta`.\n"
    )
    beta_ok = (
        "---\n"
        "name: beta\n"
        "description: >-\n"
        "  Skill para interfaces HTML y CSS. No usar para prosa o docs Markdown (usar alpha).\n"
        "---\n\n"
        "# Beta\n\n## Cuándo NO usar\n- Para texto en prosa usar `alpha`.\n"
    )

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": passed, "detail": detail})

    # 1. Caso PASS completo
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        tpath = _write_fixture_repo(root, {"alpha": alpha_ok, "beta": beta_ok}, base_triggers)
        res = evaluate_repo(root, tpath)
        record("synthetic_pass", res["ok"] and res["skills_checked"] == 2, f"errors={res['errors']}")

    # 2. Skill sin cobertura en triggers.json
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        gamma_ok = (
            "---\nname: gamma\ndescription: Skill extra sin declarar en la suite de triggers.\n---\n# Gamma\n"
        )
        tpath = _write_fixture_repo(
            root, {"alpha": alpha_ok, "beta": beta_ok, "gamma": gamma_ok}, base_triggers
        )
        res = evaluate_repo(root, tpath)
        hit = (not res["ok"]) and any("sin cobertura" in e and "gamma" in e for e in res["errors"])
        record("detect_untested_skill", hit, f"errors={res['errors']}")

    # 3. YAML roto (dos puntos + espacio sin comillas en escalar plano)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        alpha_bad_yaml = (
            "---\n"
            "name: alpha\n"
            "description: Usar cuando haya dudas: preguntar primero y no usar beta.\n"
            "---\n# Alpha\n"
        )
        tpath = _write_fixture_repo(root, {"alpha": alpha_bad_yaml, "beta": beta_ok}, base_triggers)
        res = evaluate_repo(root, tpath)
        hit = (not res["ok"]) and any("frontmatter YAML inválido" in e for e in res["errors"])
        record("detect_broken_yaml_colon", hit, f"errors={res['errors']}")

    # 4. Nombre de frontmatter distinto al nombre de la carpeta
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        alpha_mismatch = alpha_ok.replace("name: alpha", "name: wrong-name")
        tpath = _write_fixture_repo(root, {"alpha": alpha_mismatch, "beta": beta_ok}, base_triggers)
        res = evaluate_repo(root, tpath)
        hit = (not res["ok"]) and any("no coincide con la carpeta" in e for e in res["errors"])
        record("detect_name_mismatch", hit, f"errors={res['errors']}")

    # 5. SKILL.md por encima del techo de 20 KB
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        alpha_huge = alpha_ok + ("x" * 21000) + "\n"
        tpath = _write_fixture_repo(root, {"alpha": alpha_huge, "beta": beta_ok}, base_triggers)
        res = evaluate_repo(root, tpath)
        hit = (not res["ok"]) and any("supera el límite" in e for e in res["errors"])
        record("detect_oversized_skill", hit, f"errors={res['errors']}")

    # 6. Falta enrutado negativo en un par de colisión
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        alpha_no_routing = (
            "---\n"
            "name: alpha\n"
            "description: >-\n"
            "  Skill genérica para texto en prosa y edición ligera.\n"
            "---\n\n# Alpha\n\nEdita texto limpio.\n"
        )
        tpath = _write_fixture_repo(root, {"alpha": alpha_no_routing, "beta": beta_ok}, base_triggers)
        res = evaluate_repo(root, tpath)
        hit = (not res["ok"]) and any("enrutado negativo explícito" in e for e in res["errors"])
        record("detect_missing_collision_routing", hit, f"errors={res['errors']}")

    # 7. Description vacía
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        alpha_empty_desc = "---\nname: alpha\ndescription: \"\"\n---\n# Alpha\n"
        tpath = _write_fixture_repo(root, {"alpha": alpha_empty_desc, "beta": beta_ok}, base_triggers)
        res = evaluate_repo(root, tpath)
        hit = (not res["ok"]) and any("description" in e and "vacío" in e for e in res["errors"])
        record("detect_empty_description", hit, f"errors={res['errors']}")

    passed_count = sum(1 for c in checks if c["passed"])
    return {
        "ok": passed_count == len(checks),
        "passed": passed_count,
        "total": len(checks),
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Valida cobertura de evals/triggers.json, frontmatter YAML estricto, techo 20 KB y colisiones entre skills."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Raíz del repositorio (por defecto: padre de evals/)",
    )
    parser.add_argument(
        "--triggers",
        type=Path,
        default=None,
        help="Ruta a triggers.json (por defecto: <root>/evals/triggers.json)",
    )
    parser.add_argument("--json", action="store_true", help="Salida estructurada en JSON")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Ejecuta pruebas sintéticas de aprobación y detección de fallos",
    )
    args = parser.parse_args()

    if args.self_test:
        result = run_self_test()
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            status = "PASS" if result["ok"] else "FAIL"
            print(f"check_triggers self-test: {status} ({result['passed']}/{result['total']})")
            for chk in result["checks"]:
                mark = "OK" if chk["passed"] else "FAIL"
                print(f"  [{mark}] {chk['name']}: {chk['detail']}")
        return 0 if result["ok"] else 1

    triggers_path = args.triggers or (args.root / "evals" / "triggers.json")
    result = evaluate_repo(args.root, triggers_path)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if result["ok"]:
            print(
                f"OK: {result['skills_checked']} skills y {result['collision_pairs_checked']} pares de colisión validados."
            )
            for w in result["warnings"]:
                print(f"AVISO: {w}")
        else:
            print("FALLOS EN EVALS DE TRIGGERS:")
            for err in result["errors"]:
                print(f"- {err}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
