#!/usr/bin/env python3
"""Fetch Delta Force (China server) ammo prices from Orzice into data.json.

Stdlib only. Mirrors the parsing logic that used to run in the browser
(parsePage / caliberOf / validate in index.html): same fields, same
back-calculation fix-up, same anomaly flagging.

Writes {fetchedAt, source, ammo:[...]} atomically, and only on success:
if fewer than MIN_ITEMS items parse, exits non-zero and leaves any
existing data.json untouched.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

SOURCE = "https://orzice.com/v/ammo"
MIN_ITEMS = 50
MAX_PAGES = 15
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 delta-ammo-dashboard"
)


class TableParser(HTMLParser):
    """Collect table rows as lists of cell texts (td only, like the JS)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag == "td" and self._row is not None:
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag == "td" and self._cell is not None and self._row is not None:
            self._row.append("".join(self._cell))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
            self._cell = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def num_from(text):
    if not text:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(text).replace(",", ""))
    if not m:
        return None
    value = float(m.group(0))
    return int(value) if value == int(value) else value


_CALIBER_RE = re.compile(
    r"^(\d+(?:\.\d+)?x\d+(?:\.\d+)?mm|\.\d+\s?(?:ACP|Magnum|BLK|AE)?"
    r"|12\s?Gauge|\d+(?:\.\d+)?mm)",
    re.IGNORECASE,
)


def caliber_of(name):
    m = _CALIBER_RE.match(name)
    if m:
        return re.sub(r"\s+", " ", m.group(1))
    return name.split()[0] if name.split() else name


def parse_page(html):
    parser = TableParser()
    parser.feed(html)
    out = []
    for cells in parser.rows:
        if len(cells) < 10:
            continue
        name_raw = re.sub(r"\s+", " ", cells[0]).strip()
        name = re.sub(r"推荐方式.*$", "", name_raw).strip()
        if not name:
            continue
        price = num_from(cells[2])
        today = num_from(cells[3])
        p3, c3 = num_from(cells[4]), num_from(cells[5])
        p7, c7 = num_from(cells[6]), num_from(cells[7])
        p30, c30 = num_from(cells[8]), num_from(cells[9])
        fixed = False

        def validate(p, c):
            nonlocal fixed
            if price and price > 0 and p and p > 0:
                real = (price / p - 1) * 100
                if c is None or abs(real - c) > 0.6:
                    fixed = True
                    return real
            return c

        c3 = validate(p3, c3)
        c7 = validate(p7, c7)
        c30 = validate(p30, c30)
        anomaly = not (price and price > 0) or any(
            v is not None and abs(v) > 150 for v in (today, c3, c7, c30)
        )
        out.append(
            {
                "name": name,
                "caliber": caliber_of(name),
                "price": price,
                "today": today,
                "p3": p3,
                "c3": c3,
                "p7": p7,
                "c7": c7,
                "p30": p30,
                "c30": c30,
                "fixed": fixed,
                "anomaly": anomaly,
            }
        )
    return out


def fetch_page(page, retries=3, timeout=20):
    url = f"{SOURCE}?p={page}"
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                html = resp.read().decode("utf-8", errors="replace")
            if "当前价格" not in html and "交易行上架" not in html:
                raise ValueError("unexpected content (no price table markers)")
            return html
        except (urllib.error.URLError, TimeoutError, ValueError) as err:
            last_err = err
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"page {page} failed after {retries} attempts: {last_err}")


def fetch_all():
    seen = {}
    ammo = []
    for page in range(1, MAX_PAGES + 1):
        try:
            items = parse_page(fetch_page(page))
        except RuntimeError:
            if page == 1 or len(ammo) < MIN_ITEMS:
                raise
            print(f"warning: page {page} failed, stopping with {len(ammo)} items",
                  file=sys.stderr)
            break
        added = 0
        for item in items:
            if item["name"] not in seen:
                seen[item["name"]] = True
                ammo.append(item)
                added += 1
        print(f"page {page}: {len(items)} rows, {added} new, total {len(ammo)}")
        if not items or added == 0:
            break
    return ammo


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--output",
        default=str(Path(__file__).resolve().parents[1] / "data.json"),
        help="where to write data.json (default: repo root)",
    )
    args = ap.parse_args()

    ammo = fetch_all()
    if len(ammo) < MIN_ITEMS:
        print(
            f"error: only {len(ammo)} items parsed (< {MIN_ITEMS}); "
            "refusing to overwrite data.json",
            file=sys.stderr,
        )
        return 1

    payload = {
        "fetchedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": SOURCE,
        "ammo": ammo,
    }
    out = Path(args.output)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    tmp.replace(out)
    print(f"wrote {out} with {len(ammo)} items at {payload['fetchedAt']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
