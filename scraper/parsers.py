"""各社公式サイトのHTMLから栄養成分を取り出すパーサー。

ネットワークに触れない純粋な関数だけを置く（テストしやすくするため）。
サイトの見た目が変わっても壊れにくいよう、CSSセレクタではなく
「熱量」「たんぱく質」などのラベルと数値の並びをテキストから拾う。
"""
from __future__ import annotations

import re
from bs4 import BeautifulSoup

NUM = r"([0-9]+(?:\.[0-9]+)?)"
SEP = r"[\s：:]*"


def _text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    return soup.get_text("\n")


def _title(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    t = soup.title.get_text(strip=True) if soup.title else ""
    return re.split(r"[｜|]", t)[0].strip()


def parse_nutrition_text(text: str) -> dict | None:
    """「熱量：175kcal、たんぱく質：13.4g…」形式・縦並び形式の両方に対応。"""
    t = re.sub(r"[ \t　]+", " ", text)
    pats = {
        "kcal": rf"(?:熱量|エネルギー){SEP}{NUM}\s*kcal",
        "p": rf"たんぱく質{SEP}{NUM}\s*g",
        "f": rf"脂質{SEP}{NUM}\s*g",
        "c": rf"炭水化物{SEP}{NUM}\s*g",
        "salt": rf"食塩相当量{SEP}{NUM}\s*g",
    }
    out = {}
    for k, pat in pats.items():
        m = re.search(pat, t)
        if m:
            out[k] = float(m.group(1))
    if not all(k in out for k in ("p", "f", "c")):
        return None
    out.setdefault("kcal", round(out["p"] * 4 + out["f"] * 9 + out["c"] * 4))
    out.setdefault("salt", None)
    return out


def parse_price(text: str) -> int | None:
    """税込価格（円, 切り捨て）を返す。"""
    m = re.search(r"税込\s*([0-9,]+(?:\.[0-9]+)?)\s*円", text)  # 232円（税込250.56円）
    if not m:
        m = re.search(r"([0-9,]+)\s*円\s*[（(]\s*税込\s*[)）]", text)  # 149円(税込)
    if not m:
        return None
    return int(float(m.group(1).replace(",", "")))


def parse_region(text: str) -> str | None:
    m = re.search(r"販売地域\s*[：:]\s*([^\n]+)", text)
    return m.group(1).strip() if m else None


# ---------- セブン-イレブン ----------
def seven_item_links(html: str) -> list[str]:
    return sorted(set(re.findall(r'href="(/products/a/item/\d+/)"', html)))


def seven_cat_links(html: str) -> list[str]:
    return sorted(set(re.findall(r'href="(/products/a/cat/\d+/(?:[^"]*)?)"', html)))


def parse_seven_item(html: str) -> dict | None:
    text = _text(html)
    n = parse_nutrition_text(text)
    if not n:
        return None
    return {"name": _title(html), **n, "price": parse_price(text), "region": parse_region(text)}


# ---------- ローソン ----------
def lawson_item_links(html: str) -> list[str]:
    return sorted(set(re.findall(r'href="(/recommend/original/detail/[0-9_]+\.html)"', html)))


def parse_lawson_item(html: str) -> dict | None:
    text = _text(html)
    # 栄養成分ブロック以降だけを見る（関連商品の価格を拾わないため価格は先に取る）
    price = parse_price(text.split("栄養成分")[0]) or parse_price(text)
    n = parse_nutrition_text(text)
    if not n:
        return None
    m = re.search(r"栄養成分\s*【([^】]+)】", text)
    per = m.group(1).strip() if m else None
    if per and re.match(r"1(包装|食|パック|カップ|個|本)", per):
        per = None  # 1つ買えばこの数値、という標準ケースは表示しない（100g当たり・1枚当たりなどだけ残す）
    return {"name": _title(html), **n, "price": price, "region": None, "per": per}


# ---------- ファミリーマート ----------
def parse_famima_safety(html: str) -> list[dict]:
    """/goods/safety/goodsXXX.html の一覧ページ（1ページに全商品の栄養成分がある）。"""
    lines = [l.strip() for l in _text(html).split("\n")]
    lines = [l for l in lines if l]
    items, i = [], 0
    while i < len(lines):
        if lines[i] == "対象地域" and i > 0:
            name = lines[i - 1]
            j = i + 1
            while j < len(lines) and not lines[j].startswith("食塩相当量"):
                j += 1
            # 見出しの「(g)」を飛ばして、続く5つの数値を拾う
            nums, k = [], j + 1
            while k < len(lines) and len(nums) < 5 and k < j + 15:
                for tok in lines[k].split():
                    if re.fullmatch(NUM, tok):
                        nums.append(float(tok))
                k += 1
            if len(nums) == 5:
                kcal, p, f, c, salt = nums
                items.append({"name": re.sub(r"^【[^】]*】", "", name).strip(), "kcal": kcal,
                              "p": p, "f": f, "c": c, "salt": salt, "price": None, "region": None})
            i = k
        else:
            i += 1
    return items


def famima_item_links(html: str) -> list[str]:
    """カテゴリ一覧ページから商品詳細ページのパス（/goods/<カテゴリ>/<7桁>.html）。"""
    found = re.findall(r'href="(?:https://www\.family\.co\.jp)?(/goods/[a-z_]+/\d{7}\.html)"', html)
    return sorted(set(found))


def parse_famima_item(html: str) -> dict | None:
    """商品詳細ページ。栄養成分の表があるページだけ値を返す（無い商品も多い）。"""
    rows = parse_famima_safety(html)
    if not rows:
        return None
    text = _text(html)
    item = dict(rows[0])
    item["name"] = re.sub(r"\s+", " ", _title(html)).strip() or item["name"]
    item["price"] = parse_price(text)
    return item


def parse_famima_prices(html: str) -> dict[str, int]:
    """カテゴリ一覧ページから 商品名 -> 税込価格。"""
    lines = [l.strip() for l in _text(html).split("\n") if l.strip()]
    out = {}
    for i, l in enumerate(lines):
        m = re.search(r"税込\s*([0-9,]+)\s*円", l)
        if m and i > 0:
            # 価格行の直前にある、価格・注記でない行を商品名とみなす
            for back in range(1, 4):
                cand = lines[i - back]
                if "円" not in cand and not cand.startswith("※") and len(cand) < 60:
                    out.setdefault(cand, int(m.group(1).replace(",", "")))
                    break
    return out
