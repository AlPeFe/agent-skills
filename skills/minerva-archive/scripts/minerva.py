#!/usr/bin/env python3
"""Minerva Archive -> qBittorrent selective download.

Busca ROMs en Minerva Archive por juego e idioma (o plataforma/grupo), devuelve
alternativas si el idioma no existe, y descarga UNICAMENTE el archivo elegido
dentro del torrent multifichero de la coleccion, reutilizando el cliente
`QbtClient` del skill hermano `qbittorrent-selective`.

Zero external dependencies (Python 3 standard library only).

Subcomandos:
  search  <juego> [--lang es] [--platform nes] [--group No-Intro] [--limit 10]
  info    <rom_id>
  download <rom_id> [--start] [--category roms] [--savepath DIR] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any


API_BASE = os.environ.get("MINERVA_API_BASE", "https://minerva-archive.org").rstrip("/")
UA = "minerva-archive-skill/1.0"
PAGE_SIZE = 100
_LAST_CALL = [0.0]


# ---------------------------------------------------------------- HTTP helpers


def _request(url: str, timeout: int = 30, as_json: bool = True) -> Any:
    tokens = 3
    while True:
        wait = 0.15 - (time.monotonic() - _LAST_CALL[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL[0] = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json" if as_json else "text/html"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
            text = body.decode("utf-8", errors="replace")
            if not as_json:
                return text
            try:
                return json.loads(text)
            except ValueError as exc:
                if tokens > 0 and (text.lstrip()[:1] not in ("[", "{")):
                    tokens -= 1
                    time.sleep(2.0)
                    continue
                raise RuntimeError(f"Minerva devolvio una respuesta no JSON en {url}: {text[:120]!r}") from exc
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and tokens > 0:
                retry = exc.headers.get("Retry-After") if exc.headers else None
                time.sleep(float(retry) if retry and retry.isdigit() else 2.0)
                tokens -= 1
                continue
            if exc.code >= 500 and tokens > 0:
                tokens -= 1
                time.sleep(1.5)
                continue
            raise RuntimeError(f"Minerva respondio HTTP {exc.code} en {url}") from exc
        except OSError as exc:  # URLError, timeouts de lectura, resets
            if tokens > 0:
                tokens -= 1
                time.sleep(1.5)
                continue
            reason = getattr(exc, "reason", exc)
            raise RuntimeError(f"Minerva inaccesible ({reason})") from exc


def api_search(query: str, **params: Any) -> list[dict[str, Any]]:
    q = {k: v for k, v in params.items() if v not in (None, "")}
    q["query"] = query.lower()
    q.setdefault("tokenised", "true")
    url = f"{API_BASE}/v1/api/rom/search?{urllib.parse.urlencode(q)}"
    data = _request(url)
    return data if isinstance(data, list) else []


def api_search_pages(query: str, pages: int = 2, **params: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for page in range(max(1, pages)):
        chunk = api_search(query, offset=page * PAGE_SIZE, **params)
        added = 0
        for row in chunk:
            rid = row.get("id")
            if rid is None or rid in seen:
                continue
            seen.add(rid)
            out.append(row)
            added += 1
        if not chunk or added == 0:
            break
    return out


def api_rom(rom_id: int) -> dict[str, Any]:
    return _request(f"{API_BASE}/rom?id={int(rom_id)}&format=json")


@lru_cache(maxsize=1)
def api_filters() -> dict[str, list[str]]:
    try:
        data = _request(f"{API_BASE}/v1/api/rom/filters")
        return data if isinstance(data, dict) else {}
    except RuntimeError:
        return {}


# --------------------------------------------------------------- text helpers


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


TAG_RE = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]")
YEAR_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def tags_of(name: str) -> set[str]:
    stem = name.rsplit(".", 1)[0] if "." in name else name
    out: set[str] = set()
    for m in TAG_RE.finditer(stem):
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        if YEAR_RE.match(inner.strip()):
            continue
        for part in inner.split(","):
            p = norm(part)
            if p:
                out.add(p)
    return out


def title_of(name: str) -> str:
    stem = name.rsplit(".", 1)[0] if "." in name else name
    return norm(TAG_RE.sub(" ", stem))


def fmt_size(num: int) -> str:
    val = float(num or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} PiB"


# ----------------------------------------------------------- language mapping

LANG_ALIASES = {
    "es": "es", "spa": "es", "espanol": "es", "español": "es", "spanish": "es", "castellano": "es",
    "en": "en", "eng": "en", "ingles": "en", "inglés": "en", "english": "en",
    "ja": "ja", "jp": "ja", "jpn": "ja", "japones": "ja", "japonés": "ja", "japanese": "ja",
    "fr": "fr", "fra": "fr", "french": "fr", "frances": "fr", "francés": "fr",
    "de": "de", "deu": "de", "ger": "de", "german": "de", "aleman": "de", "alemán": "de",
    "it": "it", "ita": "it", "italian": "it", "italiano": "it",
    "pt": "pt", "por": "pt", "portuguese": "pt", "portugues": "pt", "portugués": "pt",
    "ko": "ko", "kr": "ko", "korean": "ko", "coreano": "ko",
    "zh": "zh", "zho": "zh", "chinese": "zh", "chino": "zh",
    "ru": "ru", "rus": "ru", "russian": "ru", "ruso": "ru",
    "nl": "nl", "dut": "nl", "dutch": "nl", "neerlandes": "nl", "neerlandés": "nl",
    "pl": "pl", "pol": "pl", "polish": "pl", "polaco": "pl",
    "sv": "sv", "se": "sv", "swedish": "sv", "sueco": "sv",
    "no": "no", "nor": "no", "norwegian": "no", "noruego": "no",
    "da": "da", "dan": "da", "danish": "da", "danes": "da",
    "fi": "fi", "fin": "fi", "finnish": "fi", "finlandes": "fi",
    "tr": "tr", "tur": "tr", "turkish": "tr", "turco": "tr",
    "ar": "ar", "ara": "ar", "arabic": "ar", "arabe": "ar",
    "ca": "ca", "cat": "ca", "catalan": "ca", "catalán": "ca",
    "eu": "eu", "baq": "eu", "basque": "eu", "euskera": "eu",
    "gl": "gl", "glg": "gl", "galician": "gl", "gallego": "gl",
}

LANG_LABELS = {
    "es": "espanol", "en": "ingles", "ja": "japones", "fr": "frances", "de": "aleman",
    "it": "italiano", "pt": "portugues", "ko": "coreano", "zh": "chino", "ru": "ruso",
    "nl": "neerlandes", "pl": "polaco", "sv": "sueco", "no": "noruego", "da": "danes",
    "fi": "finlandes", "tr": "turco", "ar": "arabe", "ca": "catalan", "eu": "euskera", "gl": "gallego",
}

# Oleadas de region tal y como las nombra la API de Minerva (match por contencion).
LANG_REGION_WAVES: dict[str, list[list[str]]] = {
    "es": [["Spain"], ["Latin America", "Mexico", "Argentina", "Chile", "Peru", "Uruguay", "Venezuela"]],
    "en": [["USA"], ["World", "Europe", "UK", "Australia", "Canada", "New Zealand", "Ireland"]],
    "ja": [["Japan"]],
    "fr": [["France"], ["Canada", "Belgium", "Switzerland"]],
    "de": [["Germany"], ["Austria", "Switzerland"]],
    "it": [["Italy"], ["Switzerland"]],
    "pt": [["Portugal"], ["Brazil"]],
    "ko": [["Korea"]],
    "zh": [["Taiwan"], ["China", "Hong Kong", "Singapore"]],
    "ru": [["Russia"], ["Ukraine", "Belarus"]],
    "nl": [["Netherlands"], ["Belgium"]],
    "pl": [["Poland"]],
    "sv": [["Sweden"]],
    "no": [["Norway"]],
    "da": [["Denmark"]],
    "fi": [["Finland"]],
    "tr": [["Turkey"]],
    "ar": [["Middle East"]],
    "ca": [["Spain"], ["Andorra"]],
    "eu": [["Spain"]],
    "gl": [["Spain"]],
}

# Etiquetas que aparecen en el nombre del archivo o en el campo region.
LANG_TAGS: dict[str, set[str]] = {
    "es": {"spain", "espana", "es", "esp", "spanish", "mexico", "argentina", "chile", "peru",
           "uruguay", "venezuela", "colombia", "latam", "latin america"},
    "en": {"usa", "us", "europe", "eur", "world", "uk", "england", "australia", "canada",
           "new zealand", "ireland", "en", "eng", "english", "south africa"},
    "ja": {"japan", "jp", "jpn", "ja", "japanese", "ntsc j"},
    "fr": {"france", "fr", "fra", "french", "francais"},
    "de": {"germany", "de", "deu", "ger", "german", "deutsch"},
    "it": {"italy", "it", "ita", "italian", "italiano"},
    "pt": {"portugal", "pt", "por", "brazil", "br", "brasil", "portuguese"},
    "ko": {"korea", "kr", "kor", "korean"},
    "zh": {"china", "cn", "taiwan", "tw", "hong kong", "hk", "chinese", "zh"},
    "ru": {"russia", "ru", "rus", "russian"},
    "nl": {"netherlands", "nl", "nld", "dutch"},
    "pl": {"poland", "pl", "pol", "polish"},
    "sv": {"sweden", "se", "swe", "swedish"},
    "no": {"norway", "no", "nor", "norwegian"},
    "da": {"denmark", "dk", "dan", "danish"},
    "fi": {"finland", "fi", "fin", "finnish"},
    "tr": {"turkey", "tr", "tur", "turkish"},
    "ar": {"middle east", "ar", "ara", "arabic"},
    "ca": {"catalan", "ca", "cat"},
    "eu": {"basque", "eu", "baq", "euskera"},
    "gl": {"galician", "gl", "glg", "gallego"},
}

REGION_TO_LANG = {
    "spain": "es", "mexico": "es", "argentina": "es", "chile": "es", "peru": "es", "uruguay": "es",
    "venezuela": "es", "colombia": "es", "latin america": "es",
    "usa": "en", "uk": "en", "europe": "en", "world": "en", "australia": "en", "canada": "en",
    "new zealand": "en", "ireland": "en", "south africa": "en",
    "japan": "ja", "france": "fr", "germany": "de", "italy": "it", "portugal": "pt", "brazil": "pt",
    "korea": "ko", "china": "zh", "taiwan": "zh", "hong kong": "zh",
    "russia": "ru", "ukraine": "ru", "belarus": "ru", "netherlands": "nl", "poland": "pl",
    "sweden": "sv", "norway": "no", "denmark": "da", "finland": "fi", "turkey": "tr",
    "middle east": "ar", "andorra": "ca", "belgium": "fr", "switzerland": "de", "austria": "de",
}


def normalize_lang(value: str | None) -> str | None:
    if not value:
        return None
    key = norm(value)
    if key in LANG_ALIASES:
        return LANG_ALIASES[key]
    return key if key in LANG_REGION_WAVES else key


def lang_of_region(region: str | None) -> str | None:
    if not region:
        return None
    for part in region.split(","):
        hit = REGION_TO_LANG.get(norm(part))
        if hit:
            return hit
    return None


def matches_lang(row_name: str, region: str | None, lang: str) -> bool:
    wanted = LANG_TAGS.get(lang, {lang})
    if region:
        if any(norm(part) in wanted for part in region.split(",")):
            return True
    return bool(tags_of(row_name) & wanted)


# --------------------------------------------------------------- ranking

BAD_TAGS = {"beta", "demo", "sample", "proto", "prototype", "aftermarket", "unl", "unlicensed",
            "hack", "homebrew", "kiosk", "trial", "promo", "bonus", "pirate", "unlicensed"}
MANUAL_DIRS = {"manuals", "books", "magazines", "newsletters", "comics", "covers", "artwork",
               "commercials", "ads", "catalogs", "strategy guides", "cheats", "soundtracks"}
GOOD_GROUPS = {"no intro": 0.10, "redump": 0.10, "t en collection": 0.04, "tosec": 0.0}
MANUAL_GROUPS = {"tosec pix"}

PLATFORM_ALIASES = {
    "nes": "Nintendo Entertainment System", "famicom": "Nintendo Famicom",
    "fds": "Nintendo Famicom Disk System",
    "snes": "Super Nintendo Entertainment System", "sfc": "Super Nintendo Entertainment System",
    "superfamicom": "Nintendo Super Famicom",
    "gb": "Game Boy", "gbc": "Game Boy Color", "gba": "Nintendo Game Boy Advance",
    "n64": "Nintendo 64", "nds": "Nintendo DS", "ds": "Nintendo DS", "3ds": "Nintendo 3DS",
    "gc": "Nintendo GameCube", "gcn": "Nintendo GameCube", "wii": "Nintendo Wii",
    "wiiu": "Nintendo Wii U", "vb": "Nintendo Virtual Boy", "virtualboy": "Nintendo Virtual Boy",
    "pokemini": "Nintendo Pokemon Mini", "gw": "Nintendo Game & Watch",
    "md": "Sega Mega Drive - Genesis", "genesis": "Sega Mega Drive - Genesis",
    "megadrive": "Sega Mega Drive - Genesis", "sms": "Sega Master System",
    "mastersystem": "Sega Master System", "gg": "Sega Game Gear", "gamegear": "Sega Game Gear",
    "saturn": "Sega Saturn", "dc": "Sega Dreamcast", "dreamcast": "Sega Dreamcast",
    "segacd": "Sega Mega CD", "megacd": "Sega Mega CD", "32x": "Sega 32X",
    "ps1": "Sony PlayStation", "psx": "Sony PlayStation", "ps": "Sony PlayStation",
    "ps2": "Sony PlayStation 2", "ps3": "Sony PlayStation 3", "ps4": "Sony PlayStation 4",
    "psp": "Sony PlayStation Portable", "vita": "Sony PlayStation Vita",
    "pce": "NEC PC Engine", "tg16": "NEC PC Engine - TurboGrafx-16",
    "ngp": "SNK Neo Geo Pocket", "ngpc": "SNK Neo Geo Pocket Color",
    "ws": "Bandai WonderSwan", "wsc": "Bandai WonderSwan Color",
    "atari2600": "Atari 2600", "atari5200": "Atari 5200", "atari7800": "Atari 7800",
    "lynx": "Atari Lynx", "jaguar": "Atari Jaguar",
    "msx": "Microsoft MSX", "zx": "Sinclair ZX Spectrum", "zxspectrum": "Sinclair ZX Spectrum",
    "c64": "Commodore 64", "amiga": "Commodore Amiga",
}


def is_manual(row: dict[str, Any]) -> bool:
    path = row.get("full_path", "")
    parts = [norm(p) for p in path.split("/") if p]
    if parts and parts[0] in MANUAL_GROUPS:
        return True
    return any(p in MANUAL_DIRS for p in parts[1:-1])


def rank_score(query: str, row: dict[str, Any], preferred: set[str] | None = None) -> float:
    name = row.get("name") or Path(row.get("full_path", "")).name
    path = row.get("full_path", "")
    title = title_of(name)
    q = norm(query)
    score = SequenceMatcher(None, q, title).ratio()
    if title == q:
        score += 0.5
    elif q and (q in title or title in q):
        score += 0.15
    missing = [t for t in q.split() if t not in norm(name)]
    score -= 0.25 * len(missing)
    tags = tags_of(name)
    score -= 0.12 * min(3, len(tags & BAD_TAGS))
    if preferred:
        hit_tags = tags | {norm(p) for p in (row.get("region") or "").split(",") if p}
        if hit_tags & preferred:
            score += 0.08
    parts = [norm(p) for p in path.split("/")]
    if any(p in MANUAL_DIRS for p in parts):
        score -= 0.6
    group = norm(row.get("group") or (parts[1] if len(parts) > 1 else ""))
    if group in MANUAL_GROUPS:
        score -= 0.6
    score += GOOD_GROUPS.get(group, 0.0)
    score -= min(0.05, max(0, len(name) - 24) * 0.0008)
    return round(score, 4)


def slim(row: dict[str, Any], query: str, rom: dict[str, Any] | None = None) -> dict[str, Any]:
    full_path = row.get("full_path", "")
    group = row.get("group") or (full_path.strip("./").split("/")[0] if full_path else "")
    region = (rom or {}).get("region") or row.get("region")
    name = row.get("name") or (rom or {}).get("name") or Path(full_path).name
    console = (rom or {}).get("console") or ""
    size = (rom or {}).get("size", 0) or 0
    return {
        "rom_id": row.get("id"),
        "name": name,
        "path": full_path,
        "group": group,
        "platform": console,
        "region": region,
        "lang": lang_of_region(region) or lang_of_region(" ".join(sorted(tags_of(name)))),
        "size": size,
        "size_human": fmt_size(size),
        "so_id": row.get("so_id"),
        "torrent_hash": (row.get("magnet") or "").split("btih:")[-1].split("&")[0] if row.get("magnet") else None,
        "score": rank_score(query, row),
    }


def _enrich(query: str, rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    out = []
    for row in rows[:limit]:
        try:
            rom = api_rom(row["id"])
        except RuntimeError:
            rom = None
        item = slim(row, query, rom)
        if rom:
            item["magnet"] = rom.get("magnet")
            item["torrent_url"] = rom.get("torrentUrl")
        out.append(item)
    return out


# --------------------------------------------------------------- placeholders


def resolve_console(text: str | None) -> str | None:
    if not text:
        return None
    key = norm(text)
    alias = PLATFORM_ALIASES.get(key.replace(" ", ""))
    if alias:
        return alias
    consoles = api_filters().get("consoles", [])
    for c in consoles:
        if norm(c) == key:
            return c
    hits = [c for c in consoles if key in norm(c)]
    if len(hits) == 1:
        return hits[0]
    if hits:
        hits.sort(key=len)
        return hits[0]
    return text


def resolve_group(text: str | None) -> str | None:
    if not text:
        return None
    groups = api_filters().get("groups", [])
    key = norm(text)
    for g in groups:
        if norm(g) == key:
            return g
    hits = [g for g in groups if key in norm(g)]
    return hits[0] if hits else text


# --------------------------------------------------------------- search cmd


def _top(query: str, rows: list[dict[str, Any]], limit: int, preferred: set[str] | None = None) -> list[dict[str, Any]]:
    clean = [r for r in rows if not is_manual(r)]
    clean.sort(key=lambda r: rank_score(query, r, preferred), reverse=True)
    return _enrich(query, clean, limit)


def cmd_search(args: argparse.Namespace) -> None:
    lang = normalize_lang(args.lang)
    console = resolve_console(args.platform)
    group = resolve_group(args.group)
    base: dict[str, Any] = {}
    if console:
        base["console"] = console
    if group:
        base["group"] = group

    matches: list[dict[str, Any]] = []
    regions_used: list[str] = []
    waves = LANG_REGION_WAVES.get(lang, []) if lang else []

    if lang:
        wanted_tags = LANG_TAGS.get(lang, {lang})
        pool: dict[int, dict[str, Any]] = {}

        def _collect(rows: list[dict[str, Any]]) -> None:
            for row in rows:
                if not is_manual(row):
                    pool.setdefault(row["id"], row)

        for wave in waves:
            for region in wave:
                _collect(api_search_pages(args.game, pages=args.pages, region=region, **base))
            if wave is waves[0]:
                # traducciones/hacks etiquetados en el nombre: (Es), (En), (Pt-BR)...
                for row in api_search_pages(args.game, pages=args.pages, **base):
                    name = Path(row["full_path"]).name
                    if tags_of(name) & wanted_tags:
                        _collect([row])
            if pool:
                regions_used = wave
                break
        matches = list(pool.values())
    else:
        matches = [r for r in api_search_pages(args.game, pages=args.pages, **base) if not is_manual(r)]

    preferred = {norm(r) for r in regions_used} if regions_used else None
    matches.sort(key=lambda r: rank_score(args.game, r, preferred), reverse=True)
    top = _enrich(args.game, matches, args.limit)

    alt_other: list[dict[str, Any]] = []
    alt_platform: list[dict[str, Any]] = []
    alt_translations: list[dict[str, Any]] = []
    alt_similar: list[dict[str, Any]] = []

    if not top:
        # 1) mismo juego sin filtro de region/idioma (otras regiones disponibles)
        alt_other = _top(args.game, api_search_pages(args.game, pages=args.pages, **base), args.limit)
        # 2) si no hay nada en la plataforma pedida, probar en cualquier plataforma
        if not alt_other and console:
            base_no_console = {k: v for k, v in base.items() if k != "console"}
            alt_platform = _top(args.game, api_search_pages(args.game, pages=args.pages, **base_no_console), args.limit)
        # 3) traducciones al ingles del catalogo T-En Collection
        if lang != "en":
            try:
                alt_translations = _top(args.game, api_search_pages(args.game, pages=1, group="T-En Collection"), max(3, args.limit // 2))
            except RuntimeError:
                alt_translations = []
        # 4) titulos parecidos si no hay nada de nada
        if not alt_other and not alt_platform:
            alt_similar = _top(args.game, api_search_pages(args.game, pages=1), max(3, args.limit // 2))

    payload = {
        "ok": True,
        "query": args.game,
        "lang": lang,
        "lang_label": LANG_LABELS.get(lang or "", lang),
        "filters": {"platform": console, "group": group},
        "regions_searched": regions_used,
        "found": bool(top),
        "count": len(top),
        "matches": top,
        "alternatives": {
            "other_languages": alt_other,
            "other_platforms": alt_platform,
            "translations": alt_translations,
            "similar_titles": alt_similar,
        },
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    if top:
        print(f"Minerva: {len(top)} resultado(s) para '{args.game}'" + (f" [{LANG_LABELS.get(lang, lang)}]" if lang else ""))
        for i, it in enumerate(top, 1):
            print(f"{i:2d}. id={it['rom_id']} [{it['region'] or '?'}] {it['size_human']:>10s} "
                  f"{it['group']} :: {it['platform']} :: {it['name']}")
            print(f"    score={it['score']} so_id={it['so_id']} hash={it['torrent_hash']}")
    else:
        print(f"Minerva: sin resultados para '{args.game}'" + (f" en {LANG_LABELS.get(lang, lang)}" if lang else ""))
        if alt_other:
            print("Alternativas (mismo juego, otro idioma/region):")
            for i, it in enumerate(alt_other, 1):
                print(f"{i:2d}. id={it['rom_id']} [{it['region'] or '?'}] ({it['lang'] or '?'}) "
                      f"{it['size_human']:>10s} {it['name']}")
        if alt_platform:
            print("Alternativas (misma juego, otra plataforma):")
            for i, it in enumerate(alt_platform, 1):
                print(f"{i:2d}. id={it['rom_id']} [{it['region'] or '?'}] {it['platform']} :: {it['name']}")
        if alt_translations:
            print("Traducciones (T-En Collection):")
            for i, it in enumerate(alt_translations, 1):
                print(f"{i:2d}. id={it['rom_id']} {it['name']}")
        if alt_similar:
            print("Titulos parecidos:")
            for i, it in enumerate(alt_similar, 1):
                print(f"{i:2d}. id={it['rom_id']} [{it['region'] or '?'}] {it['name']}")


# --------------------------------------------------------------- info cmd


def cmd_info(args: argparse.Namespace) -> None:
    rom = api_rom(args.rom_id)
    if args.json:
        print(json.dumps(rom, ensure_ascii=False, indent=2))
        return
    print(f"id={rom.get('id')} name={rom.get('name')}")
    print(f"path={rom.get('fullPath')}")
    print(f"group={rom.get('group')} console={rom.get('console')} region={rom.get('region')} size={fmt_size(rom.get('size', 0))}")
    print(f"torrentUrl={rom.get('torrentUrl')}")


# ------------------------------------------------------------- qbt integration

QBT_CANDIDATES = [
    "qbittorrent-selective/scripts/qbt_selective.py",
    "*/qbittorrent-selective/scripts/qbt_selective.py",
    "*/*/qbittorrent-selective/scripts/qbt_selective.py",
]
INSTALL_ROOTS = [".hermes/skills", ".agents/skills", ".claude/skills", ".gemini/config/skills"]


def find_qbt_script() -> Path:
    env = os.environ.get("QBT_SELECTIVE_SCRIPT")
    here = Path(__file__).resolve()
    candidates: list[Path] = []
    if env:
        candidates.append(Path(env).expanduser())
    candidates.append(here.parent / "qbt_selective.py")
    candidates.append(here.parent.parent.parent / "qbittorrent-selective" / "scripts" / "qbt_selective.py")
    for root in INSTALL_ROOTS:
        base = Path.home() / root
        for pat in QBT_CANDIDATES:
            candidates.extend(sorted(base.glob(pat)))
    for path in candidates:
        if path.is_file():
            return path
    raise RuntimeError(
        "No encuentro scripts/qbt_selective.py (skill qbittorrent-selective). "
        "Instala ese skill o define QBT_SELECTIVE_SCRIPT=/ruta/qbt_selective.py"
    )


def load_qbt_module():
    import importlib.util

    path = find_qbt_script()
    spec = importlib.util.spec_from_file_location("qbt_selective", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["qbt_selective"] = module
    spec.loader.exec_module(module)
    return module


def resolve_qbt_url(args: argparse.Namespace) -> str:
    return args.qbt_url or os.environ.get("QBT_URL", "") or config_value("qbt_url") or ""


def qbt_password(args: argparse.Namespace) -> str:
    if getattr(args, "pass_file", None):
        return Path(args.pass_file).read_text(encoding="utf-8").strip()
    return os.environ.get("QBT_PASS", "")


def qbt_temp_password_from_docker_logs(container: str | None = None) -> str | None:
    """Fallback local: qBittorrent (imagen linuxserver) imprime su password temporal al arrancar."""
    import subprocess

    container = container or os.environ.get("QBT_DOCKER_CONTAINER", "qbittorrent")
    try:
        proc = subprocess.run(
            ["docker", "logs", container],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    hits = re.findall(r"temporary password is provided for this session:\s*(\S+)", text)
    if hits:
        return hits[-1].strip()
    return qbt_temp_password_from_kube(container)


def qbt_temp_password_from_kube(name: str = "qbittorrent") -> str | None:
    """Fallback: qBittorrent como pod de k3s/k8s (kubectl logs)."""
    import subprocess

    try:
        pods = subprocess.run(
            ["kubectl", "get", "pods", "-A", "--no-headers", "-o", "custom-columns=NS:.metadata.namespace,NAME:.metadata.name"],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if pods.returncode != 0:
        return None
    for line in pods.stdout.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        ns, pod = parts
        if not pod.startswith(name):
            continue
        try:
            logs = subprocess.run(["kubectl", "-n", ns, "logs", pod], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        hits = re.findall(r"temporary password is provided for this session:\s*(\S+)", (logs.stdout or "") + "\n" + (logs.stderr or ""))
        if hits:
            return hits[-1].strip()
    return None


def qbt_credentials(args: argparse.Namespace) -> tuple[str, str]:
    user = args.user or os.environ.get("QBT_USER", "") or "admin"
    password = qbt_password(args)
    if not password:
        password = qbt_temp_password_from_docker_logs() or ""
    return user, password


def resolve_torrent_url(rom: dict[str, Any]) -> str | None:
    url = rom.get("torrentUrl")
    if url:
        return urllib.parse.urljoin(API_BASE + "/", url)
    try:
        html = _request(f"{API_BASE}/rom?id={int(rom['id'])}", as_json=False)
    except RuntimeError:
        return None
    m = re.search(r'href="([^"]*?/assets/[^"]+?\.torrent)"', html)
    if m:
        return urllib.parse.urljoin(API_BASE + "/", m.group(1).replace("&amp;", "&"))
    return None


def wait_for_hash(client, infohash: str, timeout: float = 30.0) -> str | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        hashes = {str(t.get("hash", "")).lower() for t in client.list_torrents()}
        if infohash in hashes:
            return infohash
        time.sleep(0.5)
    return None


def wait_for_files(client, infohash: str, timeout: float = 120.0) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout
    files: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        try:
            files = client.torrent_files(infohash)
        except RuntimeError:
            files = []
        if files:
            return files
        time.sleep(1.0)
    return files


def pick_file_index(files: list[dict[str, Any]], full_path: str) -> tuple[int | None, str]:
    want = full_path[2:] if full_path.startswith("./") else full_path.lstrip("/")
    want_l = want.lower()
    for i, f in enumerate(files):
        name = f.get("name", "").lower()
        if name == want_l or name.endswith("/" + want_l):
            return f.get("index", i), "path"
    base = Path(want).name.lower()
    hits = [(i, f) for i, f in enumerate(files) if Path(f.get("name", "")).name.lower() == base]
    if len(hits) == 1:
        i, f = hits[0]
        return f.get("index", i), "basename"
    if len(hits) > 1:
        i, f = hits[0]
        return f.get("index", i), "basename-ambiguous"
    return None, "not-found"


def cmd_download(args: argparse.Namespace) -> None:
    rom = api_rom(args.rom_id)
    if not rom.get("magnet") and not rom.get("torrentUrl"):
        raise RuntimeError(f"El ROM {args.rom_id} no tiene magnet ni torrent asociado (so_id nulo?)")
    torrent_url = None if args.use_magnet else resolve_torrent_url(rom)
    source = torrent_url or rom.get("magnet")
    if not source:
        raise RuntimeError("No hay fuente descargable (ni .torrent ni magnet)")

    payload: dict[str, Any] = {
        "ok": True,
        "rom_id": rom["id"],
        "name": rom.get("name"),
        "path": rom.get("fullPath"),
        "size_human": fmt_size(rom.get("size", 0)),
        "torrent_url": torrent_url,
        "magnet": rom.get("magnet"),
    }
    if args.dry_run:
        payload["dry_run"] = True
        payload["would_add"] = source
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"[dry-run] ROM {rom['id']}: {rom.get('name')} ({payload['size_human']})")
            print(f"[dry-run] fuente: {source[:160]}")
        return

    qbt = load_qbt_module()
    qbt_url = resolve_qbt_url(args)
    if not qbt_url:
        raise RuntimeError("Falta URL de qBittorrent: pasa --qbt-url o define QBT_URL")
    user, password = qbt_credentials(args)
    if password and not (args.pass_file or os.environ.get("QBT_PASS")):
        payload["credentials"] = "password temporal leida de docker logs (no guardada)"
    client = qbt.QbtClient(qbt_url, username=user, password=password)
    client.login()

    expected_hash = None
    m_hash = re.search(r"btih:([0-9a-fA-F]{40})", rom.get("magnet") or "")
    if m_hash:
        expected_hash = m_hash.group(1).lower()

    try:
        infohash = client.add_paused(source, category=args.category or "", savepath=args.savepath or "")
    except RuntimeError as exc:
        # qBittorrent rechaza duplicados: si el torrent ya esta, seguimos con su hash
        current = {str(t.get("hash", "")).lower() for t in client.list_torrents()} if expected_hash else set()
        if expected_hash and expected_hash in current:
            infohash = expected_hash
            payload["warning"] = f"El torrent ya estaba en qBittorrent: {exc}"
        else:
            raise
    if not infohash and expected_hash:
        infohash = wait_for_hash(client, expected_hash)
    if not infohash:
        raise RuntimeError("qBittorrent no devolvio hash para el torrent anadido")
    files = wait_for_files(client, infohash)
    if not files:
        raise RuntimeError("qBittorrent no expuso la lista de archivos (metadata no lista)")
    idx, how = pick_file_index(files, rom.get("fullPath", ""))
    if idx is None:
        raise RuntimeError(f"No encontre '{rom.get('name')}' entre los {len(files)} archivos de {infohash}")
    if how == "basename-ambiguous":
        payload["warning"] = "Varios archivos comparten nombre; se eligio el primero"

    indices = [f.get("index", i) for i, f in enumerate(files)]
    others = [i for i in indices if i != idx]
    client.stop(infohash)
    if others:
        client.set_file_prio(infohash, others, 0)
    client.set_file_prio(infohash, [idx], 1)
    if args.start:
        client.start(infohash)

    chosen = next((f for f in files if f.get("index", files.index(f)) == idx), {})

    payload.update({
        "hash": infohash,
        "selected": {
            "index": idx,
            "name": chosen.get("name", rom.get("name")),
            "size_human": fmt_size(chosen.get("size", 0)),
            "match": how,
        },
        "skipped_count": len(others),
        "total_files": len(files),
        "started": bool(args.start),
        "note": "Solo el archivo elegido tiene prioridad 1; el resto queda en 0 (no descargar).",
    })
    if getattr(args, "to_nas", False):
        if not args.start:
            raise RuntimeError("--to-nas requiere --start")
        timeout = float(getattr(args, "wait_timeout", 1800) or 0)
        done, _f = wait_for_file_done(client, infohash, idx, timeout)
        if not done:
            payload["nas"] = {
                "error": f"descarga sin completar tras {int(timeout)}s; reintenta luego con: minerva.py place {rom['id']}"
            }
        else:
            payload["nas"] = install_in_nas(rom, client, infohash, str(chosen.get("name", "")), args)
            if getattr(args, "keep_torrent", False):
                try:
                    client.set_file_prio(infohash, [idx], 0)
                except RuntimeError:
                    pass
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"Anadido {infohash} ({len(files)} archivos). Elegido [{idx}] {payload['selected']['name']}")
    print(f"Otros {len(others)} archivos con prioridad 0. started={bool(args.start)}")



# --------------------------------------------------------------- NAS install

BATOCERA_SYSTEMS = {
    "nintendo entertainment system": "nes",
    "nintendo famicom": "famicom",
    "nintendo famicom disk system": "fds",
    "super nintendo entertainment system": "snes",
    "nintendo super famicom": "sfc",
    "game boy": "gb",
    "nintendo game boy": "gb",
    "game boy color": "gbc",
    "nintendo game boy color": "gbc",
    "nintendo game boy advance": "gba",
    "nintendo 64": "n64",
    "nintendo 64dd": "n64dd",
    "nintendo ds": "nds",
    "nintendo dsi": "nds",
    "nintendo 3ds": "n3ds",
    "new nintendo 3ds": "n3ds",
    "nintendo gamecube": "gc",
    "nintendo wii": "wii",
    "nintendo wii u": "wiiu",
    "nintendo virtual boy": "virtualboy",
    "nintendo pokemon mini": "pokemini",
    "nintendo game & watch": "gameandwatch",
    "nintendo satellaview": "satellaview",
    "nintendo sufami turbo": "sufami",
    "sega mega drive - genesis": "megadrive",
    "sega mega drive & genesis": "megadrive",
    "sega mega drive": "megadrive",
    "sega master system": "mastersystem",
    "sega game gear": "gamegear",
    "sega saturn": "saturn",
    "sega dreamcast": "dreamcast",
    "sega mega cd": "segacd",
    "sega cd": "segacd",
    "sega 32x": "sega32x",
    "sega naomi": "naomi",
    "sega naomi 2": "naomi2",
    "sammy atomiswave": "atomiswave",
    "sony playstation": "psx",
    "sony playstation 2": "ps2",
    "sony playstation 3": "ps3",
    "sony playstation portable": "psp",
    "sony playstation vita": "psvita",
    "nec pc engine": "pcengine",
    "nec pc engine - turbografx-16": "pcengine",
    "nec turbografx-16": "tg16",
    "nec pc engine cd": "pcenginecd",
    "nec pc-fx": "pcfx",
    "snk neo geo": "neogeo",
    "snk neo geo cd": "neogeocd",
    "snk neo geo pocket": "ngp",
    "snk neo geo pocket color": "ngpc",
    "bandai wonderswan": "wonderswan",
    "bandai wonderswan color": "wonderswancolor",
    "atari 2600": "atari2600",
    "atari 5200": "atari5200",
    "atari 7800": "atari7800",
    "atari lynx": "atarilynx",
    "atari jaguar": "atarijaguar",
    "atari 8-bit family": "atari800",
    "commodore 64": "c64",
    "commodore amiga": "amiga",
    "commodore amiga cd32": "amigacd32",
    "sinclair zx spectrum": "zxspectrum",
    "microsoft msx": "msx",
    "colecovision": "colecovision",
    "mattel intellivision": "intellivision",
    "magnavox odyssey 2": "odyssey2",
    "3do interactive multiplayer": "3do",
    "mame": "mame",
    "finalburn neo": "fbneo",
    "arcade": "arcade",
    "dos": "dos",
}


CONFIG_PATH = Path.home() / ".config" / "minerva-archive" / "config.json"


def config_value(key: str) -> str | None:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    val = data.get(key) if isinstance(data, dict) else None
    return str(val) if val else None


def output_dir(value: str | None) -> Path:
    """Carpeta de salida (raiz de la biblioteca de ROMs).

    Orden: --output > env MINERVA_OUTPUT_DIR (o NAS_ROMS_DIR) > ~/.config/minerva-archive/config.json
    """
    raw = (
        value
        or os.environ.get("MINERVA_OUTPUT_DIR")
        or os.environ.get("NAS_ROMS_DIR")
        or config_value("output_dir")
    )
    if not raw:
        raise RuntimeError(
            "Falta la carpeta de salida. Pasa --output /ruta/a/ROMs, define MINERVA_OUTPUT_DIR "
            f"o crea {CONFIG_PATH} con {{\"output_dir\": \"/ruta/a/ROMs\"}}"
        )
    return Path(raw).expanduser()


def nas_roms_dir(value: str | None) -> Path:
    return output_dir(value)


def system_for_console(console: str | None, nas_roms: Path) -> str | None:
    key = norm(console or "")
    if not key:
        return None
    cand = BATOCERA_SYSTEMS.get(key)
    if cand and (nas_roms / cand).is_dir():
        return cand
    slug = key.replace(" ", "")
    for alt in (cand, slug):
        if alt and (nas_roms / alt).is_dir():
            return alt
    for name, sysdir in BATOCERA_SYSTEMS.items():
        if (key.startswith(name) or name.startswith(key)) and (nas_roms / sysdir).is_dir():
            return sysdir
    return cand


def downloads_host_root() -> Path:
    default = str(Path.home() / "apps" / "qbittorrent" / "downloads")
    return Path(os.environ.get("QBT_DOWNLOADS_DIR", default)).expanduser()


def container_path_to_host(path: str) -> Path:
    prefix = os.environ.get("QBT_CONTAINER_DOWNLOADS", "/downloads").rstrip("/")
    root = downloads_host_root()
    if path == prefix:
        return root
    if path.startswith(prefix + "/"):
        return root / path[len(prefix) + 1:]
    return Path(path)


def torrent_record(client, infohash: str) -> dict[str, Any] | None:
    for t in client.list_torrents():
        if str(t.get("hash", "")).lower() == infohash.lower():
            return t
    return None


def wait_for_file_done(client, infohash: str, idx: int, timeout: float) -> tuple[bool, dict[str, Any]]:
    deadline = time.monotonic() + timeout
    f: dict[str, Any] = {}
    while True:
        try:
            files = client.torrent_files(infohash)
        except RuntimeError:
            files = []
        f = next((x for x in files if x.get("index") == idx), {})
        if f and float(f.get("progress", 0) or 0) >= 1.0:
            return True, f
        if time.monotonic() >= deadline:
            return False, f
        time.sleep(2.0)


def remove_torrent_from_qbt(client, infohash: str) -> bool:
    status, _ = client.request(
        "POST", "/api/v2/torrents/delete", data={"hashes": infohash, "deleteFiles": "false"}
    )
    return status == 200


def move_to_nas(src: Path, nas_roms: Path, system: str) -> dict[str, Any]:
    dest_dir = nas_roms / system
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.exists():
        return {"moved": False, "reason": "ya existe en el NAS", "dest": str(dest)}
    tmp = dest_dir / f".{src.name}.part"
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            tmp.unlink()
    src.unlink()
    root = downloads_host_root().resolve()
    parent = src.parent.resolve()
    while parent != root and str(parent).startswith(str(root)) and parent.is_dir():
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent
    return {"moved": True, "dest": str(dest), "size": dest.stat().st_size}


def kivotos_scan(base_url: str, source_id: int, token: str = "") -> Any:
    url = f"{base_url.rstrip('/')}/api/sources/{int(source_id)}/scan"
    headers = {"Accept": "application/json", "User-Agent": UA}
    if token:
        headers["X-Kivotos-Admin-Token"] = token
    req = urllib.request.Request(url, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    try:
        return json.loads(body)
    except ValueError:
        return body


def find_downloaded_file(rom: dict[str, Any]) -> Path | None:
    rel = rom.get("fullPath", "")
    rel = rel[2:] if rel.startswith("./") else rel.lstrip("/")
    root = downloads_host_root()
    if not root.is_dir():
        return None
    for top in root.iterdir():
        if not top.is_dir() or top.name.startswith("."):
            continue
        cand = top / rel
        if cand.is_file():
            return cand
    return None


def install_in_nas(rom: dict[str, Any], client, infohash: str, rel_name: str, args: argparse.Namespace,
                   host_path: Path | None = None) -> dict[str, Any]:
    nas_roms = output_dir(getattr(args, "output", None))
    system = getattr(args, "system", None) or system_for_console(rom.get("console"), nas_roms)
    if not system:
        raise RuntimeError(
            f"No se mapea la consola '{rom.get('console')}' a una carpeta de Batocera. Pasa --system <carpeta>."
        )
    if not nas_roms.is_dir():
        raise RuntimeError(f"La carpeta de salida {nas_roms} no existe. Crea la ruta o pasa --output <carpeta existente>.")
    if host_path is None:
        t = torrent_record(client, infohash) or {}
        save_path = str(t.get("save_path") or "/downloads")
        host_path = container_path_to_host(save_path.rstrip("/") + "/" + rel_name)
    if not host_path.is_file():
        raise RuntimeError(f"No encuentro el archivo descargado en {host_path}")
    if client is not None and not getattr(args, "keep_torrent", False):
        remove_torrent_from_qbt(client, infohash)
    moved = move_to_nas(host_path, nas_roms, system)
    out: dict[str, Any] = {"system": system, "nas_dir": str(nas_roms / system), "keep_torrent": bool(getattr(args, "keep_torrent", False)), **moved}
    kv_url = getattr(args, "kivotos_url", None) or os.environ.get("KIVOTOS_URL", "") or config_value("kivotos_url") or ""
    if getattr(args, "no_scan", False):
        out["kivotos_scan"] = "omitido (--no-scan)"
    elif not kv_url:
        out["kivotos_scan"] = "omitido (sin --kivotos-url ni KIVOTOS_URL)"
    else:
        try:
            out["kivotos_scan"] = kivotos_scan(kv_url, int(getattr(args, "kivotos_source_id", 1) or 1), os.environ.get("KIVOTOS_ADMIN_TOKEN", ""))
        except Exception as exc:  # noqa: BLE001
            out["kivotos_scan_error"] = str(exc)
    return out


def cmd_place(args: argparse.Namespace) -> None:
    rom = api_rom(args.rom_id)
    m_hash = re.search(r"btih:([0-9a-fA-F]{40})", rom.get("magnet") or "")
    if not m_hash:
        raise RuntimeError("El ROM no tiene infohash en el magnet")
    expected = m_hash.group(1).lower()
    qbt = load_qbt_module()
    qbt_url = resolve_qbt_url(args)
    if not qbt_url:
        raise RuntimeError("Falta URL de qBittorrent: pasa --qbt-url o define QBT_URL")
    user, password = qbt_credentials(args)
    client = qbt.QbtClient(qbt_url, username=user, password=password)
    client.login()
    t = torrent_record(client, expected)
    if t:
        files = client.torrent_files(expected)
        idx, how = pick_file_index(files, rom.get("fullPath", ""))
        if idx is None:
            raise RuntimeError(f"No encontre '{rom.get('name')}' en el torrent {expected}")
        f = next((x for x in files if x.get("index") == idx), {})
        if float(f.get("progress", 0) or 0) < 1.0 and not args.force:
            raise RuntimeError("El archivo aun no esta completo (usa --force para moverlo igual)")
        payload: dict[str, Any] = {
            "ok": True,
            "rom_id": rom["id"],
            "name": rom.get("name"),
            "hash": expected,
            "index": idx,
            "match": how,
        }
        payload["nas"] = install_in_nas(rom, client, expected, str(f.get("name", "")), args)
        if getattr(args, "keep_torrent", False):
            try:
                client.set_file_prio(expected, [idx], 0)
            except RuntimeError:
                pass
    else:
        host = find_downloaded_file(rom)
        if host is None:
            raise RuntimeError(
                f"El torrent {expected} no esta en qBittorrent y no encuentro '{rom.get('name')}' en {downloads_host_root()}"
            )
        payload = {"ok": True, "rom_id": rom["id"], "name": rom.get("name"), "hash": expected, "match": "filesystem"}
        payload["nas"] = install_in_nas(rom, None, expected, "", args, host_path=host)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    nas = payload["nas"]
    print(f"NAS: {nas.get('dest')} (movido={nas.get('moved')}) system={nas.get('system')}")
    if nas.get("kivotos_scan_error"):
        print(f"AVISO kivotos scan: {nas['kivotos_scan_error']}")


# --------------------------------------------------------------- cli


def run_self_test(as_json: bool = False) -> int:
    """Autopruebas deterministas offline para Minerva Archive (sin red externa ni qBittorrent real)."""
    import http.server
    import tempfile
    import threading

    passed: list[str] = []

    # 1. Idiomas, etiquetas, titulos y deteccion de manuales
    assert normalize_lang("español") == "es"
    assert normalize_lang("castellano") == "es"
    assert normalize_lang("jp") == "ja"
    assert tags_of("Chrono Trigger (USA) (En,Es) [1995].zip") >= {"usa", "en", "es"}
    assert title_of("Chrono Trigger (USA) (Rev 1).zip") == "chrono trigger"
    assert matches_lang("Game (Spain).zip", None, "es") is True
    assert matches_lang("Game (Japan).zip", "Japan", "es") is False
    assert is_manual({"full_path": "./No-Intro/Manuals/Game.pdf"}) is True
    assert is_manual({"full_path": "./No-Intro/SNES/Game (USA).zip"}) is False
    passed.append("lang_tags_manuals")

    # 2. Ranking y alias de plataformas
    good_row = {"name": "Chrono Trigger (USA).zip", "full_path": "./No-Intro/SNES/Chrono Trigger (USA).zip", "group": "No-Intro"}
    demo_row = {"name": "Chrono Trigger (USA) (Demo) (Proto).zip", "full_path": "./No-Intro/SNES/Chrono Trigger (USA) (Demo) (Proto).zip", "group": "No-Intro"}
    assert rank_score("Chrono Trigger", good_row) > rank_score("Chrono Trigger", demo_row)
    assert resolve_console("snes") == "Super Nintendo Entertainment System"
    assert resolve_console("ps1") == "Sony PlayStation"
    assert resolve_console("dc") == "Sega Dreamcast"
    passed.append("ranking_and_consoles")

    # 3. Seleccion de archivo dentro del torrent
    mock_files = [
        {"index": 0, "name": "Pack/Other.zip"},
        {"index": 7, "name": "Pack/No-Intro/SNES/Chrono Trigger (Spain).zip"},
    ]
    idx, how = pick_file_index(mock_files, "./No-Intro/SNES/Chrono Trigger (Spain).zip")
    assert idx == 7 and how == "path", f"Expected (7, 'path'), got {(idx, how)}"
    idx2, how2 = pick_file_index(mock_files, "./OtherPath/Chrono Trigger (Spain).zip")
    assert idx2 == 7 and how2 == "basename", f"Expected (7, 'basename'), got {(idx2, how2)}"
    idx3, how3 = pick_file_index(mock_files, "./Missing.zip")
    assert idx3 is None and how3 == "not-found"
    passed.append("pick_file_index")

    # 4. Mapeo consola -> Batocera, rutas host/contenedor y move_to_nas atomico
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        dl_root = base / "qbt_downloads"
        sub_dir = dl_root / "Pack" / "SNES"
        sub_dir.mkdir(parents=True)
        src_file = sub_dir / "Game (Spain).zip"
        src_file.write_bytes(b"rom-payload")
        roms_root = base / "roms"
        (roms_root / "snes").mkdir(parents=True)

        old_dl = os.environ.get("QBT_DOWNLOADS_DIR")
        old_ct = os.environ.get("QBT_CONTAINER_DOWNLOADS")
        try:
            os.environ["QBT_DOWNLOADS_DIR"] = str(dl_root)
            os.environ["QBT_CONTAINER_DOWNLOADS"] = "/downloads"
            mapped = container_path_to_host("/downloads/Pack/SNES/Game (Spain).zip")
            assert mapped == src_file
            assert system_for_console("Super Nintendo Entertainment System", roms_root) == "snes"
            res = move_to_nas(src_file, roms_root, "snes")
            assert res["moved"] is True
            dest_file = Path(res["dest"])
            assert dest_file.is_file() and dest_file.read_bytes() == b"rom-payload"
            assert not src_file.exists()
            assert not sub_dir.exists()
        finally:
            if old_dl is None:
                os.environ.pop("QBT_DOWNLOADS_DIR", None)
            else:
                os.environ["QBT_DOWNLOADS_DIR"] = old_dl
            if old_ct is None:
                os.environ.pop("QBT_CONTAINER_DOWNLOADS", None)
            else:
                os.environ["QBT_CONTAINER_DOWNLOADS"] = old_ct
    passed.append("paths_and_atomic_move")

    # 5. Verificacion del endpoint /rom?id=<id>&format=json y resolucion HTML de .torrent
    requested_paths: list[str] = []

    class _MockMinerva(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            requested_paths.append(self.path)
            if self.path == "/rom?id=42&format=json":
                payload = {
                    "id": 42,
                    "name": "Demo (Spain).zip",
                    "fullPath": "./No-Intro/SNES/Demo (Spain).zip",
                    "size": 1024,
                    "console": "Super Nintendo Entertainment System",
                    "region": "Spain",
                    "torrentUrl": None,
                }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())
            elif self.path == "/rom?id=42":
                html = '<html><body><a href="/assets/Minerva_Test/SNES.torrent">dl</a></body></html>'
                self.send_response(200)
                self.end_headers()
                self.wfile.write(html.encode())
            else:
                self.send_response(404)
                self.end_headers()

    global API_BASE
    old_api_base = API_BASE
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockMinerva)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        API_BASE = f"http://127.0.0.1:{port}"
        rom = api_rom(42)
        assert rom["id"] == 42 and rom["name"] == "Demo (Spain).zip"
        turl = resolve_torrent_url(rom)
        assert turl == f"{API_BASE}/assets/Minerva_Test/SNES.torrent", f"Unexpected torrent_url: {turl}"
        assert "/rom?id=42&format=json" in requested_paths
    finally:
        API_BASE = old_api_base
        server.shutdown()
        server.server_close()
    passed.append("api_rom_endpoint_and_torrent_html")

    summary = {"ok": True, "mode": "self-test", "tests_passed": passed, "count": len(passed)}
    if as_json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"SELF-TEST OK: minerva.py ({len(passed)}/{len(passed)} escenarios verificados)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Minerva Archive search + qBittorrent selective download")
    p.add_argument("--self-test", action="store_true", help="Ejecutar autopruebas deterministas offline")
    p.add_argument("--json", action="store_true", help="Salida JSON (compatible con --self-test)")
    sub = p.add_subparsers(dest="cmd", required=False)

    sp = sub.add_parser("search", help="Busca un juego por titulo, idioma, plataforma o grupo")
    sp.add_argument("game")
    sp.add_argument("--lang", help="Idioma o alias (es, en, ja, jp, fr, de, it, pt, ...)")
    sp.add_argument("--platform", help="Consola (alias o nombre: nes, snes, gba, ps1, ...)")
    sp.add_argument("--group", help="Grupo (No-Intro, Redump, TOSEC, T-En Collection, ...)")
    sp.add_argument("--limit", type=int, default=10)
    sp.add_argument("--pages", type=int, default=2, help="Paginas de 100 a recorrer por consulta")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("info", help="Ficha de un ROM por id")
    sp.add_argument("rom_id", type=int)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_info)

    nas_opts = argparse.ArgumentParser(add_help=False)
    nas_opts.add_argument("--system", help="Subcarpeta de sistema dentro de la salida (por defecto se deduce de la consola)")
    nas_opts.add_argument("--output", "--nas-roms", dest="output",
                          help="Carpeta de salida / raiz de la biblioteca de ROMs (o env MINERVA_OUTPUT_DIR, o ~/.config/minerva-archive/config.json)")
    nas_opts.add_argument("--kivotos-url", help="URL de kivotos para re-escanear (o env KIVOTOS_URL; si falta, no se escanea)")
    nas_opts.add_argument("--kivotos-source-id", type=int, default=1, help="Source id de kivotos a re-escanear")
    nas_opts.add_argument("--no-scan", action="store_true", help="No lanzar el scan de kivotos")
    nas_opts.add_argument("--keep-torrent", action="store_true", help="No quitar el torrent de qBittorrent tras moverlo al NAS")

    sp = sub.add_parser("download", parents=[nas_opts], help="Anade el torrent pausado, selecciona solo ese archivo y arranca")
    sp.add_argument("rom_id", type=int)
    sp.add_argument("--qbt-url", help="URL de qBittorrent WebUI (o env QBT_URL)")
    sp.add_argument("--user", help="Usuario qBittorrent (o env QBT_USER)")
    sp.add_argument("--pass-file", help="Fichero con la password (o env QBT_PASS)")
    sp.add_argument("--category", help="Categoria qBittorrent")
    sp.add_argument("--savepath", help="Ruta de guardado en qBittorrent")
    sp.add_argument("--start", action="store_true", help="Arrancar la descarga tras aplicar prioridades")
    sp.add_argument("--use-magnet", action="store_true", help="Forzar magnet en vez de .torrent")
    sp.add_argument("--to-nas", action="store_true", help="Esperar a que acabe, mover a la biblioteca del NAS y re-escanear kivotos")
    sp.add_argument("--wait-timeout", type=float, default=1800, help="Segundos maximos de espera con --to-nas")
    sp.add_argument("--dry-run", action="store_true", help="Resolver fuente sin tocar qBittorrent")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_download)

    sp = sub.add_parser("place", parents=[nas_opts], help="Mover al NAS un archivo ya descargado por qBittorrent y re-escanear kivotos")
    sp.add_argument("rom_id", type=int)
    sp.add_argument("--qbt-url", help="URL de qBittorrent WebUI (o env QBT_URL)")
    sp.add_argument("--user", help="Usuario qBittorrent (o env QBT_USER)")
    sp.add_argument("--pass-file", help="Fichero con la password (o env QBT_PASS)")
    sp.add_argument("--force", action="store_true", help="Mover aunque el archivo no este al 100%%")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_place)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "self_test", False):
        return run_self_test(as_json=getattr(args, "json", False))
    if not getattr(args, "cmd", None):
        parser.error("se requiere un subcomando (search, info, download, place) o --self-test")
    try:
        args.func(args)
        return 0
    except Exception as exc:  # noqa: BLE001
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
