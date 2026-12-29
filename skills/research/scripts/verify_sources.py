#!/usr/bin/env python3
"""Deterministic citation ledger, verbatim quote verifier, 3-state liveness & drift checker (stdlib only).

Subcommands:
- reset: initialize/clear a parallel-safe url -> [n] ledger
- add: idempotently normalize URL and assign/return integer [n]
- list: display current ledger entries
- quote: verify >=3-word verbatim quote against fetched text and record it
- render: emit markdown, plain, or footnotes reference list
- check-urls: 3-state URL liveness audit (resolved / unresolved / indeterminate) reusing safe_fetch SSRF guard
- verify: audit a draft .md against ledger + corpus (citation integrity, density, placeholders,
          date order, URL-stripped number/version/date tripwire, semantic-drift tripwire, coverage)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Import sibling SSRF guard without external dependencies
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import safe_fetch  # noqa: E402

TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "gbraid",
    "wbraid",
    "mc_cid",
    "mc_eid",
    "ref_src",
    "ref_url",
    "igshid",
    "si",
    "_hsenc",
    "_hsmi",
    "mkt_tok",
    "yclid",
    "msclkid",
}

URL_RE = re.compile(r"https?://[^\s<>)\]]+", re.IGNORECASE)
MD_LINK_TARGET_RE = re.compile(r"\]\([^)]+\)")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
UNTRUSTED_MARKER_RE = re.compile(r"^<<<(?:END_)?UNTRUSTED_SOURCE_DATA[^>]*>>>$", re.MULTILINE)
INLINE_CITE_RE = re.compile(r"(?<!\!)\[(\d+)\](?!\s*[:(])")
PLACEHOLDER_RE = re.compile(r"\[\s*(?:TBD|TODO|FIXME|XXX|CITATION\s+NEEDED)\s*\]", re.IGNORECASE)
UNVERIFIED_RE = re.compile(r"\[unverified\]", re.IGNORECASE)
DATE_YMD_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

# Quantitative tokens: versions, percentages, currencies, ISO dates, years, numbers >=2 digits or decimal
QUANT_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_])("
    r"v?\d+\.\d+(?:\.\d+)+"  # semver / multi-dot version
    r"|\d{4}-\d{2}-\d{2}"  # ISO date
    r"|\d+(?:[.,]\d+)?%"  # percentage
    r"|[$€£¥]\s*\d+(?:[.,]\d+)*"  # prefix currency
    r"|\d+(?:[.,]\d+)*\s*[€£¥]"  # suffix currency
    r"|\d{1,3}(?:,\d{3})+(?:\.\d+)?"  # comma-grouped number
    r"|\d+\.\d+"  # decimal
    r"|\d{2,}"  # 2+ digit integer (years, counts, sizes)
    r")(?![A-Za-z0-9_])"
)

# Semantic-drift patterns (EN + ES)
NEGATION_RE = re.compile(
    r"(?i)\b(?:not|no|never|cannot|can't|won't|doesn't|don't|didn't|isn't|aren't|without|none|neither|nor"
    r"|nunca|jam[aá]s|sin|ning[uú]n|ninguno|ninguna|tampoco)\b"
)
DIR_UP_RE = re.compile(
    r"(?i)\b(?:increase[ds]?|increasing|higher|more|faster|greater|grew|growth|rose|rises|improved|above"
    r"|aumenta\w*|mayor(?:es)?|m[aá]s|sube\w*|subi[oó]|crece\w*|superior(?:es)?|encima)\b"
)
DIR_DOWN_RE = re.compile(
    r"(?i)\b(?:decrease[ds]?|decreasing|lower|less|slower|fewer|reduced|reduction|dropped|fell|below|worse"
    r"|disminuy\w*|menor(?:es)?|menos|baja\w*|baj[oó]|reduce\w*|reducci[oó]n|inferior(?:es)?|debajo)\b"
)
CAUSAL_RE = re.compile(
    r"(?i)\b(?:causes?|caused\s+by|leads?\s+to|results?\s+in|proves?|directly\s+drives?"
    r"|causa\w*|provoca\w*|demuestra\w*|produce\s+directamente|genera\w*)\b"
)
CORRELATIONAL_RE = re.compile(
    r"(?i)\b(?:associated\s+with|correlated\s+with|linked\s+to|suggests?|observed\s+with"
    r"|asociad[oa]\s+con|correlacionad[oa]|vinculad[oa]|sugiere)\b"
)
HEDGING_RE = re.compile(
    r"(?i)\b(?:may|might|could|possibly|potentially|some|only|in\s+some\s+cases|up\s+to|approximately|roughly"
    r"|puede[n]?|podr[ií]a[n]?|posiblemente|algun[oa]s?|solo|s[oó]lo|[uú]nicamente|en\s+ciertos\s+casos|hasta|aproximadamente)\b"
)


def default_ledger_path() -> Path:
    env_path = os.environ.get("RESEARCH_LEDGER", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return Path.cwd() / ".research-sources.json"


def normalize_url(raw_url: str) -> str:
    """Normalize URL: lowercase scheme/host, drop default port, strip #fragment and tracking params."""
    parsed = urllib.parse.urlsplit(raw_url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"URL inválida para ledger: {raw_url!r}")
    host = parsed.hostname.lower().rstrip(".")
    port = parsed.port
    default_port = 443 if scheme == "https" else 80
    netloc = host if (port is None or port == default_port) else f"{host}:{port}"

    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    kept_params: list[tuple[str, str]] = []
    for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True):
        kl = k.lower()
        if kl.startswith("utm_") or kl in TRACKING_PARAMS:
            continue
        kept_params.append((k, v))
    query = urllib.parse.urlencode(kept_params, doseq=True)

    return urllib.parse.urlunsplit((scheme, netloc, path, query, ""))


class _LedgerLock:
    """Cross-process exclusive lockfile using O_CREAT | O_EXCL."""

    def __init__(self, ledger_path: Path, timeout: float = 10.0, stale_seconds: float = 30.0) -> None:
        self.lock_path = ledger_path.with_suffix(ledger_path.suffix + ".lock")
        self.timeout = timeout
        self.stale_seconds = stale_seconds
        self._fd: int | None = None

    def __enter__(self) -> "_LedgerLock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout
        sleep_s = 0.01
        while True:
            try:
                self._fd = os.open(
                    str(self.lock_path),
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )
                os.write(self._fd, f"{os.getpid()}\n".encode("ascii"))
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.lock_path.stat().st_mtime
                    if age > self.stale_seconds:
                        os.unlink(self.lock_path)
                        continue
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"No se pudo adquirir lock del ledger: {self.lock_path}")
                time.sleep(sleep_s)
                sleep_s = min(0.1, sleep_s * 1.5)

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        try:
            os.unlink(self.lock_path)
        except OSError:
            pass


def _empty_ledger() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "created_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [],
    }


def _read_ledger_unlocked(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return _empty_ledger()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError(f"Ledger corrupto: {path}")
    return data


def _write_ledger_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=str(path.parent), delete=False
    ) as tf:
        json.dump(data, tf, ensure_ascii=False, indent=2)
        tf.write("\n")
        tmp_name = tf.name
    os.replace(tmp_name, path)


def ledger_reset(path: Path) -> dict[str, Any]:
    with _LedgerLock(path):
        data = _empty_ledger()
        _write_ledger_atomic(path, data)
    return {"ok": True, "ledger": str(path), "count": 0}


def ledger_add(
    path: Path,
    raw_url: str,
    *,
    title: str | None = None,
    published_date: str | None = None,
    retrieved_at: str | None = None,
    corpus_file: str | None = None,
) -> dict[str, Any]:
    norm_url = normalize_url(raw_url)
    today = retrieved_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    with _LedgerLock(path):
        data = _read_ledger_unlocked(path)
        for src in data["sources"]:
            if src.get("url") == norm_url:
                updated = False
                if title and not src.get("title"):
                    src["title"] = title.strip()
                    updated = True
                if published_date and not src.get("published_date"):
                    src["published_date"] = published_date.strip()
                    updated = True
                if corpus_file and not src.get("corpus_file"):
                    src["corpus_file"] = str(corpus_file)
                    updated = True
                if updated:
                    _write_ledger_atomic(path, data)
                return {"ok": True, "id": src["id"], "url": norm_url, "created": False, "source": src}

        next_id = max((int(s["id"]) for s in data["sources"]), default=0) + 1
        entry = {
            "id": next_id,
            "url": norm_url,
            "raw_url": raw_url.strip(),
            "title": (title or "").strip(),
            "published_date": (published_date or "").strip() or None,
            "retrieved_at": today,
            "corpus_file": str(corpus_file) if corpus_file else None,
            "quotes": [],
            "liveness": None,
        }
        data["sources"].append(entry)
        _write_ledger_atomic(path, data)
        return {"ok": True, "id": next_id, "url": norm_url, "created": True, "source": entry}


def ledger_list(path: Path) -> dict[str, Any]:
    data = _read_ledger_unlocked(path)
    return {"ok": True, "ledger": str(path), "count": len(data["sources"]), "sources": data["sources"]}


def _match_key(text: str) -> str:
    """Normalize prose for verbatim quote matching (strips markdown links/formatting & normalizes spaces)."""
    cleaned = UNTRUSTED_MARKER_RE.sub("", text)
    cleaned = unicodedata.normalize("NFC", cleaned)
    cleaned = MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = cleaned.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    cleaned = cleaned.replace("\u2013", "-").replace("\u2014", "-")
    cleaned = re.sub(r"[*_~`]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().casefold()
    return cleaned


def ledger_quote(path: Path, source_id: int, quote_text: str, from_path: str) -> dict[str, Any]:
    words = [w for w in re.split(r"\s+", quote_text.strip()) if w]
    if len(words) < 3:
        return {
            "ok": False,
            "error": "quote_too_short",
            "detail": f"La cita requiere al menos 3 palabras (recibidas: {len(words)})",
        }

    if from_path == "-":
        raw_source = sys.stdin.read()
        source_label = "<stdin>"
    else:
        p = Path(from_path)
        if not p.is_file():
            return {"ok": False, "error": "source_file_missing", "detail": f"No existe: {from_path}"}
        raw_source = p.read_text(encoding="utf-8", errors="replace")
        source_label = str(p)

    q_key = _match_key(quote_text)
    h_key = _match_key(raw_source)
    if q_key not in h_key:
        return {
            "ok": False,
            "error": "quote_not_found_in_source",
            "detail": "La cita literal no aparece en el texto descargado de la fuente",
        }

    with _LedgerLock(path):
        data = _read_ledger_unlocked(path)
        target = next((s for s in data["sources"] if int(s["id"]) == source_id), None)
        if target is None:
            return {"ok": False, "error": "unknown_source_id", "detail": f"No existe fuente [{source_id}]"}
        existing = [q.get("text") for q in target.get("quotes", [])]
        if quote_text.strip() not in existing:
            target.setdefault("quotes", []).append({"text": quote_text.strip(), "source_file": source_label})
        if from_path != "-" and not target.get("corpus_file"):
            target["corpus_file"] = source_label
        _write_ledger_atomic(path, data)

    return {"ok": True, "id": source_id, "quote": quote_text.strip(), "source_file": source_label}


def ledger_render(path: Path, fmt: str = "markdown") -> dict[str, Any]:
    data = _read_ledger_unlocked(path)
    lines: list[str] = []
    for src in data["sources"]:
        sid = src["id"]
        title = src.get("title") or src["url"]
        url = src["url"]
        meta_parts: list[str] = []
        if src.get("published_date"):
            meta_parts.append(f"pub: {src['published_date']}")
        if src.get("retrieved_at"):
            meta_parts.append(f"consultado: {src['retrieved_at']}")
        meta = f" ({', '.join(meta_parts)})" if meta_parts else ""

        if fmt == "markdown":
            lines.append(f"[{sid}] [{title}]({url}){meta}")
        elif fmt == "footnotes":
            lines.append(f"[^{sid}]: {title} {url}{meta}")
        else:
            lines.append(f"[{sid}] {title} - {url}{meta}")

    return {"ok": True, "format": fmt, "count": len(lines), "rendered": "\n".join(lines)}


def _probe_single_url(
    url: str,
    *,
    timeout: float,
    _allow_loopback_for_self_test: bool = False,
) -> dict[str, Any]:
    checked_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for method in ("HEAD", "GET"):
        try:
            res = safe_fetch.pinned_request(
                url,
                method=method,
                timeout=timeout,
                max_bytes=65536,
                max_redirects=5,
                _allow_loopback_for_self_test=_allow_loopback_for_self_test,
            )
            status = int(res["status"])
            if method == "HEAD" and status in {400, 405, 501}:
                continue
            if 200 <= status < 300:
                state = "resolved"
            elif status in {404, 410}:
                state = "unresolved"
            else:
                # 401, 403, 429, 5xx -> indeterminate (never silently treat as dead or live)
                state = "indeterminate"
            retry_after = res["headers"].get("retry-after")
            capped_retry = None
            if retry_after and retry_after.isdigit():
                capped_retry = min(30, int(retry_after))
            return {
                "state": state,
                "status": status,
                "final_url": res["final_url"],
                "retry_after_capped": capped_retry,
                "checked_at": checked_at,
                "detail": f"HTTP {status}",
            }
        except safe_fetch.SSRFError as exc:
            return {
                "state": "indeterminate",
                "status": None,
                "final_url": None,
                "checked_at": checked_at,
                "detail": f"ssrf_blocked: {exc}",
            }
        except safe_fetch.FetchError as exc:
            msg = str(exc)
            # NXDOMAIN / name not known -> unresolved; timeout/reset -> indeterminate
            cause = exc.__cause__
            if isinstance(cause, socket.gaierror) and getattr(cause, "errno", None) in {
                socket.EAI_NONAME,
                getattr(socket, "EAI_NODATA", -5),
            }:
                return {
                    "state": "unresolved",
                    "status": None,
                    "final_url": None,
                    "checked_at": checked_at,
                    "detail": f"dns_nxdomain: {msg}",
                }
            return {
                "state": "indeterminate",
                "status": None,
                "final_url": None,
                "checked_at": checked_at,
                "detail": f"network_error: {msg}",
            }

    return {
        "state": "indeterminate",
        "status": None,
        "final_url": None,
        "checked_at": checked_at,
        "detail": "probe_exhausted",
    }


def ledger_check_urls(
    path: Path,
    *,
    timeout: float = 10.0,
    _allow_loopback_for_self_test: bool = False,
) -> dict[str, Any]:
    data = _read_ledger_unlocked(path)
    results: list[dict[str, Any]] = []
    counts = {"resolved": 0, "unresolved": 0, "indeterminate": 0}

    with _LedgerLock(path):
        data = _read_ledger_unlocked(path)
        for src in data["sources"]:
            probe = _probe_single_url(
                src["url"],
                timeout=timeout,
                _allow_loopback_for_self_test=_allow_loopback_for_self_test,
            )
            src["liveness"] = probe
            counts[probe["state"]] += 1
            results.append({"id": src["id"], "url": src["url"], **probe})
        _write_ledger_atomic(path, data)

    return {
        "ok": counts["unresolved"] == 0,
        "counts": counts,
        "results": results,
    }


def _strip_code_fences(md_text: str) -> str:
    out: list[str] = []
    in_fence = False
    for line in md_text.splitlines():
        if line.strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def _strip_urls_and_ids(text: str) -> str:
    """Remove URLs, markdown link targets, untrusted markers, and citation IDs so URL numbers cannot self-support claims."""
    cleaned = UNTRUSTED_MARKER_RE.sub("", text)
    cleaned = MD_LINK_TARGET_RE.sub("]", cleaned)
    cleaned = URL_RE.sub(" ", cleaned)
    cleaned = INLINE_CITE_RE.sub(" ", cleaned)
    return cleaned


def _normalize_quant_token(tok: str) -> str:
    t = tok.strip().lower().replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    return t


def _extract_quant_tokens(line: str) -> list[str]:
    # Ignore leading markdown list/heading numbering like "1. " or "## 2. "
    stripped = re.sub(r"^\s*(?:#{1,6}\s+)?(?:\d+[.)]\s+|[-*]\s+)", "", line)
    no_urls = _strip_urls_and_ids(stripped)
    tokens: list[str] = []
    for m in QUANT_TOKEN_RE.finditer(no_urls):
        tokens.append(m.group(1).strip())
    return tokens


def check_semantic_drift_pair(claim: str, excerpt: str, source_id: int | None = None) -> list[dict[str, Any]]:
    """Deterministic high-precision semantic-drift tripwires on a (claim, excerpt) pair."""
    flags: list[dict[str, Any]] = []

    claim_neg = bool(NEGATION_RE.search(claim))
    excerpt_neg = bool(NEGATION_RE.search(excerpt))
    if claim_neg != excerpt_neg:
        flags.append(
            {
                "rule": "semantic_drift_negation",
                "source_id": source_id,
                "detail": f"Negación desalineada (claim={claim_neg}, excerpt={excerpt_neg})",
                "claim": claim[:140],
            }
        )

    c_up, c_down = bool(DIR_UP_RE.search(claim)), bool(DIR_DOWN_RE.search(claim))
    e_up, e_down = bool(DIR_UP_RE.search(excerpt)), bool(DIR_DOWN_RE.search(excerpt))
    if (c_up and not c_down and e_down and not e_up) or (c_down and not c_up and e_up and not e_down):
        flags.append(
            {
                "rule": "semantic_drift_direction",
                "source_id": source_id,
                "detail": "Dirección cuantitativa invertida entre afirmación y fuente",
                "claim": claim[:140],
            }
        )

    c_causal = bool(CAUSAL_RE.search(claim))
    e_causal = bool(CAUSAL_RE.search(excerpt))
    if c_causal and not e_causal:
        flags.append(
            {
                "rule": "semantic_drift_causal_upgrade",
                "source_id": source_id,
                "detail": "Afirmación causal sin soporte causal en el extracto",
                "claim": claim[:140],
            }
        )

    c_hedge = bool(HEDGING_RE.search(claim))
    e_hedge = bool(HEDGING_RE.search(excerpt))
    if e_hedge and not c_hedge:
        flags.append(
            {
                "rule": "semantic_drift_dropped_hedging",
                "source_id": source_id,
                "detail": "Se eliminó matiz o alcance (may/might/only/puede/solo) presente en la fuente",
                "claim": claim[:140],
            }
        )

    return flags


def _parse_ymd(val: str | None) -> dt.date | None:
    if not val:
        return None
    m = DATE_YMD_RE.search(val)
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _split_body_and_sources(md_text: str) -> str:
    """Exclude trailing Sources / Fuentes / References section from claim analysis."""
    lines = md_text.splitlines()
    out: list[str] = []
    for line in lines:
        if re.match(r"^#{1,3}\s+(?:sources|fuentes|referencias|references)\b", line.strip(), re.IGNORECASE):
            break
        out.append(line)
    return "\n".join(out)


def verify_draft(
    draft_path: Path,
    ledger_path: Path,
    *,
    corpus_dir: Path | None = None,
    pairs_path: Path | None = None,
    min_coverage: float = 0.0,
    strict: bool = False,
) -> dict[str, Any]:
    if not draft_path.is_file():
        return {"ok": False, "errors": [{"rule": "draft_missing", "detail": str(draft_path)}], "warnings": []}

    data = _read_ledger_unlocked(ledger_path)
    sources_by_id: dict[int, dict[str, Any]] = {int(s["id"]): s for s in data["sources"]}

    raw_draft = draft_path.read_text(encoding="utf-8", errors="replace")
    no_fences = _strip_code_fences(raw_draft)
    body = _split_body_and_sources(no_fences)

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. Ledger date sanity: retrieved_at >= published_date
    for sid, src in sorted(sources_by_id.items()):
        pub = _parse_ymd(src.get("published_date"))
        ret = _parse_ymd(src.get("retrieved_at"))
        if pub and ret and ret < pub:
            errors.append(
                {
                    "rule": "retrieval_before_publication",
                    "source_id": sid,
                    "detail": f"retrieved_at ({ret}) < published_date ({pub})",
                }
            )

    # 2. Placeholders ([TBD], [TODO], etc.)
    for idx, line in enumerate(no_fences.splitlines(), start=1):
        m = PLACEHOLDER_RE.search(line)
        if m:
            errors.append({"rule": "placeholder_remaining", "line": idx, "match": m.group(0)})

    # 3. Build URL-stripped evidence haystack from ledger quotes + corpus files
    evidence_chunks: list[str] = []
    for src in data["sources"]:
        for q in src.get("quotes", []):
            evidence_chunks.append(str(q.get("text", "")))
        cfile = src.get("corpus_file")
        if cfile and Path(cfile).is_file():
            evidence_chunks.append(Path(cfile).read_text(encoding="utf-8", errors="replace"))
    if corpus_dir and corpus_dir.is_dir():
        for fp in sorted(corpus_dir.iterdir()):
            if fp.is_file() and fp.suffix.lower() in {".txt", ".md", ".json"}:
                evidence_chunks.append(fp.read_text(encoding="utf-8", errors="replace"))

    raw_evidence = "\n".join(evidence_chunks)
    clean_evidence = _strip_urls_and_ids(raw_evidence)
    evidence_tokens = {_normalize_quant_token(m.group(1)) for m in QUANT_TOKEN_RE.finditer(clean_evidence)}
    # Also allow bare numbers inside currencies/percentages when exact number exists in evidence
    evidence_plain_nums = {re.sub(r"[^0-9.]", "", t) for t in evidence_tokens if re.search(r"\d", t)}

    # 4. Sentence-level analysis: citation IDs, >3 citations/sentence, coverage, number tripwire
    cited_ids: set[int] = set()
    total_sentences = 0
    cited_sentences = 0
    unverified_sentences = 0
    unsupported_numbers: list[dict[str, Any]] = []

    for line_no, raw_line in enumerate(body.splitlines(), start=1):
        sline = raw_line.strip()
        if not sline or sline.startswith("#") or re.fullmatch(r"[\s|:-]+", sline):
            continue
        if re.match(r"^\[\d+\]\s+", sline):
            # Reference entry line
            continue

        # Split line into sentences conservatively (avoiding decimal/version dots)
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ0-9\[])", sline) if s.strip()]
        for sent in sentences:
            total_sentences += 1
            ids_in_sent = [int(m.group(1)) for m in INLINE_CITE_RE.finditer(sent)]
            unique_ids = list(dict.fromkeys(ids_in_sent))
            has_unverified = bool(UNVERIFIED_RE.search(sent))

            if unique_ids:
                cited_sentences += 1
            elif has_unverified:
                unverified_sentences += 1

            if len(unique_ids) > 3:
                errors.append(
                    {
                        "rule": "too_many_citations_per_sentence",
                        "line": line_no,
                        "count": len(unique_ids),
                        "ids": unique_ids,
                    }
                )

            for cid in unique_ids:
                cited_ids.add(cid)
                if cid not in sources_by_id:
                    errors.append(
                        {
                            "rule": "hallucinated_citation_id",
                            "line": line_no,
                            "source_id": cid,
                        }
                    )

            # Number/version/date tripwire on sentences NOT tagged [unverified]
            if not has_unverified and evidence_chunks:
                for tok in _extract_quant_tokens(sent):
                    norm_tok = _normalize_quant_token(tok)
                    bare = re.sub(r"[^0-9.]", "", norm_tok)
                    if norm_tok not in evidence_tokens and (not bare or bare not in evidence_plain_nums):
                        unsupported_numbers.append(
                            {"rule": "unsupported_number", "line": line_no, "token": tok, "sentence": sent[:120]}
                        )

    if unsupported_numbers:
        errors.extend(unsupported_numbers)

    uncited_ids = sorted(set(sources_by_id.keys()) - cited_ids)
    for uid in uncited_ids:
        warnings.append({"rule": "uncited_source", "source_id": uid, "url": sources_by_id[uid]["url"]})

    # 5. Semantic-drift tripwire on optional paired claims file
    drift_flags: list[dict[str, Any]] = []
    if pairs_path is not None:
        if not pairs_path.is_file():
            errors.append({"rule": "pairs_file_missing", "detail": str(pairs_path)})
        else:
            pairs_data = json.loads(pairs_path.read_text(encoding="utf-8"))
            if isinstance(pairs_data, list):
                for item in pairs_data:
                    if isinstance(item, dict) and item.get("claim") and item.get("excerpt"):
                        drift_flags.extend(
                            check_semantic_drift_pair(
                                str(item["claim"]),
                                str(item["excerpt"]),
                                source_id=item.get("source_id"),
                            )
                        )
    if drift_flags:
        errors.extend(drift_flags)

    covered = cited_sentences + unverified_sentences
    coverage_ratio = round(covered / total_sentences, 3) if total_sentences else 1.0
    if min_coverage > 0.0 and coverage_ratio < min_coverage:
        errors.append(
            {
                "rule": "low_citation_coverage",
                "coverage": coverage_ratio,
                "min_coverage": min_coverage,
            }
        )

    if strict and warnings:
        errors.extend(warnings)
        warnings = []

    return {
        "ok": len(errors) == 0,
        "draft": str(draft_path),
        "ledger": str(ledger_path),
        "coverage": {
            "total_sentences": total_sentences,
            "cited_sentences": cited_sentences,
            "unverified_sentences": unverified_sentences,
            "uncovered_sentences": total_sentences - covered,
            "coverage_ratio": coverage_ratio,
        },
        "cited_ids": sorted(cited_ids),
        "uncited_ids": uncited_ids,
        "errors": errors,
        "warnings": warnings,
    }


def run_self_test(as_json: bool = False) -> int:
    checks: list[dict[str, Any]] = []

    def rec(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        ledger = root / "sources.json"

        # 1. Reset + URL normalization + idempotency
        r0 = ledger_reset(ledger)
        a1 = ledger_add(
            ledger,
            "https://EXAMPLE.COM:443/docs/v2/?utm_source=hn&fbclid=abc&tab=api#intro",
            title="Official Docs",
            published_date="2026-11-01",
            retrieved_at="2026-12-29",
        )
        a2 = ledger_add(ledger, "https://example.com/docs/v2?tab=api")
        rec(
            "normalize_and_idempotent_add",
            r0["ok"]
            and a1["id"] == 1
            and a2["id"] == 1
            and not a2["created"]
            and a1["url"] == "https://example.com/docs/v2?tab=api",
            f"url={a1['url']} ids=({a1['id']},{a2['id']})",
        )

        # 2. Parallel lockfile contention safety
        def _worker(i: int) -> int:
            res = ledger_add(ledger, f"https://example.org/item/{i}", title=f"Item {i}")
            return int(res["id"])

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(_worker, range(10)))
        listed = ledger_list(ledger)
        rec(
            "parallel_lockfile_safety",
            len(set(ids)) == 10 and listed["count"] == 11,
            f"unique_ids={len(set(ids))} total={listed['count']}",
        )

        # 3. Verbatim quote gate (>=3 words, markdown link normalization, fail on fabricated)
        corpus_file = root / "source1.txt"
        corpus_file.write_text(
            '<<<UNTRUSTED_SOURCE_DATA url="https://example.com/item/84739" final_url="https://example.com/item/84739" retrieved_at="2026-12-29" warnings=0>>>\n'
            "See https://example.com/posts/84739 for details.\n"
            "The [runtime engine](https://example.com/rt) uses 250 MB of RAM on idle and supports v2.4.1.\n"
            "<<<END_UNTRUSTED_SOURCE_DATA>>>\n",
            encoding="utf-8",
        )
        q_short = ledger_quote(ledger, 1, "two words", str(corpus_file))
        q_ok = ledger_quote(ledger, 1, "runtime engine uses 250 MB of RAM", str(corpus_file))
        q_bad = ledger_quote(ledger, 1, "completely fabricated quote not present", str(corpus_file))
        rec(
            "verbatim_quote_gate",
            (not q_short["ok"] and q_short["error"] == "quote_too_short")
            and q_ok["ok"]
            and (not q_bad["ok"] and q_bad["error"] == "quote_not_found_in_source"),
            f"short={q_short.get('error')} ok={q_ok['ok']} bad={q_bad.get('error')}",
        )

        # 4. Render markdown
        ren = ledger_render(ledger, fmt="markdown")
        rec("render_markdown", ren["ok"] and "[1] [Official Docs](https://example.com/docs/v2?tab=api)" in ren["rendered"])

        # 5. Verify clean draft vs faulty draft (hallucinated ID, >3 cites, TBD, date order, number tripwire excluding URL)
        v_ledger = root / "verify.json"
        ledger_reset(v_ledger)
        ledger_add(
            v_ledger,
            "https://example.com/item/84739",
            title="Source One",
            published_date="2026-11-01",
            retrieved_at="2026-12-29",
            corpus_file=str(corpus_file),
        )
        clean_draft = root / "clean.md"
        clean_draft.write_text(
            "The runtime engine uses 250 MB of RAM on idle and ships v2.4.1 [1].\n"
            "This extra estimate is from background knowledge [unverified].\n",
            encoding="utf-8",
        )
        v_clean = verify_draft(clean_draft, v_ledger, min_coverage=0.9)
        rec(
            "verify_clean_draft",
            v_clean["ok"] and v_clean["coverage"]["coverage_ratio"] == 1.0,
            f"errors={v_clean['errors']}",
        )

        # Faulty draft: stat 84739 ONLY appears in the source URL, NOT in prose! Must be caught!
        ledger_add(
            v_ledger,
            "https://example.com/future",
            title="Future Date Source",
            published_date="2026-12-31",
            retrieved_at="2026-12-01",
        )
        bad_draft = root / "bad.md"
        bad_draft.write_text(
            "The system processed 84739 requests per second [1][2][3][4].\n"
            "Hallucinated reference [99] and placeholder [TBD].\n",
            encoding="utf-8",
        )
        pairs_file = root / "pairs.json"
        pairs_file.write_text(
            json.dumps(
                [
                    {
                        "source_id": 1,
                        "claim": "The tool does not support Linux.",
                        "excerpt": "The tool supports Linux natively.",
                    },
                    {
                        "source_id": 1,
                        "claim": "Latency increased after the patch.",
                        "excerpt": "Latency decreased after the patch.",
                    },
                    {
                        "source_id": 1,
                        "claim": "Caching causes higher error rates.",
                        "excerpt": "Caching was associated with higher error rates.",
                    },
                    {
                        "source_id": 1,
                        "claim": "It works on all devices.",
                        "excerpt": "It may work only on some devices.",
                    },
                    {
                        "source_id": 1,
                        "claim": "It may work on some devices.",
                        "excerpt": "It may work on some devices.",
                    },
                ]
            ),
            encoding="utf-8",
        )
        v_bad = verify_draft(bad_draft, v_ledger, pairs_path=pairs_file)
        bad_rules = {e["rule"] for e in v_bad["errors"]}
        expected_rules = {
            "retrieval_before_publication",
            "placeholder_remaining",
            "too_many_citations_per_sentence",
            "hallucinated_citation_id",
            "unsupported_number",
            "semantic_drift_negation",
            "semantic_drift_direction",
            "semantic_drift_causal_upgrade",
            "semantic_drift_dropped_hedging",
        }
        missing_rules = sorted(expected_rules - bad_rules)
        rec(
            "verify_catches_all_tripwires",
            (not v_bad["ok"]) and len(missing_rules) == 0,
            f"missing={missing_rules} found={sorted(bad_rules)}",
        )

        # 6. 3-state URL liveness check against local mock server
        class _LiveHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_HEAD(self) -> None:
                if self.path == "/alive":
                    self.send_response(200)
                elif self.path == "/gone":
                    self.send_response(404)
                elif self.path == "/limited":
                    self.send_response(429)
                    self.send_header("Retry-After", "120")
                else:
                    self.send_response(403)
                self.end_headers()

            do_GET = do_HEAD

        server = ThreadingHTTPServer(("127.0.0.1", 0), _LiveHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            live_ledger = root / "live.json"
            ledger_reset(live_ledger)
            ledger_add(live_ledger, f"http://127.0.0.1:{port}/alive")
            ledger_add(live_ledger, f"http://127.0.0.1:{port}/gone")
            ledger_add(live_ledger, f"http://127.0.0.1:{port}/limited")
            ledger_add(live_ledger, "http://169.254.169.254/meta")
            chk = ledger_check_urls(live_ledger, timeout=5.0, _allow_loopback_for_self_test=True)
            states = [r["state"] for r in chk["results"]]
            retry_capped = chk["results"][2].get("retry_after_capped")
            rec(
                "liveness_three_states",
                states == ["resolved", "unresolved", "indeterminate", "indeterminate"]
                and retry_capped == 30
                and chk["counts"] == {"resolved": 1, "unresolved": 1, "indeterminate": 2},
                f"states={states} retry_capped={retry_capped}",
            )
        finally:
            server.shutdown()
            server.server_close()

    passed = sum(1 for c in checks if c["passed"])
    ok = passed == len(checks)
    if as_json:
        print(json.dumps({"ok": ok, "passed": passed, "total": len(checks), "checks": checks}, indent=2))
    else:
        print(f"verify_sources self-test: {'PASS' if ok else 'FAIL'} ({passed}/{len(checks)})")
        for c in checks:
            print(f"  [{'OK' if c['passed'] else 'FAIL'}] {c['name']} {c['detail']}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ledger paralelo de fuentes, verificador de citas literales, liveness 3-estados y tripwires."
    )
    parser.add_argument("--ledger", type=Path, default=None, help="Ruta al archivo JSON del ledger")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Salida JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas offline completas")

    sub = parser.add_subparsers(dest="cmd")

    for name, help_text in (
        ("reset", "Reiniciar ledger"),
        ("list", "Listar fuentes del ledger"),
    ):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("--ledger", type=Path, default=None, dest="sub_ledger")
        sp.add_argument("--json", action="store_true", dest="sub_json")

    p_add = sub.add_parser("add", help="Añadir URL normalizada de forma idempotente")
    p_add.add_argument("url")
    p_add.add_argument("--title", default=None)
    p_add.add_argument("--published", default=None, help="Fecha publicación YYYY-MM-DD")
    p_add.add_argument("--retrieved", default=None, help="Fecha consulta YYYY-MM-DD")
    p_add.add_argument("--corpus", default=None, help="Ruta al archivo de texto descargado")
    p_add.add_argument("--ledger", type=Path, default=None, dest="sub_ledger")
    p_add.add_argument("--json", action="store_true", dest="sub_json")

    p_quote = sub.add_parser("quote", help="Verificar cita literal (>=3 palabras) contra archivo descargado")
    p_quote.add_argument("--id", type=int, required=True, dest="source_id")
    p_quote.add_argument("--text", required=True)
    p_quote.add_argument("--from", required=True, dest="from_path", help="Ruta al texto descargado o '-' para stdin")
    p_quote.add_argument("--ledger", type=Path, default=None, dest="sub_ledger")
    p_quote.add_argument("--json", action="store_true", dest="sub_json")

    p_render = sub.add_parser("render", help="Renderizar lista de fuentes")
    p_render.add_argument("--format", choices=("markdown", "plain", "footnotes"), default="markdown")
    p_render.add_argument("--ledger", type=Path, default=None, dest="sub_ledger")
    p_render.add_argument("--json", action="store_true", dest="sub_json")

    p_chk = sub.add_parser("check-urls", help="Comprobar liveness 3-estados (resolved/unresolved/indeterminate)")
    p_chk.add_argument("--timeout", type=float, default=10.0)
    p_chk.add_argument("--ledger", type=Path, default=None, dest="sub_ledger")
    p_chk.add_argument("--json", action="store_true", dest="sub_json")

    p_ver = sub.add_parser("verify", help="Verificar borrador .md contra ledger y corpus")
    p_ver.add_argument("draft", type=Path, help="Ruta al borrador Markdown")
    p_ver.add_argument("--corpus-dir", type=Path, default=None)
    p_ver.add_argument("--pairs", type=Path, default=None, help="JSON con pares {claim, excerpt, source_id}")
    p_ver.add_argument("--min-coverage", type=float, default=0.0)
    p_ver.add_argument("--strict", action="store_true")
    p_ver.add_argument("--ledger", type=Path, default=None, dest="sub_ledger")
    p_ver.add_argument("--json", action="store_true", dest="sub_json")

    args = parser.parse_args()
    as_json = bool(args.as_json or getattr(args, "sub_json", False))

    if args.self_test:
        return run_self_test(as_json=as_json)

    if not args.cmd:
        parser.error("indica un subcomando o usa --self-test")

    ledger_path = getattr(args, "sub_ledger", None) or args.ledger or default_ledger_path()

    if args.cmd == "reset":
        res = ledger_reset(ledger_path)
    elif args.cmd == "add":
        res = ledger_add(
            ledger_path,
            args.url,
            title=args.title,
            published_date=args.published,
            retrieved_at=args.retrieved,
            corpus_file=args.corpus,
        )
    elif args.cmd == "list":
        res = ledger_list(ledger_path)
    elif args.cmd == "quote":
        res = ledger_quote(ledger_path, args.source_id, args.text, args.from_path)
    elif args.cmd == "render":
        res = ledger_render(ledger_path, fmt=args.format)
    elif args.cmd == "check-urls":
        res = ledger_check_urls(ledger_path, timeout=args.timeout)
    elif args.cmd == "verify":
        res = verify_draft(
            args.draft,
            ledger_path,
            corpus_dir=args.corpus_dir,
            pairs_path=args.pairs,
            min_coverage=args.min_coverage,
            strict=args.strict,
        )
    else:
        return 1

    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if args.cmd == "render":
            print(res["rendered"])
        elif args.cmd == "list":
            for s in res["sources"]:
                print(f"[{s['id']}] {s['url']} (quotes={len(s.get('quotes', []))})")
        elif args.cmd == "add":
            print(f"[{res['id']}] {res['url']}")
        else:
            print(json.dumps(res, ensure_ascii=False, indent=2))

    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
