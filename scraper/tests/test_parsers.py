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


# ---------- 販売地域 ----------
LAWSON_LIST = """<ul>
<li><a href="/recommend/original/detail/1527632_1996.html"><p class="ttl">いくら醤油漬</p>
<p class="price"><span>322</span><span>円(税込)</span></p>
<div class="smalltxt"><ul><li>※沖縄地域のローソン、ナチュラルローソンではお取り扱いしておりません。</li><li>※熱量表示は関東地域のものを掲載しております。</li></ul></div></a></li>
<li><a href="/recommend/original/detail/1507092_1996.html"><p class="ttl">焼さけハラミ</p></a></li>
<li><a href="/recommend/original/detail/1534457_1996.html"><p class="ttl">きのこごはん</p>
<div class="smalltxt"><ul><li>※ナチュラルローソンではお取り扱いしておりません。</li></ul></div></a></li>
</ul>"""


def test_lawson_list_notes():
    notes = P.lawson_list_notes(LAWSON_LIST)
    assert notes["/recommend/original/detail/1527632_1996.html"][0].startswith("※沖縄地域のローソン")
    assert notes["/recommend/original/detail/1507092_1996.html"] == []
    assert P.lawson_region(notes["/recommend/original/detail/1527632_1996.html"]) == \
        "北海道、東北、関東、甲信越、北陸、東海、近畿、中国、四国、九州"
    # ナチュラルローソンだけの話は、普通のローソンでは売っているので全国扱い
    assert P.lawson_region(notes["/recommend/original/detail/1534457_1996.html"]) is None


def test_lawson_region():
    R = P.lawson_region
    assert R([]) is None
    assert R(["※沖縄地域では商品仕様と価格が異なります。"]) is None
    assert R(["※北海道・東北・関東地域のローソンのみのお取り扱いとなります。"]) == "北海道、東北、関東"
    assert R(["※中部・近畿・中四国地域のローソンのみのお取り扱いとなります。"]) == "甲信越、北陸、東海、近畿、中国、四国"
    assert R(["※関東・中部・近畿・九州地域・山口県のローソン、ナチュラルローソンのみのお取り扱いとなります。"]) == \
        "関東、甲信越、北陸、東海、近畿、九州、山口"
    # 「(一部)」や県だけの除外は、地域全体を外さない
    assert R(["※北海道(一部)地域のローソンではお取り扱いしておりません。"]) is None
    assert R(["※北海道(一部)・近畿・九州・沖縄地域のローソンではお取り扱いしておりません。"]) == \
        "北海道、東北、関東、甲信越、北陸、東海、中国、四国"
    assert R(["※東北・新潟地域のローソンではお取り扱いしておりません。"]) == \
        "北海道、関東、甲信越、北陸、東海、近畿、中国、四国、九州、沖縄"


FAMIMA_DETAIL_AREA = """<html><head><title>ごちむすび いくらと鮭｜商品情報｜ファミリーマート</title></head><body>
<div class="ly-ttl-icn-area"><p class="ly-reg-tag ly-reg-tag-soon">予告</p><p class="ly-reg-tag ly-reg-tag-end">発売地域</p>
<p class="ly-reg-tag ">北海道</p><p class="ly-reg-tag ">東北</p><p class="ly-reg-tag ">関東</p><p class="ly-reg-tag ">東海</p>
<p class="ly-reg-tag ">北陸</p><p class="ly-reg-tag ">関西</p><p class="ly-reg-tag ">中国・四国</p><p class="ly-reg-tag ">九州</p>
<p class="ly-reg-tag-none ">沖縄</p></div><h1>ごちむすび いくらと鮭</h1></body></html>"""

FAMIMA_SAFETY_AREA = """<ul><li><p class="name">具だくさん！炙り焼鶏つくね</p><dl><dt class="areaT">対象地域</dt>
<dd class="agn_goods_area"><ul><li class="ly-mod-tag ly-mod-tag-area-off">北海道</li><li class="ly-mod-tag ly-mod-tag-area-on"><em>関東</em></li>
<li class="ly-mod-tag ly-mod-tag-area-off">沖縄</li></ul></dd></dl>
<table><tr><th>熱量<br>(kcal)</th><th>たんぱく質<br>(g)</th><th>脂質<br>(g)</th><th>炭水化物<br>(g)</th><th>食塩相当量<br>(g)</th></tr>
<tr><td>200</td><td>8.0</td><td>5.0</td><td>30.0</td><td>1.5</td></tr></table></li>
<li><p class="name">塩おむすび</p><dl><dt class="areaT">対象地域</dt>
<dd class="agn_goods_area"><ul><li class="ly-mod-tag ly-mod-tag-area-on"><em>北海道</em></li><li class="ly-mod-tag ly-mod-tag-area-on"><em>関東</em></li>
<li class="ly-mod-tag ly-mod-tag-area-on"><em>沖縄</em></li></ul></dd></dl>
<table><tr><th>熱量<br>(kcal)</th><th>たんぱく質<br>(g)</th><th>脂質<br>(g)</th><th>炭水化物<br>(g)</th><th>食塩相当量<br>(g)</th></tr>
<tr><td>170</td><td>3.0</td><td>1.0</td><td>38.0</td><td>1.0</td></tr></table></li></ul>"""


def test_famima_region():
    assert P.parse_famima_region(FAMIMA_DETAIL_AREA) == "北海道、東北、関東、東海、北陸、関西、中国・四国、九州"
    all_on = FAMIMA_DETAIL_AREA.replace("ly-reg-tag-none", "ly-reg-tag")
    assert P.parse_famima_region(all_on) is None  # 全地域で発売 → 全国扱い
    assert [(i["name"], i["region"]) for i in P.parse_famima_safety(FAMIMA_SAFETY_AREA)] == \
        [("具だくさん！炙り焼鶏つくね", "関東"), ("塩おむすび", None)]
