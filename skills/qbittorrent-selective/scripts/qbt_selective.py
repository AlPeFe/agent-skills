#!/usr/bin/env python3
"""Generic CLI for selective single-file downloads via qBittorrent WebUI API v2
and optional post-download catalog check/rescan against a local kivotos server.

Zero external dependencies (Python 3 standard library only).
Supports both qBittorrent WebUI API v4 (paused/resume) and v5 (stopped/start).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.cookiejar
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any


LANG_PATTERNS: dict[str, list[str]] = {
    "es": [r"\b(spain|spanish|español|espanol|esp|es)\b", r"\([^)]*\bes\b[^)]*\)"],
    "en": [r"\b(english|eng|usa|europe|world|en)\b", r"\([^)]*\ben\b[^)]*\)"],
    "jp": [r"\b(japan|japanese|jpn|ja|ntsc-j)\b", r"\([^)]*\bja\b[^)]*\)"],
    "ja": [r"\b(japan|japanese|jpn|ja|ntsc-j)\b", r"\([^)]*\bja\b[^)]*\)"],
    "fr": [r"\b(france|french|fra|fr)\b", r"\([^)]*\bfr\b[^)]*\)"],
    "de": [r"\b(germany|german|deu|de)\b", r"\([^)]*\bde\b[^)]*\)"],
    "it": [r"\b(italy|italian|ita|it)\b", r"\([^)]*\bit\b[^)]*\)"],
    "pt": [r"\b(portugal|brazil|portuguese|pt-br|pt)\b", r"\([^)]*\bpt\b[^)]*\)"],
}


def fmt_size(num: int) -> str:
    val = float(num)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} PiB"


def parse_magnet_hash(magnet: str) -> str | None:
    parsed = urllib.parse.urlparse(magnet)
    if parsed.scheme != "magnet":
        return None
    params = urllib.parse.parse_qs(parsed.query)
    for xt in params.get("xt", []):
        m = re.match(r"^urn:btih:([A-Za-z0-9]+)$", xt, re.I)
        if not m:
            continue
        raw = m.group(1)
        if len(raw) == 40 and re.fullmatch(r"[0-9a-fA-F]{40}", raw):
            return raw.lower()
        if len(raw) == 32:
            try:
                return base64.b32decode(raw.upper()).hex()
            except Exception:
                return None
    return None


def _bdecode_next(data: bytes, idx: int) -> tuple[Any, int, int, int]:
    """Minimal bencode decoder returning (value, next_idx, start_idx, end_idx)."""
    start = idx
    c = data[idx : idx + 1]
    if c == b"i":
        end = data.index(b"e", idx + 1)
        return int(data[idx + 1 : end]), end + 1, start, end + 1
    if c == b"l":
        idx += 1
        out = []
        while data[idx : idx + 1] != b"e":
            v, idx, _, _ = _bdecode_next(data, idx)
            out.append(v)
        return out, idx + 1, start, idx + 1
    if c == b"d":
        idx += 1
        out: dict[bytes, tuple[Any, int, int]] = {}
        while data[idx : idx + 1] != b"e":
            k, idx, _, _ = _bdecode_next(data, idx)
            v, idx, vs, ve = _bdecode_next(data, idx)
            out[k] = (v, vs, ve)
        return out, idx + 1, start, idx + 1
    colon = data.index(b":", idx)
    length = int(data[idx:colon])
    s = colon + 1
    e = s + length
    return data[s:e], e, start, e


def torrent_file_infohash(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
        top, _, _, _ = _bdecode_next(raw, 0)
        if isinstance(top, dict) and b"info" in top:
            _, info_start, info_end = top[b"info"]
            return hashlib.sha1(raw[info_start:info_end]).hexdigest()
    except Exception:
        return None
    return None


class QbtClient:
    def __init__(self, base_url: str, username: str = "", password: str = "", timeout: int = 20):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.webapi_version: tuple[int, ...] = (2, 0, 0)

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {
            "Referer": self.base_url + "/",
            "Origin": self.base_url,
            "User-Agent": "qbt-selective/1.0",
        }
        if extra:
            h.update(extra)
        return h

    def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        raw_body: bytes | None = None,
        content_type: str | None = None,
    ) -> tuple[int, bytes]:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        body = raw_body
        headers = self._headers()
        if data is not None:
            body = urllib.parse.urlencode(data).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif content_type:
            headers["Content-Type"] = content_type

        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=self.timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def login(self) -> None:
        if self.username or self.password:
            status, body = self.request(
                "POST",
                "/api/v2/auth/login",
                data={"username": self.username, "password": self.password},
            )
            text = body.decode("utf-8", errors="replace").strip()
            # qBittorrent 4.x responde 200 "Ok."; 5.x responde 204 sin cuerpo al login correcto
            if not ((status == 200 and text == "Ok.") or status == 204):
                raise RuntimeError(f"qBittorrent login failed (HTTP {status}): {text}")

        status, body = self.request("GET", "/api/v2/app/webapiVersion")
        if status == 403:
            raise RuntimeError(
                "qBittorrent requires authentication (HTTP 403). Provide --user / --pass-file or QBT_USER / QBT_PASS."
            )
        if status != 200:
            raise RuntimeError(f"qBittorrent unreachable at {self.base_url} (HTTP {status})")
        ver_str = body.decode("utf-8", errors="replace").strip()
        try:
            self.webapi_version = tuple(int(p) for p in ver_str.split(".")[:3])
        except ValueError:
            self.webapi_version = (2, 0, 0)

    @property
    def is_v5_api(self) -> bool:
        return self.webapi_version >= (2, 11, 0)

    def app_version(self) -> str:
        _, body = self.request("GET", "/api/v2/app/version")
        return body.decode("utf-8", errors="replace").strip()

    def list_torrents(
        self,
        hashes: str | None = None,
        state_filter: str | None = None,
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if hashes:
            params["hashes"] = hashes
        if state_filter and state_filter != "all":
            params["filter"] = state_filter
        if category:
            params["category"] = category
        status, body = self.request("GET", "/api/v2/torrents/info", params=params)
        if status != 200:
            raise RuntimeError(f"torrents/info failed (HTTP {status})")
        return json.loads(body.decode("utf-8"))

    def torrent_files(self, infohash: str) -> list[dict[str, Any]]:
        status, body = self.request("GET", "/api/v2/torrents/files", params={"hash": infohash})
        if status != 200:
            raise RuntimeError(f"torrents/files failed (HTTP {status}): {body.decode('utf-8', errors='replace')}")
        return json.loads(body.decode("utf-8"))

    def _build_multipart(
        self, fields: dict[str, str], file_field: tuple[str, str, bytes] | None = None
    ) -> tuple[bytes, str]:
        boundary = f"----qbtSelective{uuid.uuid4().hex}"
        parts: list[bytes] = []
        for k, v in fields.items():
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
            )
        if file_field is not None:
            fname_key, filename, content = file_field
            ctype = mimetypes.guess_type(filename)[0] or "application/x-bittorrent"
            header = (
                f"--{boundary}\r\n"
                f"Content-Disposition: form-data; name=\"{fname_key}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n"
            ).encode("utf-8")
            parts.append(header + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        return b"".join(parts), f"multipart/form-data; boundary={boundary}"

    def add_paused(
        self,
        source: str,
        category: str = "",
        savepath: str = "",
    ) -> str | None:
        fields: dict[str, str] = {
            "paused": "true",
            "stopped": "true",
            "autoTMM": "false" if savepath else "true",
        }
        if category:
            fields["category"] = category
        if savepath:
            fields["savepath"] = savepath

        expected_hash: str | None = None
        file_field = None
        p = Path(source)
        if p.is_file():
            expected_hash = torrent_file_infohash(p)
            file_field = ("torrents", p.name, p.read_bytes())
        else:
            expected_hash = parse_magnet_hash(source)
            fields["urls"] = source

        before = {t["hash"] for t in self.list_torrents()} if not expected_hash else set()
        raw_body, ctype = self._build_multipart(fields, file_field=file_field)
        status, body = self.request("POST", "/api/v2/torrents/add", raw_body=raw_body, content_type=ctype)
        text = body.decode("utf-8", errors="replace").strip()
        if status not in (200, 202):
            raise RuntimeError(f"torrents/add failed (HTTP {status}): {text}")
        if text and text != "Ok.":
            # qBittorrent 5.x devuelve JSON (HTTP 202): {"added_torrent_ids":[...], "pending_count":N, ...}
            try:
                info = json.loads(text)
            except ValueError:
                raise RuntimeError(f"torrents/add failed (HTTP {status}): {text}")
            ids = info.get("added_torrent_ids") or []
            accepted = ids or info.get("success_count", 0) or info.get("pending_count", 0)
            if not accepted:
                raise RuntimeError(f"torrents/add failed (HTTP {status}): {text}")
            if ids and len(ids) == 1:
                return str(ids[0]).lower()

        if expected_hash:
            return expected_hash
        # Fallback: find newly added hash (URL/magnet se procesan en segundo plano)
        for _ in range(60):
            time.sleep(0.5)
            after = self.list_torrents()
            new_ones = [t["hash"] for t in after if t["hash"] not in before]
            if new_ones:
                return new_ones[0]
        return None

    def set_file_prio(self, infohash: str, indices: list[int], priority: int) -> None:
        if not indices:
            return
        # Chunk to keep POST body compact on massive multi-thousand-file torrents
        chunk_size = 500
        for i in range(0, len(indices), chunk_size):
            chunk = "|".join(str(x) for x in indices[i : i + chunk_size])
            status, body = self.request(
                "POST",
                "/api/v2/torrents/filePrio",
                data={"hash": infohash, "id": chunk, "priority": str(priority)},
            )
            if status != 200:
                raise RuntimeError(f"filePrio failed (HTTP {status}): {body.decode('utf-8', errors='replace')}")

    def start(self, infohash: str) -> None:
        endpoints = ["/api/v2/torrents/start", "/api/v2/torrents/resume"] if self.is_v5_api else ["/api/v2/torrents/resume", "/api/v2/torrents/start"]
        for ep in endpoints:
            status, body = self.request("POST", ep, data={"hashes": infohash})
            if status == 200:
                return
            if status != 404:
                raise RuntimeError(f"{ep} failed (HTTP {status}): {body.decode('utf-8', errors='replace')}")
        raise RuntimeError("Could not start/resume torrent on qBittorrent API")

    def stop(self, infohash: str) -> None:
        endpoints = ["/api/v2/torrents/stop", "/api/v2/torrents/pause"] if self.is_v5_api else ["/api/v2/torrents/pause", "/api/v2/torrents/stop"]
        for ep in endpoints:
            status, body = self.request("POST", ep, data={"hashes": infohash})
            if status == 200:
                return
            if status != 404:
                raise RuntimeError(f"{ep} failed (HTTP {status}): {body.decode('utf-8', errors='replace')}")
        raise RuntimeError("Could not stop/pause torrent on qBittorrent API")


def resolve_password(args: argparse.Namespace) -> str:
    if getattr(args, "pass_file", None):
        return Path(args.pass_file).read_text(encoding="utf-8").strip()
    return os.environ.get("QBT_PASS", "")


def make_client(args: argparse.Namespace) -> QbtClient:
    url = args.url or os.environ.get("QBT_URL", "")
    if not url:
        raise RuntimeError("Missing qBittorrent URL. Pass --url or set QBT_URL.")
    user = args.user if args.user is not None else os.environ.get("QBT_USER", "")
    pw = resolve_password(args)
    client = QbtClient(url, username=user, password=pw)
    client.login()
    return client


def match_files(
    files: list[dict[str, Any]],
    query: str | None = None,
    lang: str | None = None,
    exts: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Filter torrent files by query keywords, optional extension, and optional language.
    Preserves each file's original torrent index before filtering.
    Returns (exact_matches, language_fallback_matches).
    """
    tokens = [t.lower() for t in re.split(r"\s+", (query or "").strip()) if t]
    ext_set = {e.lower() if e.startswith(".") else "." + e.lower() for e in (exts or []) if e}

    base_matches: list[dict[str, Any]] = []
    for orig_idx, f in enumerate(files):
        name = f.get("name", "")
        low = name.lower()
        if tokens and not all(tok in low for tok in tokens):
            continue
        if ext_set and Path(name).suffix.lower() not in ext_set:
            continue
        row = f if "index" in f else {**f, "index": orig_idx}
        base_matches.append(row)

    if not lang:
        return base_matches, []

    lang_key = lang.lower().strip()
    patterns = LANG_PATTERNS.get(lang_key, [re.escape(lang_key)])
    compiled = [re.compile(p, re.I) for p in patterns]
    lang_hits = [f for f in base_matches if any(rx.search(f.get("name", "")) for rx in compiled)]
    if lang_hits:
        return lang_hits, [f for f in base_matches if f not in lang_hits]
    return [], base_matches


def emit(data: Any, as_json: bool, text_fallback: str) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(text_fallback)


def cmd_ping(args: argparse.Namespace) -> None:
    c = make_client(args)
    app_ver = c.app_version()
    torrents = c.list_torrents()
    payload = {
        "ok": True,
        "url": c.base_url,
        "app_version": app_ver,
        "webapi_version": ".".join(str(x) for x in c.webapi_version),
        "api_flavor": "v5" if c.is_v5_api else "v4",
        "torrent_count": len(torrents),
    }
    emit(
        payload,
        args.json,
        f"OK: {c.base_url} | qBittorrent {app_ver} (WebAPI {payload['webapi_version']}, {payload['api_flavor']}) | torrents={len(torrents)}",
    )


def cmd_list(args: argparse.Namespace) -> None:
    c = make_client(args)
    items = c.list_torrents(state_filter=args.state, category=args.category)
    if args.filter:
        q = args.filter.lower()
        items = [t for t in items if q in t.get("name", "").lower()]
    summary = [
        {
            "hash": t["hash"],
            "name": t["name"],
            "state": t["state"],
            "progress_pct": round(t.get("progress", 0.0) * 100, 1),
            "size": t.get("size", 0),
            "size_human": fmt_size(t.get("size", 0)),
            "category": t.get("category", ""),
            "save_path": t.get("save_path", ""),
        }
        for t in items
    ]
    lines = [
        f"{x['hash'][:10]}  {x['progress_pct']:5.1f}%  {x['size_human']:>10s}  [{x['state']}]  {x['name']}"
        for x in summary
    ] or ["(no torrents matched)"]
    emit(summary, args.json, "\n".join(lines))


def cmd_add_paused(args: argparse.Namespace) -> None:
    c = make_client(args)
    h = c.add_paused(args.source, category=args.category or "", savepath=args.savepath or "")
    files: list[dict[str, Any]] = []
    if h:
        # Wait briefly for qBittorrent to register the torrent
        for _ in range(10):
            try:
                files = c.torrent_files(h)
                if files:
                    break
            except RuntimeError:
                pass
            time.sleep(0.5)
    payload = {
        "ok": True,
        "hash": h,
        "file_count": len(files),
        "metadata_ready": len(files) > 0,
        "note": (
            "Torrent added in paused/stopped state."
            if files
            else "Torrent added paused; magnet metadata not fetched yet (use a .torrent file/URL to inspect files before starting)."
        ),
    }
    emit(
        payload,
        args.json,
        f"Added paused: hash={h} | files={len(files)} | metadata_ready={payload['metadata_ready']}",
    )


def cmd_files(args: argparse.Namespace) -> None:
    c = make_client(args)
    raw_files = c.torrent_files(args.hash)
    files = [
        (f if "index" in f else {**f, "index": orig_idx})
        for orig_idx, f in enumerate(raw_files)
    ]
    exts = [e.strip() for e in args.ext.split(",")] if args.ext else None
    exact, alternatives = match_files(files, query=args.match, lang=args.lang, exts=exts)

    def slim(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "index": r["index"],
                "name": r.get("name", ""),
                "size": r.get("size", 0),
                "size_human": fmt_size(r.get("size", 0)),
                "priority": r.get("priority", 0),
                "progress_pct": round(r.get("progress", 0.0) * 100, 1),
            }
            for r in rows
        ]

    shown_exact = slim(exact[: args.limit])
    shown_alt = slim(alternatives[: args.limit])
    payload = {
        "hash": args.hash,
        "total_files": len(files),
        "matched_count": len(exact),
        "matches": shown_exact,
        "alternatives_count": len(alternatives),
        "alternatives": shown_alt,
    }
    lines = [f"Torrent {args.hash} ({len(files)} total files, {len(exact)} matched):"]
    for f in shown_exact:
        lines.append(f"  [{f['index']:>4d}] prio={f['priority']} {f['size_human']:>10s}  {f['name']}")
    if not shown_exact and shown_alt:
        lines.append(f"No exact match for lang='{args.lang}'. Alternatives ({len(alternatives)}):")
        for f in shown_alt:
            lines.append(f"  [{f['index']:>4d}] prio={f['priority']} {f['size_human']:>10s}  {f['name']}")
    emit(payload, args.json, "\n".join(lines))


def cmd_select(args: argparse.Namespace) -> None:
    c = make_client(args)
    files = c.torrent_files(args.hash)
    if not files:
        raise RuntimeError(f"No files found for torrent {args.hash} (metadata may not be ready).")

    all_indices = [f.get("index", i) for i, f in enumerate(files)]
    wanted = sorted({int(x.strip()) for x in args.indices.split(",") if x.strip()})
    valid_set = set(all_indices)
    missing = [i for i in wanted if i not in valid_set]
    if missing:
        raise RuntimeError(f"Invalid file index(es): {missing}")

    wanted_set = set(wanted)
    unwanted = [i for i in all_indices if i not in wanted_set]

    # Stop first to ensure nothing unwanted is downloaded while re-prioritizing
    c.stop(args.hash)
    if unwanted:
        c.set_file_prio(args.hash, unwanted, 0)
    c.set_file_prio(args.hash, wanted, args.priority)
    if args.start:
        c.start(args.hash)

    chosen = [
        {"index": f.get("index", i), "name": f["name"], "size_human": fmt_size(f.get("size", 0))}
        for i, f in enumerate(files)
        if f.get("index", i) in wanted_set
    ]
    payload = {
        "ok": True,
        "hash": args.hash,
        "selected": chosen,
        "skipped_count": len(unwanted),
        "started": bool(args.start),
    }
    lines = [
        f"Selected {len(chosen)} file(s), disabled {len(unwanted)} file(s), started={bool(args.start)}:"
    ] + [f"  [{x['index']}] {x['size_human']:>10s}  {x['name']}" for x in chosen]
    emit(payload, args.json, "\n".join(lines))


def cmd_status(args: argparse.Namespace) -> None:
    c = make_client(args)
    infos = c.list_torrents(hashes=args.hash)
    if not infos:
        raise RuntimeError(f"Torrent not found: {args.hash}")
    t = infos[0]
    files = c.torrent_files(args.hash)
    selected = [f for f in files if f.get("priority", 0) > 0]
    sel_size = sum(f.get("size", 0) for f in selected)
    sel_done = sum(int(f.get("size", 0) * f.get("progress", 0.0)) for f in selected)
    sel_pct = round((sel_done / sel_size * 100.0) if sel_size > 0 else 0.0, 1)
    payload = {
        "hash": t["hash"],
        "name": t["name"],
        "state": t["state"],
        "dlspeed_human": fmt_size(t.get("dlspeed", 0)) + "/s",
        "eta_sec": t.get("eta", -1),
        "save_path": t.get("save_path", ""),
        "selected_count": len(selected),
        "selected_size_human": fmt_size(sel_size),
        "selected_progress_pct": sel_pct,
        "all_selected_done": bool(selected) and all(f.get("progress", 0.0) >= 0.9999 for f in selected),
        "selected_files": [
            {
                "index": f.get("index"),
                "name": f.get("name"),
                "progress_pct": round(f.get("progress", 0.0) * 100, 1),
                "size_human": fmt_size(f.get("size", 0)),
            }
            for f in selected
        ],
    }
    lines = [
        f"{t['name']} [{t['state']}] | selected={sel_pct:.1f}% ({fmt_size(sel_size)}) | speed={payload['dlspeed_human']} | save_path={t.get('save_path','')}"
    ] + [
        f"  [{f['index']}] {f['progress_pct']:5.1f}%  {f['size_human']:>10s}  {f['name']}"
        for f in payload["selected_files"]
    ]
    emit(payload, args.json, "\n".join(lines))


def _kivotos_req(method: str, url: str, token: str = "") -> Any:
    headers = {"Accept": "application/json", "User-Agent": "qbt-selective/1.0"}
    if token:
        headers["X-Kivotos-Admin-Token"] = token
    req = urllib.request.Request(url, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def cmd_kivotos_check(args: argparse.Namespace) -> None:
    base = (args.kivotos_url or os.environ.get("KIVOTOS_URL", "")).rstrip("/")
    if not base:
        raise RuntimeError("Missing kivotos URL. Pass --kivotos-url or set KIVOTOS_URL.")
    q = urllib.parse.quote(args.query)
    data = _kivotos_req("GET", f"{base}/api/games?q={q}")
    items = data.get("items", []) if isinstance(data, dict) else data
    summary = [
        {
            "id": g.get("id"),
            "title": g.get("display_title"),
            "file_name": g.get("file_name"),
            "platform": (g.get("platform") or {}).get("display_name"),
            "size_human": fmt_size(g.get("size_bytes", 0)),
        }
        for g in items
    ]
    lines = [f"kivotos matches for '{args.query}' ({len(summary)}):"] + [
        f"  #{x['id']} [{x['platform']}] {x['size_human']:>10s}  {x['file_name']}" for x in summary
    ]
    emit(summary, args.json, "\n".join(lines))


def cmd_kivotos_scan(args: argparse.Namespace) -> None:
    base = (args.kivotos_url or os.environ.get("KIVOTOS_URL", "")).rstrip("/")
    if not base:
        raise RuntimeError("Missing kivotos URL. Pass --kivotos-url or set KIVOTOS_URL.")
    token = args.token or os.environ.get("KIVOTOS_ADMIN_TOKEN", "")
    ep = f"{base}/api/sources/{args.source_id}/scan" if args.source_id else f"{base}/api/sources/scan-all"
    data = _kivotos_req("POST", ep, token=token)
    emit(data, args.json, f"kivotos scan result: {json.dumps(data, ensure_ascii=False)}")


def run_self_test(as_json: bool = False) -> int:
    """Offline deterministic self-tests for parsing, filtering, index preservation, and API v5 client."""
    import http.server
    import tempfile
    import threading

    passed: list[str] = []

    # 1. Magnet hash parsing (hex + base32 + invalid)
    hex_hash = "a" * 40
    assert parse_magnet_hash(f"magnet:?xt=urn:btih:{hex_hash.upper()}&dn=demo") == hex_hash
    b32 = base64.b32encode(bytes.fromhex(hex_hash)).decode("ascii")
    assert parse_magnet_hash(f"magnet:?xt=urn:btih:{b32}") == hex_hash
    assert parse_magnet_hash("https://example.invalid/file.torrent") is None
    passed.append("magnet_hash")

    # 2. Bencode .torrent infohash extraction
    info_dict = b"d4:name8:demo.iso12:piece lengthi16384e6:pieces0:e"
    torrent_bytes = b"d4:info" + info_dict + b"e"
    expected_ih = hashlib.sha1(info_dict).hexdigest()
    with tempfile.TemporaryDirectory() as td:
        tp = Path(td) / "demo.torrent"
        tp.write_bytes(torrent_bytes)
        assert torrent_file_infohash(tp) == expected_ih
    passed.append("torrent_infohash")

    # 3. Original index preservation before filtering (regression for cmd_files/match_files)
    unindexed_files = [
        {"name": "Pack/Alpha (USA).iso", "size": 1024},
        {"name": "Pack/Beta (Japan).iso", "size": 2048},
        {"name": "Pack/Beta (Spain).iso", "size": 4096},
        {"name": "Pack/Beta (Spain).txt", "size": 128},
    ]
    exact, alts = match_files(unindexed_files, query="beta", lang="es", exts=[".iso"])
    assert len(exact) == 1 and exact[0]["index"] == 2, f"Expected original index 2, got {exact}"
    assert len(alts) == 1 and alts[0]["index"] == 1, f"Expected alt original index 1, got {alts}"

    no_es, fallback_alts = match_files(unindexed_files, query="alpha", lang="es", exts=[".iso"])
    assert no_es == [] and len(fallback_alts) == 1 and fallback_alts[0]["index"] == 0
    passed.append("match_files_preserves_index")

    # 4. QbtClient mock HTTP v5 server (204 login, 202 JSON add, filePrio, stop/start)
    calls: list[tuple[str, str]] = []

    class _MockQbt(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/v2/app/webapiVersion":
                body = b"2.11.2"
            elif parsed.path == "/api/v2/app/version":
                body = b"v5.0.3"
            elif parsed.path == "/api/v2/torrents/info":
                body = json.dumps([{"hash": hex_hash, "name": "Pack", "state": "stoppedDL", "size": 7168}]).encode()
            elif parsed.path == "/api/v2/torrents/files":
                body = json.dumps(unindexed_files).encode()
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            calls.append((self.path, raw))
            if self.path == "/api/v2/auth/login":
                self.send_response(204)
                self.end_headers()
                return
            if self.path == "/api/v2/torrents/add":
                self.send_response(202)
                self.end_headers()
                self.wfile.write(json.dumps({"added_torrent_ids": [hex_hash], "pending_count": 0}).encode())
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Ok.")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockQbt)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        client = QbtClient(base, username="demo", password="pw")
        client.login()
        assert client.is_v5_api is True
        assert client.app_version() == "v5.0.3"
        added_hash = client.add_paused(f"magnet:?xt=urn:btih:{hex_hash}")
        assert added_hash == hex_hash

        # Verify cmd_select applies stop -> filePrio 0 -> filePrio 1 -> start
        ns_sel = argparse.Namespace(
            url=base, user="demo", pass_file=None, hash=hex_hash, indices="2", priority=1, start=True, json=True
        )
        old_stdout = sys.stdout
        import io

        buf = io.StringIO()
        try:
            sys.stdout = buf
            cmd_select(ns_sel)
        finally:
            sys.stdout = old_stdout
        sel_out = json.loads(buf.getvalue())
        assert sel_out["ok"] is True and sel_out["selected"][0]["index"] == 2 and sel_out["skipped_count"] == 3

        # Verify cmd_files returns original index 2 even without "index" field in API response
        ns_files = argparse.Namespace(
            url=base, user="demo", pass_file=None, hash=hex_hash, match="beta", lang="es", ext=".iso", limit=10, json=True
        )
        buf2 = io.StringIO()
        try:
            sys.stdout = buf2
            cmd_files(ns_files)
        finally:
            sys.stdout = old_stdout
        files_out = json.loads(buf2.getvalue())
        assert files_out["matches"][0]["index"] == 2, f"cmd_files lost index: {files_out}"
    finally:
        server.shutdown()
        server.server_close()

    assert any(p == "/api/v2/torrents/stop" for p, _ in calls)
    assert any(p == "/api/v2/torrents/start" for p, _ in calls)
    passed.append("qbt_v5_client_and_cmds")

    payload = {"ok": True, "mode": "self-test", "tests_passed": passed, "count": len(passed)}
    emit(payload, as_json, f"SELF-TEST OK: qbt_selective.py ({len(passed)}/{len(passed)} escenarios verificados)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output JSON")

    p = argparse.ArgumentParser(
        parents=[common],
        description="Selective multi-file torrent downloader for qBittorrent WebUI API v2 + optional kivotos hook.",
    )
    p.set_defaults(json=False)
    p.add_argument("--url", help="qBittorrent WebUI base URL (or env QBT_URL)")
    p.add_argument("--user", help="qBittorrent username (or env QBT_USER)")
    p.add_argument("--pass-file", help="Path to file containing qBittorrent password (or env QBT_PASS)")
    p.add_argument("--self-test", action="store_true", help="Run offline deterministic self-tests")

    sub = p.add_subparsers(dest="cmd", required=False)

    sp = sub.add_parser("ping", parents=[common], help="Verify qBittorrent WebUI login and API version")
    sp.set_defaults(func=cmd_ping)

    sp = sub.add_parser("list", parents=[common], help="List torrents")
    sp.add_argument("--filter", help="Substring filter on torrent name")
    sp.add_argument("--state", default="all", help="qBittorrent state filter (all, downloading, paused, stopped, active, completed)")
    sp.add_argument("--category", help="Filter by category")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("add-paused", parents=[common], help="Add a .torrent file/URL or magnet in paused/stopped state")
    sp.add_argument("source", help="Local .torrent path, HTTP(S) .torrent URL, or magnet URI")
    sp.add_argument("--category", help="Optional qBittorrent category")
    sp.add_argument("--savepath", help="Optional save path inside qBittorrent container/host")
    sp.set_defaults(func=cmd_add_paused)

    sp = sub.add_parser("files", parents=[common], help="Inspect and filter files inside a multi-file torrent")
    sp.add_argument("hash", help="Torrent infohash")
    sp.add_argument("--match", help="Space-separated keywords to match against file path")
    sp.add_argument("--lang", help="Preferred language/region filter (es, en, jp, fr, de, it, pt, or custom regex)")
    sp.add_argument("--ext", help="Comma-separated allowed extensions (e.g. .iso,.chd,.zip)")
    sp.add_argument("--limit", type=int, default=30, help="Max results to display (default 30)")
    sp.set_defaults(func=cmd_files)

    sp = sub.add_parser("select", parents=[common], help="Set priority 1 on chosen file indices, 0 on all others, optionally start")
    sp.add_argument("hash", help="Torrent infohash")
    sp.add_argument("--indices", required=True, help="Comma-separated file indices to download (e.g. 12,13)")
    sp.add_argument("--priority", type=int, default=1, choices=[1, 6, 7], help="Priority for selected files (1=normal, 6=high, 7=max)")
    sp.add_argument("--start", action="store_true", help="Start/resume the torrent after applying priorities")
    sp.set_defaults(func=cmd_select)

    sp = sub.add_parser("status", parents=[common], help="Show progress of selected files in a torrent")
    sp.add_argument("hash", help="Torrent infohash")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("kivotos-check", parents=[common], help="Check if a title already exists in a local kivotos server")
    sp.add_argument("--kivotos-url", help="kivotos base URL (or env KIVOTOS_URL)")
    sp.add_argument("--query", required=True, help="Search query")
    sp.set_defaults(func=cmd_kivotos_check)

    sp = sub.add_parser("kivotos-scan", parents=[common], help="Trigger a kivotos library scan (requires loopback or admin token)")
    sp.add_argument("--kivotos-url", help="kivotos base URL (or env KIVOTOS_URL)")
    sp.add_argument("--source-id", type=int, help="Optional source ID (omit to scan all)")
    sp.add_argument("--token", help="Admin token if calling non-loopback (or env KIVOTOS_ADMIN_TOKEN)")
    sp.set_defaults(func=cmd_kivotos_scan)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "self_test", False):
        return run_self_test(as_json=getattr(args, "json", False))
    if not getattr(args, "cmd", None):
        parser.error("the following arguments are required: cmd (or use --self-test)")
    try:
        args.func(args)
        return 0
    except Exception as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
