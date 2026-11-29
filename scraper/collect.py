"""週1回、各社公式サイトから商品の栄養成分を集めて data/products.json を作る。

使い方:  python scraper/collect.py --out data/products.json
         python scraper/collect.py --only lawson --limit 30   # 動作確認用

方針:
- robots.txt を守り、1秒以上の間隔をあけて取得する
- 取れた件数が前回の半分を下回ったら上書きせず失敗扱いにする（サイト改修の検知）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.robotparser
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin

import requests

sys.path.insert(0, str(Path(__file__).parent))
import parsers as P  # noqa: E402

UA = "konbini-pfc-bot/0.1 (+weekly nutrition index; contact: set CONTACT env)"
DELAY = 1.2

SEVEN = "https://www.sej.co.jp"
SEVEN_CATS = {  # 公式のカテゴリページ → アプリ内分類。存在しないページは自動でスキップ
    "onigiri": "carb", "bento": "carb", "sandwich": "carb", "bread": "carb", "men": "carb",
    "pasta": "carb", "sushi": "carb", "salad": "side", "dailydish": "side", "soup": "side",
    "hotsnack": "snack", "oden": "side", "chukaman": "snack", "sweets": "sweets",
}
LAWSON = "https://www.lawson.co.jp"
LAWSON_CATS = {
    "rice": "carb", "bento": "carb", "chilledbento": "carb", "sandwich": "carb", "bakery": "carb",
    "pasta": "carb", "noodle": "carb", "sushi": "carb", "salad": "side", "select/osozai": "side",
    "soup": "side", "fry": "snack", "chukaman": "snack", "oden": "side", "dessert": "sweets",
    "chilled/index.html": "drink",
}
FAMIMA = "https://www.family.co.jp"
# 栄養成分の一覧ページ。番号は公式の並び。存在しない番号は自動でスキップ
FAMIMA_SAFETY = {f"goods{n:03d}": None for n in range(10, 210, 10)}
FAMIMA_SAFETY["friedfoods"] = "snack"
FAMIMA_SAFETY_CAT = {"goods010": "carb", "goods020": "carb", "goods030": "carb", "goods040": "carb",
                     "goods050": "carb", "goods060": "carb", "goods070": "carb", "goods080": "side",
                     "goods090": "side", "goods100": "side", "goods110": "snack"}
FAMIMA_PRICE_PAGES = ["omusubi", "obento", "sushi", "sandwich", "bread", "noodle", "pasta", "salad",
                      "sidedishes", "deli", "friedfoods", "chukaman", "chilleddaily", "dessert"]


class Fetcher:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self.last = 0.0
        self.count = 0

    def allowed(self, url: str) -> bool:
        base = "/".join(url.split("/")[:3])
        if base not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.s.get(base + "/robots.txt", timeout=20)
                rp.parse(r.text.splitlines() if r.ok else [])
            except requests.RequestException:
                rp.parse([])
            self.robots[base] = rp
        return self.robots[base].can_fetch(UA, url)

    def get(self, url: str) -> str | None:
        if not self.allowed(url):
            print(f"  robots.txtで不許可: {url}")
            return None
        wait = DELAY - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()
        self.count += 1
        try:
            r = self.s.get(url, timeout=30)
        except requests.RequestException as e:
            print(f"  取得失敗: {url} ({e})")
            return None
        if r.status_code != 200:
            print(f"  HTTP {r.status_code}: {url}")
            return None
        r.encoding = r.apparent_encoding if r.encoding in (None, "ISO-8859-1") else r.encoding
        return r.text


def collect_seven(f: Fetcher, limit: int) -> list[dict]:
    out, seen = [], set()
    for slug, cat in SEVEN_CATS.items():
        top = f.get(f"{SEVEN}/products/a/{slug}/")
        if not top:
            continue
        pages = [top] + [h for h in (f.get(urljoin(SEVEN, c)) for c in P.seven_cat_links(top)) if h]
        links = sorted({l for h in pages for l in P.seven_item_links(h)})
        print(f"セブン {slug}: {len(links)}件")
        for link in links:
            if len(out) >= limit:
                return out
            if link in seen:
                continue
            seen.add(link)
            h = f.get(urljoin(SEVEN, link))
            item = P.parse_seven_item(h) if h else None
            if item:
                out.append({**item, "cat": cat, "url": urljoin(SEVEN, link)})
    return out


def collect_lawson(f: Fetcher, limit: int) -> list[dict]:
    out, seen = [], set()
    for slug, cat in LAWSON_CATS.items():
        path = slug if slug.endswith(".html") else slug + "/"
        top = f.get(f"{LAWSON}/recommend/original/{path}")
        if not top:
            continue
        links = P.lawson_item_links(top)
        print(f"ローソン {slug}: {len(links)}件")
        for link in links:
            if len(out) >= limit:
                return out
            if link in seen:
                continue
            seen.add(link)
            h = f.get(urljoin(LAWSON, link))
            item = P.parse_lawson_item(h) if h else None
            if item:
                out.append({**item, "cat": cat, "url": urljoin(LAWSON, link)})
    return out


def collect_famima(f: Fetcher, limit: int) -> list[dict]:
    prices: dict[str, int] = {}
    for page in FAMIMA_PRICE_PAGES:
        h = f.get(f"{FAMIMA}/goods/{page}.html")
        if h:
            prices.update(P.parse_famima_prices(h))
    out = []
    for page, cat in FAMIMA_SAFETY.items():
        h = f.get(f"{FAMIMA}/goods/safety/{page}.html")
        if not h:
            continue
        items = P.parse_famima_safety(h)
        print(f"ファミマ {page}: {len(items)}件")
        for it in items:
            it["cat"] = cat or FAMIMA_SAFETY_CAT.get(page, "side")
            it["price"] = prices.get(it["name"])
            it["url"] = f"{FAMIMA}/goods/safety/{page}.html"
            out.append(it)
            if len(out) >= limit:
                return out
    return out


def dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        key = (it["name"], it["p"], it["f"], it["c"])
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    for i, it in enumerate(out):
        it["id"] = i
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/products.json")
    ap.add_argument("--only", choices=["seven", "lawson", "famima"])
    ap.add_argument("--limit", type=int, default=3000, help="1社あたりの上限件数")
    a = ap.parse_args()

    f = Fetcher()
    jobs = {"seven": collect_seven, "lawson": collect_lawson, "famima": collect_famima}
    out_path = Path(a.out)
    prev = json.loads(out_path.read_text("utf-8")) if out_path.exists() else {"stores": {}}
    stores = dict(prev.get("stores", {})) if not prev.get("sample") else {}

    failed = []
    for key, fn in jobs.items():
        if a.only and key != a.only:
            continue
        items = dedupe(fn(f, a.limit))
        before = len(prev.get("stores", {}).get(key, [])) if not prev.get("sample") else 0
        if not items or (before and len(items) < before * 0.5):
            print(f"!! {key}: {len(items)}件（前回{before}件）。サイト構造が変わった可能性があるので前回データを残します")
            failed.append(key)
            continue
        stores[key] = items

    jst = timezone(timedelta(hours=9))
    data = {"updated": datetime.now(jst).isoformat(timespec="minutes"), "sample": False,
            "source": "各社公式サイトの栄養成分表示", "stores": stores}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"保存: {out_path}  " + ", ".join(f"{k}={len(v)}" for k, v in stores.items()) + f"  リクエスト{f.count}回")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
