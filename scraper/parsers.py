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


# ---------- 販売地域（アプリの地域フィルタで使う単位） ----------
# セブンの表記に合わせた全国の区分。region はこの単位を「、」でつないだ「売っている地域」の文字列
AREA_UNITS = ["北海道", "東北", "関東", "甲信越", "北陸", "東海", "近畿", "中国", "四国", "九州", "沖縄"]

# ローソンの注記に出てくる地域名 → AREA_UNITS（またはアプリが判定に使う県名）
_LAWSON_AREA = {
    "北海道": ["北海道"], "東北": ["東北"], "関東": ["関東"], "中部": ["甲信越", "北陸", "東海"],
    "北陸": ["北陸"], "東海": ["東海"], "近畿": ["近畿"], "関西": ["近畿"], "中四国": ["中国", "四国"],
    "中国": ["中国"], "四国": ["四国"], "九州": ["九州"], "沖縄": ["沖縄"],
}
# 地域の一部だけを指す名前（「取り扱いなし」のときは地域全体を外さない）
_LAWSON_PART = {"札幌": ["北海道"], "青森": ["東北"], "新潟": ["新潟"], "静岡": ["静岡"], "山口": ["山口"]}


def _lawson_tokens(s: str) -> list[tuple[list[str], bool]]:
    """「北海道(一部)・中部・山口県」→ [(区分, 地域全体か), ...]"""
    out = []
    for tok in re.split(r"[・、]", s):
        whole = not re.search(r"[（(]", tok)  # (一部)(新潟除く) などの但し書き付きは一部扱い
        name = re.sub(r"[（(][^）)]*[）)]", "", tok).strip()
        name = re.sub(r"(地域|県|府|都)$", "", name)
        if name in _LAWSON_AREA:
            out.append((_LAWSON_AREA[name], whole))
        elif name in _LAWSON_PART:
            out.append((_LAWSON_PART[name], False))
    return out


def lawson_region(notes: list[str]) -> str | None:
    """一覧ページの注記から販売地域を作る。全国なら None。

    ※沖縄地域のローソンではお取り扱いしておりません。      → 沖縄以外
    ※北海道・東北・関東地域のローソンのみのお取り扱いとなります。 → その3地域
    ナチュラルローソンだけの話・仕様や価格の違い・「(一部)」は売っている扱い（迷ったら表示する側に倒す）
    """
    only, excluded = None, set()
    for note in notes:
        m = re.search(r"※(.+?)のローソン(?:、ナチュラルローソン)?のみのお取り扱い", note)
        if m:
            only = (only or []) + [u for units, _ in _lawson_tokens(m.group(1)) for u in units]
            continue
        m = re.search(r"※(.+?)地域のローソン(?:、ナチュラルローソン)?ではお取り扱いしておりません", note)
        if m:
            excluded |= {u for units, whole in _lawson_tokens(m.group(1)) if whole for u in units}
    if only:
        areas = list(dict.fromkeys(only))
    else:
        areas = AREA_UNITS
    areas = [a for a in areas if a not in excluded]
    if not areas or areas == AREA_UNITS:
        return None
    return "、".join(areas)


# ---------- ローソン ----------
def lawson_item_links(html: str) -> list[str]:
    return sorted(set(re.findall(r'href="(/recommend/original/detail/[0-9_]+\.html)"', html)))


def lawson_list_notes(html: str) -> dict[str, list[str]]:
    """一覧ページの各商品（リンク）に付いている「※〜」の注記。販売地域は詳細ページに無くここにだけある。"""
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, list[str]] = {}
    for a in soup.find_all("a", href=re.compile(r"^/recommend/original/detail/[0-9_]+\.html$")):
        notes = [li.get_text(strip=True) for box in a.select(".smalltxt") for li in box.find_all("li")]
        out.setdefault(a["href"], [])
        out[a["href"]] += [n for n in notes if n not in out[a["href"]]]
    return out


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
    # 「対象地域」の on/off タグ（テキストには出ないのでHTMLから）。商品と同じ順に並んでいる
    areas = [famima_region_tags(dd.select('[class*="ly-mod-tag-area-"]'), "ly-mod-tag-area-on")
             for dd in BeautifulSoup(html, "html.parser").select("dd.agn_goods_area")]
    if len(areas) == len(items):
        for it, reg in zip(items, areas):
            it["region"] = reg
    return items


def famima_region_tags(tags, on_class: str) -> str | None:
    """発売地域のタグ一覧 → 売っている地域を「、」でつないだ文字列。全地域なら None。"""
    names, on = [], []
    for t in tags:
        name = t.get_text(strip=True)
        if not name:
            continue
        names.append(name)
        if on_class in t.get("class", []):
            on.append(name)
    if not on or len(on) == len(names):
        return None
    return "、".join(on)


def parse_famima_region(html: str) -> str | None:
    """詳細ページ上部の「発売地域」（売っている地域は ly-reg-tag、売っていない地域は ly-reg-tag-none）。"""
    box = BeautifulSoup(html, "html.parser").select_one(".ly-ttl-icn-area")
    if not box:
        return None
    tags = [p for p in box.find_all("p")
            if not set(p.get("class", [])) & {"ly-reg-tag-end", "ly-reg-tag-soon"}]
    return famima_region_tags(tags, "ly-reg-tag")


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
    if "ly-ttl-icn-area" in html:  # 上部の「発売地域」を優先（無ければ栄養表の「対象地域」）
        item["region"] = parse_famima_region(html)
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
