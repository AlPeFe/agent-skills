#!/usr/bin/env python3
"""Auto-detected web search router with priority failover (100% Python 3 stdlib).

Priority order:
1. SearXNG (SEARXNG_URL or ~/.config/research/config.json -> searxng_url)
2. Exa (EXA_API_KEY)
3. Tavily (TAVILY_API_KEY)
4. Brave Search (BRAVE_API_KEY)
5. Fallback hint: {"backend": "none", "fallback": "use_native_search_web"}

Never echoes API keys in status, logs, or error output.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_TIMEOUT = 15.0
DEFAULT_LIMIT = 8
BACKEND_ORDER = ("searxng", "exa", "tavily", "brave")
USER_AGENT = "agent-skills-research-safe-search/2.0 (+stdlib)"

DEFAULT_ENDPOINTS = {
    "exa": "https://api.exa.ai/search",
    "tavily": "https://api.tavily.com/search",
    "brave": "https://api.search.brave.com/res/v1/web/search",
}


def default_config_path() -> Path:
    env_cfg = os.environ.get("RESEARCH_CONFIG", "").strip()
    if env_cfg:
        return Path(env_cfg).expanduser()
    return Path.home() / ".config" / "research" / "config.json"


def _sanitize_url_for_display(raw_url: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(raw_url)
    except ValueError:
        return "<invalid-url>"
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}"


def _validate_configured_url(raw_url: str) -> str:
    cleaned = raw_url.strip().rstrip("/")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("URL de backend inválida (debe usar http/https con host)")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ValueError("No se permiten credenciales embebidas en searxng_url")
    return cleaned


def load_config(config_path: Path | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Load config file and overlay environment variables without exposing secrets."""
    cfg_path = config_path or default_config_path()
    environ = env if env is not None else dict(os.environ)

    file_data: dict[str, Any] = {}
    config_exists = cfg_path.is_file()
    config_error: str | None = None
    if config_exists:
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                file_data = loaded
            else:
                config_error = "config.json debe ser un objeto JSON"
        except (OSError, json.JSONDecodeError) as exc:
            config_error = str(exc)

    timeout = float(file_data.get("timeout_seconds", DEFAULT_TIMEOUT))
    engines = file_data.get("searxng_engines")
    language = file_data.get("searxng_language")

    searxng_url = environ.get("SEARXNG_URL", "").strip()
    searxng_src = "env" if searxng_url else "none"
    if not searxng_url and isinstance(file_data.get("searxng_url"), str) and file_data["searxng_url"].strip():
        searxng_url = file_data["searxng_url"].strip()
        searxng_src = "config"

    exa_key = environ.get("EXA_API_KEY", "").strip()
    tavily_key = environ.get("TAVILY_API_KEY", "").strip()
    brave_key = environ.get("BRAVE_API_KEY", "").strip()

    return {
        "config_path": str(cfg_path),
        "config_exists": config_exists,
        "config_error": config_error,
        "timeout_seconds": timeout,
        "searxng_engines": engines if isinstance(engines, str) else None,
        "searxng_language": language if isinstance(language, str) else None,
        "backends": {
            "searxng": {
                "configured": bool(searxng_url),
                "source": searxng_src,
                "url": searxng_url,
            },
            "exa": {
                "configured": bool(exa_key),
                "source": "env" if exa_key else "none",
                "api_key": exa_key,
            },
            "tavily": {
                "configured": bool(tavily_key),
                "source": "env" if tavily_key else "none",
                "api_key": tavily_key,
            },
            "brave": {
                "configured": bool(brave_key),
                "source": "env" if brave_key else "none",
                "api_key": brave_key,
            },
        },
    }


def get_status(config: dict[str, Any]) -> dict[str, Any]:
    """Return redacted backend status in priority order."""
    entries: list[dict[str, Any]] = []
    default_backend = "native_search_web"
    for name in BACKEND_ORDER:
        info = config["backends"][name]
        entry: dict[str, Any] = {
            "name": name,
            "configured": bool(info["configured"]),
            "source": info["source"],
        }
        if name == "searxng" and info["configured"]:
            entry["endpoint"] = _sanitize_url_for_display(info["url"])
        elif info["configured"]:
            entry["credentials"] = "configured (redacted)"
        entries.append(entry)
        if info["configured"] and default_backend == "native_search_web":
            default_backend = name

    return {
        "ok": True,
        "config_path": config["config_path"],
        "config_exists": config["config_exists"],
        "config_error": config["config_error"],
        "default_backend": default_backend,
        "backends": entries,
    }


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[int, Any]:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    data_bytes: bytes | None = None
    if payload is not None:
        data_bytes = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        raw = resp.read(2 * 1024 * 1024).decode("utf-8", errors="replace")
        return status, json.loads(raw)


def _normalize_result(
    *,
    title: Any,
    url: Any,
    snippet: Any,
    engine: Any,
    published_date: Any,
) -> dict[str, Any]:
    return {
        "title": str(title or "").strip(),
        "url": str(url or "").strip(),
        "snippet": " ".join(str(snippet or "").split())[:500],
        "engine": str(engine or "").strip(),
        "published_date": str(published_date).strip() if published_date else None,
    }


def _query_searxng(
    base_url: str,
    query: str,
    *,
    limit: int,
    time_range: str | None,
    categories: str | None,
    timeout: float,
    engines: str | None,
    language: str | None,
) -> list[dict[str, Any]]:
    clean_base = _validate_configured_url(base_url)
    params: dict[str, str] = {"q": query, "format": "json"}
    if time_range:
        params["time_range"] = time_range
    if categories:
        params["categories"] = categories
    if engines:
        params["engines"] = engines
    if language:
        params["language"] = language
    url = f"{clean_base}/search?{urllib.parse.urlencode(params)}"
    _status, data = _http_json(url, method="GET", timeout=timeout)
    raw_results = data.get("results", []) if isinstance(data, dict) else []
    normalized: list[dict[str, Any]] = []
    for item in raw_results[:limit]:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        eng = item.get("engine") or ",".join(item.get("engines", [])) or "searxng"
        normalized.append(
            _normalize_result(
                title=item.get("title"),
                url=item.get("url"),
                snippet=item.get("content") or item.get("snippet"),
                engine=eng,
                published_date=item.get("publishedDate") or item.get("pubdate"),
            )
        )
    return normalized


def _start_date_for_range(time_range: str | None) -> str | None:
    if not time_range:
        return None
    days = {"day": 1, "month": 30, "year": 365}.get(time_range)
    if days is None:
        return None
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    return cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")


def _query_exa(
    api_key: str,
    query: str,
    *,
    limit: int,
    time_range: str | None,
    categories: str | None,
    timeout: float,
    endpoint: str,
) -> list[dict[str, Any]]:
    body: dict[str, Any] = {
        "query": query,
        "numResults": limit,
        "contents": {"highlights": {"numSentences": 2}},
    }
    start_date = _start_date_for_range(time_range)
    if start_date:
        body["startPublishedDate"] = start_date
    if categories == "news":
        body["category"] = "news"
    _status, data = _http_json(
        endpoint,
        method="POST",
        headers={"x-api-key": api_key},
        payload=body,
        timeout=timeout,
    )
    raw_results = data.get("results", []) if isinstance(data, dict) else []
    normalized: list[dict[str, Any]] = []
    for item in raw_results[:limit]:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        highlights = item.get("highlights")
        snippet = " ".join(highlights) if isinstance(highlights, list) else (item.get("text") or "")
        normalized.append(
            _normalize_result(
                title=item.get("title"),
                url=item.get("url"),
                snippet=snippet,
                engine="exa",
                published_date=item.get("publishedDate"),
            )
        )
    return normalized


def _query_tavily(
    api_key: str,
    query: str,
    *,
    limit: int,
    time_range: str | None,
    categories: str | None,
    timeout: float,
    endpoint: str,
) -> list[dict[str, Any]]:
    body: dict[str, Any] = {
        "query": query,
        "max_results": limit,
        "topic": "news" if categories == "news" else "general",
    }
    if time_range in {"day", "month", "year"}:
        body["time_range"] = time_range
    _status, data = _http_json(
        endpoint,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}"},
        payload=body,
        timeout=timeout,
    )
    raw_results = data.get("results", []) if isinstance(data, dict) else []
    normalized: list[dict[str, Any]] = []
    for item in raw_results[:limit]:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        normalized.append(
            _normalize_result(
                title=item.get("title"),
                url=item.get("url"),
                snippet=item.get("content") or item.get("snippet"),
                engine="tavily",
                published_date=item.get("published_date"),
            )
        )
    return normalized


def _query_brave(
    api_key: str,
    query: str,
    *,
    limit: int,
    time_range: str | None,
    categories: str | None,
    timeout: float,
    endpoint: str,
) -> list[dict[str, Any]]:
    params: dict[str, str] = {"q": query, "count": str(limit)}
    freshness = {"day": "pd", "month": "pm", "year": "py"}.get(time_range or "")
    if freshness:
        params["freshness"] = freshness
    if categories == "news":
        params["result_filter"] = "news,web"
    url = f"{endpoint}?{urllib.parse.urlencode(params)}"
    _status, data = _http_json(
        url,
        method="GET",
        headers={"X-Subscription-Token": api_key},
        timeout=timeout,
    )
    web_obj = data.get("web", {}) if isinstance(data, dict) else {}
    raw_results = web_obj.get("results", []) if isinstance(web_obj, dict) else []
    normalized: list[dict[str, Any]] = []
    for item in raw_results[:limit]:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        normalized.append(
            _normalize_result(
                title=item.get("title"),
                url=item.get("url"),
                snippet=item.get("description") or item.get("snippet"),
                engine="brave",
                published_date=item.get("page_age") or item.get("age"),
            )
        )
    return normalized


def execute_search(
    query: str,
    config: dict[str, Any],
    *,
    limit: int = DEFAULT_LIMIT,
    time_range: str | None = None,
    categories: str | None = None,
    backend: str = "auto",
    timeout: float | None = None,
    endpoints: dict[str, str] | None = None,
) -> dict[str, Any]:
    eff_timeout = timeout if timeout is not None else float(config.get("timeout_seconds", DEFAULT_TIMEOUT))
    ep = dict(DEFAULT_ENDPOINTS)
    if endpoints:
        ep.update(endpoints)

    if backend == "auto":
        candidates = [name for name in BACKEND_ORDER if config["backends"][name]["configured"]]
    else:
        if backend not in BACKEND_ORDER:
            raise ValueError(f"Backend desconocido: {backend}")
        if not config["backends"][backend]["configured"]:
            return {
                "ok": False,
                "query": query,
                "backend": "none",
                "fallback": "use_native_search_web",
                "attempts": [{"backend": backend, "error": "not_configured"}],
                "results": [],
            }
        candidates = [backend]

    if not candidates:
        return {
            "ok": True,
            "query": query,
            "backend": "none",
            "fallback": "use_native_search_web",
            "attempts": [],
            "results": [],
            "note": "No search backend configured; use native search_web tool.",
        }

    attempts: list[dict[str, Any]] = []
    for name in candidates:
        info = config["backends"][name]
        try:
            if name == "searxng":
                results = _query_searxng(
                    info["url"],
                    query,
                    limit=limit,
                    time_range=time_range,
                    categories=categories,
                    timeout=eff_timeout,
                    engines=config.get("searxng_engines"),
                    language=config.get("searxng_language"),
                )
            elif name == "exa":
                results = _query_exa(
                    info["api_key"],
                    query,
                    limit=limit,
                    time_range=time_range,
                    categories=categories,
                    timeout=eff_timeout,
                    endpoint=ep["exa"],
                )
            elif name == "tavily":
                results = _query_tavily(
                    info["api_key"],
                    query,
                    limit=limit,
                    time_range=time_range,
                    categories=categories,
                    timeout=eff_timeout,
                    endpoint=ep["tavily"],
                )
            elif name == "brave":
                results = _query_brave(
                    info["api_key"],
                    query,
                    limit=limit,
                    time_range=time_range,
                    categories=categories,
                    timeout=eff_timeout,
                    endpoint=ep["brave"],
                )
            else:
                continue

            attempts.append({"backend": name, "status": "ok", "count": len(results)})
            return {
                "ok": True,
                "query": query,
                "backend": name,
                "fallback": None,
                "attempts": attempts,
                "results": results,
            }
        except urllib.error.HTTPError as exc:
            attempts.append({"backend": name, "status": f"http_{exc.code}", "error": exc.reason})
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            attempts.append({"backend": name, "status": "error", "error": type(exc).__name__})

    return {
        "ok": False,
        "query": query,
        "backend": "none",
        "fallback": "use_native_search_web",
        "attempts": attempts,
        "results": [],
    }


def run_self_test(as_json: bool = False) -> int:
    checks: list[dict[str, Any]] = []

    def rec(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    state = {"searxng_mode": "ok", "exa_mode": "ok", "tavily_mode": "ok", "brave_mode": "ok"}

    class _MockSearchHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _write_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path.startswith("/search"):
                if state["searxng_mode"] == "429":
                    self._write_json(429, {"error": "rate_limited"})
                    return
                self._write_json(
                    200,
                    {
                        "results": [
                            {
                                "title": "SearXNG Primary Result",
                                "url": "https://example.org/docs",
                                "content": "Clean primary documentation snippet.",
                                "engine": "duckduckgo",
                                "publishedDate": "2026-10-05",
                            }
                        ]
                    },
                )
            elif self.path.startswith("/brave"):
                if state["brave_mode"] == "500":
                    self._write_json(500, {"error": "upstream_error"})
                    return
                self._write_json(
                    200,
                    {
                        "web": {
                            "results": [
                                {
                                    "title": "Brave Result",
                                    "url": "https://example.net/brave",
                                    "description": "Independent index snippet.",
                                    "page_age": "2026-11-01",
                                }
                            ]
                        }
                    },
                )
            else:
                self._write_json(404, {"error": "not_found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            if self.path == "/exa":
                if state["exa_mode"] == "500":
                    self._write_json(500, {"error": "exa_down"})
                    return
                self._write_json(
                    200,
                    {
                        "results": [
                            {
                                "title": "Exa Semantic Hit",
                                "url": "https://example.com/exa",
                                "highlights": ["Neural search highlight."],
                                "publishedDate": "2026-11-10",
                            }
                        ]
                    },
                )
            elif self.path == "/tavily":
                if state["tavily_mode"] == "500":
                    self._write_json(500, {"error": "tavily_down"})
                    return
                self._write_json(
                    200,
                    {
                        "results": [
                            {
                                "title": "Tavily Failover Hit",
                                "url": "https://example.com/tavily",
                                "content": "Failover search content.",
                                "published_date": "2026-12-01",
                            }
                        ]
                    },
                )
            else:
                self._write_json(404, {"error": "not_found"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockSearchHandler)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        dummy_exa = "dummy_exa_test_placeholder"
        dummy_tavily = "dummy_tavily_test_placeholder"
        dummy_brave = "dummy_brave_test_placeholder"
        endpoints = {"exa": f"{base}/exa", "tavily": f"{base}/tavily", "brave": f"{base}/brave"}

        with tempfile.TemporaryDirectory() as td:
            cfg_file = Path(td) / "config.json"
            cfg_file.write_text(json.dumps({"searxng_url": base, "timeout_seconds": 5}), encoding="utf-8")

            env_full = {
                "EXA_API_KEY": dummy_exa,
                "TAVILY_API_KEY": dummy_tavily,
                "BRAVE_API_KEY": dummy_brave,
            }
            cfg = load_config(config_path=cfg_file, env=env_full)

            # 1. Redacted status check
            st = get_status(cfg)
            st_str = json.dumps(st)
            no_secret_leak = all(k not in st_str for k in (dummy_exa, dummy_tavily, dummy_brave))
            rec(
                "status_redacted_and_ordered",
                no_secret_leak
                and st["default_backend"] == "searxng"
                and [b["name"] for b in st["backends"]] == list(BACKEND_ORDER),
                f"default={st['default_backend']}",
            )

            # 2. Priority selection -> SearXNG wins when healthy
            res1 = execute_search("python stdlib", cfg, endpoints=endpoints)
            first_item = res1["results"][0] if res1["results"] else {}
            expected_keys = {"title", "url", "snippet", "engine", "published_date"}
            rec(
                "priority_searxng_normalized",
                res1["ok"]
                and res1["backend"] == "searxng"
                and set(first_item.keys()) == expected_keys
                and first_item["published_date"] == "2026-10-05",
                f"backend={res1['backend']} count={len(res1['results'])}",
            )

            # 3. Failover on 429 (SearXNG) and 500 (Exa) -> Tavily succeeds
            state["searxng_mode"] = "429"
            state["exa_mode"] = "500"
            res2 = execute_search("failover query", cfg, endpoints=endpoints)
            attempt_statuses = [(a["backend"], a["status"]) for a in res2["attempts"]]
            rec(
                "failover_429_500_to_tavily",
                res2["ok"]
                and res2["backend"] == "tavily"
                and attempt_statuses == [("searxng", "http_429"), ("exa", "http_500"), ("tavily", "ok")]
                and res2["results"][0]["title"] == "Tavily Failover Hit",
                f"attempts={attempt_statuses}",
            )

            # 4. Unconfigured -> clean fallback to native search_web
            cfg_empty = load_config(config_path=Path(td) / "missing.json", env={})
            res3 = execute_search("empty config", cfg_empty, endpoints=endpoints)
            rec(
                "unconfigured_native_fallback",
                res3["ok"]
                and res3["backend"] == "none"
                and res3["fallback"] == "use_native_search_web",
                f"fallback={res3['fallback']}",
            )
    finally:
        server.shutdown()
        server.server_close()

    passed = sum(1 for c in checks if c["passed"])
    ok = passed == len(checks)
    if as_json:
        print(json.dumps({"ok": ok, "passed": passed, "total": len(checks), "checks": checks}, indent=2))
    else:
        print(f"safe_search self-test: {'PASS' if ok else 'FAIL'} ({passed}/{len(checks)})")
        for c in checks:
            print(f"  [{'OK' if c['passed'] else 'FAIL'}] {c['name']} {c['detail']}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Buscador web con autodetección (SearXNG -> Exa -> Tavily -> Brave -> nativo)."
    )
    parser.add_argument("--config", type=Path, default=None, help="Ruta a config.json")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Salida JSON")
    parser.add_argument("--self-test", action="store_true", help="Ejecutar pruebas offline con servidor mock")

    sub = parser.add_subparsers(dest="cmd")

    p_status = sub.add_parser("status", help="Mostrar backends configurados sin exponer claves")
    p_status.add_argument("--json", action="store_true", dest="sub_json", help="Salida JSON")

    p_search = sub.add_parser("search", help="Ejecutar búsqueda con failover automático")
    p_search.add_argument("query", help="Consulta de búsqueda")
    p_search.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Máximo de resultados")
    p_search.add_argument("--time-range", choices=("day", "month", "year"), default=None)
    p_search.add_argument("--categories", choices=("general", "it", "news"), default=None)
    p_search.add_argument("--backend", choices=("auto", "searxng", "exa", "tavily", "brave"), default="auto")
    p_search.add_argument("--timeout", type=float, default=None)
    p_search.add_argument("--json", action="store_true", dest="sub_json", help="Salida JSON")

    args = parser.parse_args()
    as_json = bool(args.as_json or getattr(args, "sub_json", False))

    if args.self_test:
        return run_self_test(as_json=as_json)

    if not args.cmd:
        parser.error("usa subcomando 'status', 'search' o '--self-test'")

    cfg = load_config(config_path=args.config)

    if args.cmd == "status":
        st = get_status(cfg)
        if as_json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
        else:
            print(f"Default backend: {st['default_backend']} (config: {st['config_path']})")
            for b in st["backends"]:
                state = "configured" if b["configured"] else "off"
                extra = b.get("endpoint") or b.get("credentials") or ""
                print(f"  - {b['name']}: {state} ({b['source']}) {extra}".rstrip())
        return 0

    if args.cmd == "search":
        res = execute_search(
            args.query,
            cfg,
            limit=max(1, min(args.limit, 50)),
            time_range=args.time_range,
            categories=args.categories,
            backend=args.backend,
            timeout=args.timeout,
        )
        if as_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            if res["backend"] == "none":
                print(f"FALLBACK: {res['fallback']} (attempts={len(res['attempts'])})")
            else:
                print(f"Backend: {res['backend']} ({len(res['results'])} results)")
                for idx, item in enumerate(res["results"], start=1):
                    date_sfx = f" [{item['published_date']}]" if item["published_date"] else ""
                    print(f"{idx}. {item['title']}{date_sfx}\n   {item['url']}\n   {item['snippet']}")
        return 0 if (res["ok"] or args.backend == "auto") else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
