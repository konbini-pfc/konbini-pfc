# コンビニPFCマッチ

> 開発の経緯・決定事項・残りの課題は [CLAUDE.md](CLAUDE.md) にまとめています。

残りのP・F・C（g）を入れると、セブン‐イレブン／ローソン／ファミリーマートの商品から近い組み合わせ（1〜4品）を探すWebアプリ。

## 構成
```
index.html                 アプリ本体（1ファイル。data/products.json を読み込む）
data/products.json         商品データ（今はサンプル。週1回の自動更新で実データに置き換わる）
scraper/collect.py         各社公式サイトから栄養成分を集めるスクリプト
scraper/parsers.py         HTMLから数値を取り出す処理
scraper/tests/             パーサーのテスト（pytest）
scraper/make_sample.py     サンプルデータの生成
.github/workflows/update-data.yml  毎週月曜3:17（日本時間）に自動実行
```

## 週1回の自動更新を動かす手順
1. このフォルダをGitHubのリポジトリにアップロードする
2. リポジトリの Settings → Actions → General で「Read and write permissions」をオンにする
3. Actions タブ →「商品データの週次更新」→「Run workflow」で1回手動実行し、`data/products.json` が更新されるか確認する
4. 公開は GitHub Pages / Cloudflare Pages / Vercel のどれでもよい（静的ファイルだけで動く）

手元で試す場合:
```
pip install -r scraper/requirements.txt
python -m pytest -q scraper/tests
python scraper/collect.py --only lawson --limit 20   # まず少量で
```

## データ取得の仕組み
| チェーン | 取得元 | 価格 |
|---|---|---|
| セブン | カテゴリページ → 商品詳細ページ（/products/a/item/〇〇/）の栄養成分 | あり |
| ローソン | オリジナル商品カテゴリ → 詳細ページ（/recommend/original/detail/〇〇.html） | あり |
| ファミマ | カテゴリ一覧 → 商品詳細ページ（栄養成分が載っている商品のみ）＋栄養成分一覧ページ（/goods/safety/goodsXXX.html） | 一部 |

- robots.txt を確認し、1.2秒間隔でアクセスする
- 取得件数が前回の半分未満になったら上書きせず失敗にする（サイト改修の検知）。失敗はActionsのメール通知で気づける
- 1回の実行で数千リクエストになるため、実行は週1回に留める

## 注意
- 本番公開の前に各社サイトの利用規約を確認すること。商品画像は使わず、名前・栄養成分・価格・リンクのみを扱う
- 栄養成分は地域・時期で変わるため、画面に「購入時はパッケージを確認」の注記を出している
- 広告枠は `<div class="ad-slot" data-ad-slot="...">`（今は非表示）。AdSense導入時にここへ差し込む
