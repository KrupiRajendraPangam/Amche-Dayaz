#!/usr/bin/env python3
"""Fill every language in frontend/src/i18n.js with Sarvam Translate.

Run from the repository root:

    SARVAM_API_KEY=... python3 scripts/translate_i18n.py

It reads the English dictionary (const EN) from frontend/src/i18n.js, keeps the
translations that already exist, and translates only the missing keys for each
of the 22 Indian languages with sarvam-translate:v1. Then it writes the STRINGS
block back into the same file, so no app code changes.

Options:
    --force            re-translate every key, replacing existing text
    --dry-run          make no API calls; fill missing keys with English
    --out PATH         write to another file instead of frontend/src/i18n.js
    --workers N        parallel requests (default 1, to stay under the translate rate limit)
    --only kok,mr      limit to these language ids

Translations are cached in scripts/.i18n-cache.json, so a rerun resumes after
an interruption and costs no extra credits for keys already done.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
I18N = REPO / "frontend" / "src" / "i18n.js"
CACHE = REPO / "scripts" / ".i18n-cache.json"
TRANSLATE_URL = "https://api.sarvam.ai/translate"
MODEL = "sarvam-translate:v1"
SOURCE = "en-IN"
# Pay-as-you-go text translation allows 60 requests a minute. One request about
# every 1.1 seconds stays under that limit.
MIN_INTERVAL = 1.1
_rate_lock = threading.Lock()
_next_request_at = 0.0

# The 22 Indian languages, in the order of frontend/src/languages.js.
# The code is the id used in i18n.js; the API code is <id>-IN, except Odia,
# which sarvam-translate accepts as od-IN (same as the backend's stored code).
LANGUAGE_IDS = [
    "kok", "mr", "hi", "bn", "ta", "te", "kn", "ml", "gu", "pa", "od", "as",
    "ur", "ne", "ks", "sd", "sa", "sat", "mni", "brx", "mai", "doi",
]

PLACEHOLDER = re.compile(r"\{[a-z]+\}")
ENTRY = re.compile(
    r"""^\s+([A-Za-z0-9_]+):\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")\s*,?\s*$"""
)
KEY_ONLY = re.compile(r"^\s+([A-Za-z0-9_]+):\s*$")
STRING_ONLY = re.compile(r"""^\s+(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")\s*,?\s*$""")
LANG_OPEN = re.compile(r"^  ([a-z]+): \{$")


def read_entry(line: str, next_line: str | None) -> tuple[str, str] | None:
    match = ENTRY.match(line)
    if match:
        raw = match.group(2) if match.group(2) is not None else match.group(3)
        return match.group(1), unescape_js(raw)
    key_only = KEY_ONLY.match(line)
    if key_only and next_line:
        value = STRING_ONLY.match(next_line)
        if value:
            raw = value.group(1) if value.group(1) is not None else value.group(2)
            return key_only.group(1), unescape_js(raw)
    return None


def unescape_js(text: str) -> str:
    return text.replace(r"\'", "'").replace(r'\"', '"').replace(r"\\", "\\")


def quote_js(text: str) -> str:
    text = text.replace("\\", "\\\\").replace("\n", "\\n")
    if "'" in text:
        return '"' + text.replace('"', '\\"') + '"'
    return "'" + text + "'"


def read_en(src: str) -> dict[str, str]:
    start = src.index("const EN = {")
    end = src.index("\n}\n", start)
    entries: dict[str, str] = {}
    lines = src[start:end].splitlines()[1:]
    index = 0
    while index < len(lines):
        parsed = read_entry(lines[index], lines[index + 1] if index + 1 < len(lines) else None)
        if parsed:
            entries[parsed[0]] = parsed[1]
            if KEY_ONLY.match(lines[index]):
                index += 1
        index += 1
    return entries


def read_strings(src: str) -> dict[str, dict[str, str]]:
    start = src.index("const STRINGS = {")
    end = src.index("\n}\n", start)
    result: dict[str, dict[str, str]] = {}
    current: str | None = None
    lines = src[start:end].splitlines()[1:]
    index = 0
    while index < len(lines):
        line = lines[index]
        opening = LANG_OPEN.match(line)
        if opening:
            current = opening.group(1)
            result[current] = {}
            index += 1
            continue
        if line.strip() == "},":
            current = None
            index += 1
            continue
        if current is None or line.strip() == "...EN,":
            index += 1
            continue
        parsed = read_entry(line, lines[index + 1] if index + 1 < len(lines) else None)
        if parsed:
            result[current][parsed[0]] = parsed[1]
            if KEY_ONLY.match(line):
                index += 1
        index += 1
    return result


def api_code(language_id: str) -> str:
    return f"{language_id}-IN"


def wait_for_turn() -> None:
    global _next_request_at
    with _rate_lock:
        now = time.monotonic()
        delay = _next_request_at - now
        if delay > 0:
            time.sleep(delay)
        _next_request_at = time.monotonic() + MIN_INTERVAL


def translate(api_key: str, text: str, target: str) -> str:
    wait_for_turn()
    body = json.dumps(
        {
            "input": text,
            "source_language_code": SOURCE,
            "target_language_code": target,
            "model": MODEL,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        TRANSLATE_URL,
        data=body,
        headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())["translated_text"].strip()


def same_placeholders(source: str, translated: str) -> bool:
    """True when each {placeholder} appears exactly as often as in the source."""
    return sorted(PLACEHOLDER.findall(source)) == sorted(PLACEHOLDER.findall(translated))


# Sarvam translates the word inside {name}, but leaves numbered markers alone.
# The plain number is the last resort, for sentences where the others get dropped.
MARKERS = ("{%d}", "<x%d>", "704%d")


def mask(text: str, marker: str) -> tuple[str, dict[str, str]]:
    """Swap each {placeholder} for a numbered marker. Returns the text and the way back."""
    restore: dict[str, str] = {}

    def swap(match: re.Match[str]) -> str:
        token = marker % (len(restore) + 1)
        restore[token] = match.group(0)
        return token

    return PLACEHOLDER.sub(swap, text), restore


def unmask(text: str, restore: dict[str, str]) -> str:
    for token, placeholder in restore.items():
        text = text.replace(token, placeholder)
    return text


def translate_checked(api_key: str, text: str, target: str, tries: int = 8) -> str | None:
    """Translate and keep the {placeholders}. Returns None when they cannot be kept."""
    rejected = 0
    for attempt in range(tries):
        masked, restore = mask(text, MARKERS[rejected % len(MARKERS)])
        try:
            translated = unmask(translate(api_key, masked, target), restore)
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                retry_after = error.headers.get("Retry-After", "")
                pause = float(retry_after) if retry_after.replace(".", "", 1).isdigit() else 20.0
                time.sleep(max(pause, 20.0 if error.code == 429 else 1.5 * (attempt + 1)))
                continue
            raise
        except urllib.error.URLError:
            if attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        if translated and same_placeholders(text, translated):
            return translated
        rejected += 1
        if rejected >= 2 * len(MARKERS):
            return None
    return None


def build_strings(
    en: dict[str, str], existing: dict[str, dict[str, str]], translations: dict[str, dict[str, str]]
) -> str:
    lines = ["const STRINGS = {", "  en: EN,"]
    for language_id in LANGUAGE_IDS:
        lines.append(f"  {language_id}: {{")
        for key, english in en.items():
            value = translations.get(language_id, {}).get(key) or existing.get(language_id, {}).get(key) or english
            lines.append(f"    {key}: {quote_js(value)},")
        lines.append("  },")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", type=Path, default=I18N)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--only", default="")
    args = parser.parse_args()

    only = [item.strip() for item in args.only.split(",") if item.strip()]
    if only:
        unknown = sorted(set(only) - set(LANGUAGE_IDS))
        if unknown:
            print(f"Unknown language ids: {', '.join(unknown)}", file=sys.stderr)
            return 2

    api_key = os.environ.get("SARVAM_API_KEY", "")
    if not api_key and not args.dry_run:
        print("Set SARVAM_API_KEY first (export SARVAM_API_KEY=...).", file=sys.stderr)
        return 2

    src = I18N.read_text(encoding="utf-8")
    en = read_en(src)
    existing = read_strings(src)
    cache: dict[str, str] = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}

    for cache_key in list(cache):
        key = cache_key.partition(":")[2]
        if key in en and not same_placeholders(en[key], cache[cache_key]):
            print(f"  {cache_key}: saved translation has wrong placeholders, translating again")
            del cache[cache_key]

    # A line that is still the English text was a fallback, so it counts as missing.
    for table in existing.values():
        for key in [key for key, value in table.items() if value == en.get(key)]:
            del table[key]

    todo: list[tuple[str, str]] = []
    for language_id in LANGUAGE_IDS:
        if only and language_id not in only:
            continue
        for key, english in en.items():
            if not args.force and existing.get(language_id, {}).get(key):
                continue
            if not args.force and cache.get(f"{language_id}:{key}"):
                continue
            todo.append((language_id, key))

    print(f"{len(en)} keys, {len(LANGUAGE_IDS)} languages, {len(todo)} calls to make")

    translations: dict[str, dict[str, str]] = {}
    for language_id in LANGUAGE_IDS:
        translations[language_id] = {}
        for key in en:
            cached = cache.get(f"{language_id}:{key}")
            if cached and not args.force:
                translations[language_id][key] = cached

    if args.dry_run:
        print("Dry run: no API calls, missing keys are filled with English.")
    elif todo:
        done = 0
        failures: list[tuple[str, str]] = []
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {
                pool.submit(translate_checked, api_key, en[key], api_code(language_id)): (language_id, key)
                for language_id, key in todo
            }
            for future in as_completed(futures):
                language_id, key = futures[future]
                done += 1
                try:
                    translated = future.result()
                except Exception as error:  # noqa: BLE001 - report and keep going
                    print(f"  {language_id} {key}: {error}", file=sys.stderr)
                    failures.append((language_id, key))
                    continue
                if translated is None:
                    print(f"  {language_id} {key}: placeholders changed, kept English", file=sys.stderr)
                    failures.append((language_id, key))
                    continue
                translations[language_id][key] = translated
                cache[f"{language_id}:{key}"] = translated
                if done % 10 == 0:
                    CACHE.parent.mkdir(parents=True, exist_ok=True)
                    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
                    print(f"  {done}/{len(todo)}")

        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
        if failures:
            print(f"{len(failures)} strings kept English; rerun to retry only those.")

    start = src.index("const STRINGS = {")
    end = src.index("\n}\n", start)
    block = build_strings(en, existing, translations)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(src[:start] + block + src[end:], encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
