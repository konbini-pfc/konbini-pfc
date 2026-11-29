"""公式サイトで確認したページの構造を再現した小さなHTMLでパーサーを検証する。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import parsers as P  # noqa: E402

SEVEN_ITEM = """<html><head><title>揚げ鶏｜セブン‐イレブン</title></head><body>
<h1>揚げ鶏</h1><div class="item_price"><p>232円（税込250.56円）</p></div>
<div class="item_region"><p>販売地域：全国</p></div>
<table><tr><th>栄養成分</th><td>熱量：175kcal、たんぱく質：13.4g、脂質：10.1g、炭水化物：7.8g（糖質：7.5g、食物繊維：0.3g）、食塩相当量：1g</td></tr></table>
</body></html>"""

SEVEN_LIST = """<a href="/products/a/item/042295/">味付のり</a><a href="/products/a/item/042295/"></a>
<a href="/products/a/item/041159/">明太子</a><a href="/products/a/cat/010010010000000/">ラインナップを見る</a>"""

LAWSON_ITEM = """<html><head><title>塩にぎり｜ローソン公式サイト</title></head><body>
<h2>塩にぎり</h2><dl><dt>ローソン標準価格</dt><dd>149円(税込)</dd></dl>
<h3>栄養成分【1包装当たり】</h3><ul>
<li><dl><dt>熱量</dt><dd>173kcal</dd></dl></li><li><dl><dt>たんぱく質</dt><dd>2.9g</dd></dl></li>
<li><dl><dt>脂質</dt><dd>0.9g</dd></dl></li>
<li><dl><dt>炭水化物</dt><dd>38.7g</dd></dl><ul><li><dl><dt>―糖質</dt><dd>37.8g</dd></dl></li></ul></li>
<li><dl><dt>食塩相当量</dt><dd>0.70g</dd></dl></li></ul>
<h2>おにぎり その他の商品</h2><a href="/recommend/original/detail/1534458_1996.html"><p>203円(税込)</p></a>
</body></html>"""

FAMIMA_SAFETY = """<html><body><ul>
<li><p>ファミチキ(ファミマ味)</p><p>対象地域</p><ul><li>北海道</li><li>沖縄</li></ul>
<table><tr><th>熱量<br>(kcal)</th><th>たんぱく質<br>(g)</th><th>脂質<br>(g)</th><th>炭水化物<br>(g)</th><th>食塩相当量<br>(g)</th></tr>
<tr><td>241.1</td><td>14.7</td><td>13.1</td><td>16.1</td><td>1.7</td></tr></table></li>
<li><p>【関東の一部】肉たっぷり 7種具材の豚汁</p><p>対象地域</p><ul><li>関東</li></ul><p>※一部店舗での取り扱いです。</p>
<table><tr><th>熱量<br>(kcal)</th><th>たんぱく質<br>(g)</th><th>脂質<br>(g)</th><th>炭水化物<br>(g)</th><th>食塩相当量<br>(g)</th></tr>
<tr><td>304.00</td><td>12.80</td><td>8.20</td><td>46.40</td><td>2.70</td></tr></table></li>
</ul></body></html>"""

FAMIMA_LIST = """<ul><li><p>ファミチキ(ファミマ味)</p><p>220円(税込237円)</p></li>
<li><p>コールスローサラダ</p><p>※北海道では仕様が異なります。</p><p>230円(税込248円)</p></li></ul>"""


def test_seven_item():
    it = P.parse_seven_item(SEVEN_ITEM)
    assert it == {"name": "揚げ鶏", "kcal": 175, "p": 13.4, "f": 10.1, "c": 7.8, "salt": 1.0,
                  "price": 250, "region": "全国"}


def test_seven_links():
    assert P.seven_item_links(SEVEN_LIST) == ["/products/a/item/041159/", "/products/a/item/042295/"]
    assert P.seven_cat_links(SEVEN_LIST) == ["/products/a/cat/010010010000000/"]


def test_lawson_item():
    it = P.parse_lawson_item(LAWSON_ITEM)
    assert (it["name"], it["kcal"], it["p"], it["f"], it["c"], it["salt"], it["price"]) == \
        ("塩にぎり", 173, 2.9, 0.9, 38.7, 0.7, 149)
    assert it["per"] is None
    per100 = LAWSON_ITEM.replace("【1包装当たり】", "【100g当たり】")
    assert P.parse_lawson_item(per100)["per"] == "100g当たり"
    assert P.lawson_item_links(LAWSON_ITEM) == ["/recommend/original/detail/1534458_1996.html"]


def test_famima_safety():
    items = P.parse_famima_safety(FAMIMA_SAFETY)
    assert [(i["name"], i["p"], i["f"], i["c"], i["salt"]) for i in items] == [
        ("ファミチキ(ファミマ味)", 14.7, 13.1, 16.1, 1.7),
        ("肉たっぷり 7種具材の豚汁", 12.8, 8.2, 46.4, 2.7),
    ]


def test_famima_prices():
    assert P.parse_famima_prices(FAMIMA_LIST) == {"ファミチキ(ファミマ味)": 237, "コールスローサラダ": 248}


def test_missing_nutrition_returns_none():
    assert P.parse_seven_item("<title>x</title><p>栄養成分の記載なし</p>") is None


FAMIMA_DETAIL = """<html><head><title>コールスローサラダ ｜商品情報｜ファミリーマート</title></head><body>
<p>発売地域</p><p>北海道</p><h1>コールスローサラダ</h1>
<p>ファミリーマート通常価格</p><p><span>230円（税込248円）</span></p>
<div class="modal"><p>アレルゲン・栄養成分</p><ul><li><p>コールスローサラダ</p><dl><dt>対象地域</dt><dd><ul><li>北海道</li></ul></dd></dl>
<table><tr><th>熱量<br>（kcal）</th><th>たんぱく質<br>（g）</th><th>脂質<br>（g）</th><th>炭水化物<br>（g）</th><th>食塩相当量<br>（g）</th></tr>
<tr><td>123</td><td>1.6</td><td>9.3</td><td>9.4</td><td>1.40</td></tr></table></li></ul></div>
<ul><li><a href="https://www.family.co.jp/goods/chilleddaily/2230344.html"><p>227円 （税込245円）</p></a></li></ul>
</body></html>"""

FAMIMA_DETAIL_NO_NUTRITION = """<html><head><title>半熟ゆでたまご　2個入 ｜商品情報｜ファミリーマート</title></head>
<body><h1>半熟ゆでたまご　2個入</h1><p>196円（税込211円）</p></body></html>"""

FAMIMA_CAT = """<a href="https://www.family.co.jp/goods/chilleddaily/2540139.html"><p>半熟ゆでたまご 2個入</p><p>196円 （税込211円）</p></a>
<a href="/goods/omusubi/0411622.html">x</a><a href="https://www.family.co.jp/goods/safety.html">x</a>"""


def test_famima_item():
    it = P.parse_famima_item(FAMIMA_DETAIL)
    assert (it["name"], it["kcal"], it["p"], it["f"], it["c"], it["salt"], it["price"]) == \
        ("コールスローサラダ", 123, 1.6, 9.3, 9.4, 1.4, 248)
    assert P.parse_famima_item(FAMIMA_DETAIL_NO_NUTRITION) is None


def test_famima_links():
    assert P.famima_item_links(FAMIMA_CAT) == ["/goods/chilleddaily/2540139.html", "/goods/omusubi/0411622.html"]
    assert P.parse_famima_prices(FAMIMA_CAT) == {"半熟ゆでたまご 2個入": 211}
