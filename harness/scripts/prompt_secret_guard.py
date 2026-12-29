#!/usr/bin/env python3
"""Prompt secret guard dual (Hook H3): PreInvocation (Antigravity) y UserPromptSubmit (Claude Code).

Inspecciona la entrada del usuario buscando secretos de alta confianza:
- Claves privadas PEM (bloquea / termina inmediatamente la invocación).
- Tokens reales (hf_, ghp_, github_pat_, AKIA..., sshpass -p): inyecta aviso
  al modelo y al usuario para nunca repetir/guardar el valor y rotarlo cuanto antes.

En Antigravity PreInvocation SOLO actúa cuando invocationNum == 0 para evitar
re-inyectar en cada vuelta de herramientas.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

PEM_PATTERN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")

TOKEN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "token HuggingFace"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "GitHub PAT"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "GitHub fine-grained PAT"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS Access Key ID"),
    (re.compile(r"\bsshpass\s+-p\s*\S+", re.IGNORECASE), "contraseña en línea con sshpass -p"),
]


def detect_protocol(payload: dict) -> str:
    if (
        "hookEventName" in payload
        or "invocationNum" in payload
        or "lastUserInput" in payload
        or "conversationId" in payload
    ):
        return "antigravity"
    return "claude"


def inspect_prompt(text: str) -> tuple[bool, list[str]]:
    """Devuelve (has_pem, found_labels) sin incluir nunca el secreto real."""
    if not text:
        return False, []
    has_pem = bool(PEM_PATTERN.search(text))
    labels: list[str] = []
    if has_pem:
        labels.append("clave privada PEM")
    for pat, label in TOKEN_PATTERNS:
        if pat.search(text):
            labels.append(label)
    return has_pem, labels


def build_antigravity_response(payload: dict) -> dict:
    # Crítico: PreInvocation corre antes de cada llamada al modelo; solo evaluar en invocationNum == 0
    if payload.get("invocationNum", 0) != 0:
        return {}

    user_input = payload.get("lastUserInput")
    if not isinstance(user_input, str) or not user_input.strip():
        return {}

    has_pem, labels = inspect_prompt(user_input)
    if not labels:
        return {}

    if has_pem:
        return {
            "injectSteps": [
                {
                    "errorMessage": {
                        "userMessage": (
                            "Bloqueado por prompt_secret_guard (H3): se detectó una clave privada PEM en el prompt. "
                            "Rótala de inmediato y usa alias SSH (~/.ssh/config), request_secret o Bitwarden Secrets "
                            "Manager (bws) en lugar de pegarla en el chat."
                        )
                    }
                }
            ],
            "terminationBehavior": "terminate",
        }

    joined = ", ".join(labels)
    sys_msg = (
        f"AVISO DE SEGURIDAD (prompt_secret_guard): el mensaje del usuario contiene un posible secreto "
        f"de alta confianza ({joined}). NUNCA repitas, imprimas, escribas en archivos ni pases ese valor "
        f"en comandos o commits. Advierte brevemente al usuario que debe rotarlo y usar request_secret, "
        f"alias SSH (~/.ssh/config) o Bitwarden Secrets Manager (bws)."
    )
    user_md = (
        f"**Aviso de seguridad (H3):** se detectó un posible secreto (`{joined}`) en tu mensaje. "
        "Rótalo cuanto antes y usa `request_secret`, alias SSH o `bws` en lugar de pegarlo en el prompt."
    )
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": sys_msg,
                    "metadata": {"user_markdown": user_md},
                }
            }
        ]
    }


def handle_claude(payload: dict) -> tuple[int, str, str]:
    """Devuelve (exit_code, stdout, stderr) para Claude Code UserPromptSubmit."""
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return 0, "", ""

    has_pem, labels = inspect_prompt(prompt)
    if not labels:
        return 0, "", ""

    if has_pem:
        msg = (
            "Bloqueado por prompt_secret_guard (H3): se detectó una clave privada PEM en el prompt. "
            "Rótala de inmediato y usa alias SSH (~/.ssh/config), request_secret o bws."
        )
        return 2, "", msg

    joined = ", ".join(labels)
    ctx = (
        f"AVISO DE SEGURIDAD (prompt_secret_guard): se detectó un posible secreto ({joined}) en el prompt. "
        "NUNCA repitas, almacenes ni registres ese valor en archivos, comandos o commits. "
        "Recomienda rotarlo y usar request_secret, alias SSH o bws."
    )
    out = json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": ctx,
            }
        },
        ensure_ascii=False,
    )
    return 0, out, ""


def run_self_test() -> int:
    errors: list[str] = []

    def expect(name: str, cond: bool, detail: str = "") -> None:
        if not cond:
            errors.append(f"{name}: {detail}")

    fake_hf = "hf_" + "X" * 24
    fake_ghp = "ghp_" + "Y" * 24
    fake_pat = "github_pat_" + "Z" * 24
    fake_aws = "AKIA" + "9876543210ABCDEF"
    fake_pem = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nabc\n-----END " + "OPENSSH PRIVATE KEY-----"

    # 1. Antigravity: invocationNum != 0 debe ser no-op ({})
    res_skip = build_antigravity_response(
        {"hookEventName": "PreInvocation", "invocationNum": 1, "lastUserInput": f"usa {fake_ghp}"}
    )
    expect("agy_skip_inv1", res_skip == {}, f"obtuvo {res_skip}")

    # 2. Antigravity: prompt limpio -> {}
    res_clean = build_antigravity_response(
        {"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": "Arregla el bug en main.rs"}
    )
    expect("agy_clean", res_clean == {}, f"obtuvo {res_clean}")

    # 3. Antigravity: tokens -> strict protojson sin filtrar el secreto
    for name, prompt_text, secret_val in (
        ("hf", f"mi token es {fake_hf}", fake_hf),
        ("ghp", f"export GH={fake_ghp}", fake_ghp),
        ("pat", f"pat={fake_pat}", fake_pat),
        ("aws", f"key {fake_aws}", fake_aws),
        ("sshpass", "ejecuta sshpass -p SuperPass123 ssh host", "SuperPass123"),
    ):
        res = build_antigravity_response(
            {"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": prompt_text}
        )
        raw_out = json.dumps(res, ensure_ascii=False)
        expect(f"agy_{name}_keys", set(res.keys()) == {"injectSteps"}, f"keys={res.keys()}")
        steps = res.get("injectSteps") or []
        expect(f"agy_{name}_step", len(steps) == 1 and "systemMessage" in steps[0], f"steps={steps}")
        sm = steps[0].get("systemMessage", {}) if steps else {}
        expect(
            f"agy_{name}_nested",
            isinstance(sm.get("systemMessage"), str) and isinstance(sm.get("metadata", {}).get("user_markdown"), str),
            f"sm={sm}",
        )
        expect(f"agy_{name}_no_leak", secret_val not in raw_out, "filtró el secreto en la salida")

    # 4. Antigravity: PEM -> errorMessage + terminate
    res_pem = build_antigravity_response(
        {"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": fake_pem}
    )
    expect(
        "agy_pem_terminate",
        res_pem.get("terminationBehavior") == "terminate"
        and "errorMessage" in (res_pem.get("injectSteps") or [{}])[0]
        and "userMessage" in (res_pem.get("injectSteps") or [{}])[0].get("errorMessage", {}),
        f"res={res_pem}",
    )

    # 5. Claude Code: token -> additionalContext, PEM -> exit 2, limpio -> exit 0 vacío
    rc_tok, out_tok, _ = handle_claude({"hook_event_name": "UserPromptSubmit", "prompt": f"usa {fake_ghp}"})
    expect("claude_tok_rc", rc_tok == 0 and fake_ghp not in out_tok, f"rc={rc_tok} out={out_tok}")
    parsed_tok = json.loads(out_tok)
    expect(
        "claude_tok_ctx",
        parsed_tok.get("hookSpecificOutput", {}).get("hookEventName") == "UserPromptSubmit",
        f"parsed={parsed_tok}",
    )

    rc_pem, _, err_pem = handle_claude({"hook_event_name": "UserPromptSubmit", "prompt": fake_pem})
    expect("claude_pem_block", rc_pem == 2 and "PEM" in err_pem, f"rc={rc_pem} err={err_pem}")

    rc_ok, out_ok, _ = handle_claude({"hook_event_name": "UserPromptSubmit", "prompt": "hola mundo"})
    expect("claude_clean", rc_ok == 0 and out_ok == "", f"rc={rc_ok} out={out_ok}")

    if errors:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    print("OK: prompt_secret_guard.py self-test superado (Antigravity PreInvocation + Claude UserPromptSubmit).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--self-test", action="store_true")
    args, _ = parser.parse_known_args()
    if args.self_test:
        return run_self_test()

    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    protocol = detect_protocol(payload)
    if protocol == "antigravity":
        print(json.dumps(build_antigravity_response(payload), ensure_ascii=False))
        return 0

    rc, out, err = handle_claude(payload)
    if out:
        print(out)
    if err:
        sys.stderr.write(err + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
