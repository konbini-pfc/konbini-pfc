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
    # セブンプレミアム（サラダチキン・ゆで卵・ヨーグルトなど）
    "7premium/daily_dish": "pro", "7premium/dairy": "drink", "7premium/bread": "carb",
    "7premium/sweets_ice_cream": "sweets", "7premium/fresh": "side",
}
LAWSON = "https://www.lawson.co.jp"
LAWSON_CATS = {
    "rice": "carb", "bento": "carb", "chilledbento": "carb", "sandwich": "carb", "bakery": "carb",
    "pasta": "carb", "noodle": "carb", "sushi": "carb", "salad": "side", "select/osozai": "side",
    "soup": "side", "fry": "snack", "chukaman": "snack", "oden": "side", "dessert": "sweets",
    "chilled/index.html": "drink",
    # ローソンオリジナル（サラダチキン・たまご・乳製品・納豆など）
    "select/salad/index.html": "pro", "select/egg/index.html": "pro", "select/meat/index.html": "pro",
    "select/paste/index.html": "pro", "select/dairy/index.html": "drink", "select/liquid/index.html": "side",
    "select/cutvegetable/index.html": "side", "select/jam/index.html": "snack",
}
FAMIMA = "https://www.family.co.jp"
# 栄養成分の一覧ページ。番号は公式の並び。存在しない番号は自動でスキップ
# 栄養成分一覧ページ（掲載は一部の商品のみ）
FAMIMA_SAFETY = {"goods010": "carb", "goods020": "carb", "goods030": "carb", "goods040": "carb",
                 "goods050": "carb", "goods060": "carb", "goods070": "carb", "goods080": "side",
                 "goods090": "side", "goods100": "side", "friedfoods": "snack", "chukaman": "snack",
                 "oden": "side"}
# 商品カテゴリ一覧 → 各商品の詳細ページ。栄養成分が載っている商品だけ取り込む
FAMIMA_CATS = {"omusubi": "carb", "obento": "carb", "sushi": "carb", "sandwich": "carb", "bread": "carb",
               "noodle": "carb", "pasta": "carb", "salad": "side", "sidedishes": "side", "deli": "side",
               "chilleddaily": "pro", "friedfoods": "snack", "chukaman": "snack", "oden": "side",
               "dessert": "sweets", "baked_sweets": "sweets"}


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
        notes = P.lawson_list_notes(top)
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
                item["region"] = P.lawson_region(notes.get(link, []))  # 販売地域は一覧ページの注記にだけある
                out.append({**item, "cat": cat, "url": urljoin(LAWSON, link)})
    return out


def collect_famima(f: Fetcher, limit: int) -> list[dict]:
    out, names, prices = [], set(), {}
    # 1) 商品詳細ページ（価格あり）
    for slug, cat in FAMIMA_CATS.items():
        top = f.get(f"{FAMIMA}/goods/{slug}.html")
        if not top:
            continue
        prices.update(P.parse_famima_prices(top))
        links = P.famima_item_links(top)
        got = 0
        for link in links:
            if len(out) >= limit:
                return out
            h = f.get(urljoin(FAMIMA, link))
            item = P.parse_famima_item(h) if h else None
            if item and item["name"] not in names:
                names.add(item["name"])
                out.append({**item, "cat": cat, "url": urljoin(FAMIMA, link)})
                got += 1
        print(f"ファミマ {slug}: 一覧{len(links)}件 → 栄養成分あり{got}件")
    # 2) 栄養成分一覧ページにだけ載っている商品を補う（価格はカテゴリ一覧から照合）
    for page, cat in FAMIMA_SAFETY.items():
        h = f.get(f"{FAMIMA}/goods/safety/{page}.html")
        if not h:
            continue
        add = 0
        for it in P.parse_famima_safety(h):
            if it["name"] in names or len(out) >= limit:
                continue
            names.add(it["name"])
            it.update(cat=cat, price=prices.get(it["name"]), url=f"{FAMIMA}/goods/safety/{page}.html")
            out.append(it)
            add += 1
        print(f"ファミマ safety/{page}: 追加{add}件")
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
