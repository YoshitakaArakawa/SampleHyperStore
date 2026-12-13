# 手でセットアップする（日本語版）

AI エージェントや Tableau MCP を使わずに、SampleHyperStore の日本語版を Tableau Cloud に載せる手順です。AI エージェント向けの手順書 [`en/setup/SETUP_FOR_AI.md`](../../en/setup/SETUP_FOR_AI.md) と同じ内容を、人が順に進められる形にしています。

日本語版のセットアップは、手順0〜3を新しいプロジェクトで通しで確かめています。合計の値は英語版と同じでした（2026年12月）。手順4の Tableau Knowledge は、日本語版では確かめていません。

## 全体の流れ

| 手順 | やること | 誰が動くか | できる物 |
|---|---|---|---|
| 0 | 準備する | スクリプト・あなた | raw と marts の2つのプロジェクト |
| 1 | 生の層をパブリッシュする | スクリプト | 24 データソース `SampleHyperStore - <テーブル名>` |
| 2 | 部門の層を組む | スクリプト | 11 データソース `rpt_samplehyperstore__<部門名>`（計算フィールドと説明つき） |
| 3 | 部門の層を確かめる | スクリプト・あなた | — |
| 4 | Tableau Knowledge を設定する（任意） | あなた（Web の画面） | ナレッジグラフとビジネス設定 32 件 |
| 5 | 試す | あなた | — |
| 6 | サンプルのダッシュボードを公開する（任意） | スクリプト | ワークブック 3 つ（ダッシュボード各 1 枚） |

## 必要なもの

- Tableau Cloud の Creator ロールと、プロジェクトにパブリッシュする権限
- Python 3.10 以上
- Tableau+（手順4を行う場合のみ）

## 用語と置き換える値

| 書き方 | 意味 |
|---|---|
| 生の層 | プロジェクト raw にある 24 データソース。スクリプトでは `--layer raw` |
| 部門の層 | プロジェクト marts にある 11 データソース。スクリプトでは `--layer rpt` |
| `<親プロジェクト>` | プロジェクトを作る場所。既存のプロジェクトのパスを、最上位から `/` で区切って書く（例: `Sandbox/Team A`） |
| `<raw のパス>`・`<marts のパス>` | 手順0の最後に表示される2つのパス。そのまま貼る |
| `--data ../../ja` | 日本語版のデータを使う指定。日本語版では、`publish_raw.py`・`compose_rpt.py`・`check_metadata.py` に付ける。付け忘れると英語版で動く。`create_projects.py` には付けない |

---

## 手順0. 準備する

### やること

1. このリポジトリを取得します（`git clone` するか、GitHub から ZIP でダウンロードします）。
2. リポジトリのルートから `en/setup/` に移動します。以降のコマンドは、すべてこのフォルダーで実行します。スクリプトは英語版と日本語版で共通です。

   ```
   cd en/setup
   ```

3. 必要なライブラリを入れます。Python の仮想環境（`python -m venv .venv`）を作ってから入れると、ほかの環境を汚しません。

   ```
   pip install -r requirements.txt
   ```

4. `.env.example` を `.env` にコピーし、次の2つを書きます。どちらも秘密の値ではありません。
   - `SERVER`: サイトの URL のホスト部分。例: `https://<pod>.online.tableau.com`
   - `SITE_NAME`: サイト URL の `#/site/<ここ>/` に入る名前
5. プロジェクトを作ります。最初にスクリプトを動かした時にブラウザが開くので、Tableau Cloud にサインインします。サインインは OAuth で行い、トークンやパスワードを自分でファイルに書く必要はありません。

   ```
   python scripts/create_projects.py --parent "<親プロジェクト>"
   ```

   次の構成ができます。`<yyyymmdd>` には実行した日付が入ります。

   ```
   <親プロジェクト>/
     <yyyymmdd>_SampleHyperStore/
       raw/     生の層の 24 データソース
       marts/   部門の層の 11 データソース
   ```

### 確かめ方

- 最後に raw と marts のパスが表示されます。控えておきます。
- 権限が足りずに失敗した場合は、同じ構成を Web の画面で作ります。パスは `<親プロジェクト>/<yyyymmdd>_SampleHyperStore/raw` の形になります。
- ほかの SampleHyperStore のデータソースがあるプロジェクトは使わないでください。後で AI エージェントから使う時に、両方が混ざります。

---

## 手順1. 生の層をパブリッシュする

### やること

まず `--dry-run` で実行します。このモードは .hyper ファイルを作るだけで、サインインもパブリッシュもしません。エラーが出なければ、`--dry-run` を外して実際にパブリッシュします。

```
python scripts/publish_raw.py --project "<raw のパス>" --data ../../ja --dry-run
python scripts/publish_raw.py --project "<raw のパス>" --data ../../ja
```

24 テーブルそれぞれが、列の表示名と説明付きでパブリッシュされます。

作り直した CSV を、すでにある raw データソースに入れるときは、パブリッシュし直しません。[`en/setup/SETUP_FOR_AI.md`](../../en/setup/SETUP_FOR_AI.md) の Step 1「Data sources that already exist」に従います（英語）。そこにあるコマンドには、どれも `--data ../../ja` を付けます。

### 確かめ方

- `publish_raw.py` の最後に `done` と出れば成功です。
- 説明が付いたかを、次のコマンドで確かめます。各データソースで `columns 列数/列数` と `described 列数/列数` が揃い、最後に `all present` と出れば合格です。

  ```
  python scripts/check_metadata.py --project "<raw のパス>" --layer raw --data ../../ja
  ```

---

## 手順2. 部門の層を組む

部門の層の11本を、スクリプトで生の層から組み立ててパブリッシュします。組み方・計算フィールド・説明は `ja/setup/metadata/rpt_layer.json` に書かれています。Web エディターは使いません。

| データソース | ルートのテーブル | 関係（→ の右がつなぐ先、括弧はキー） |
|---|---|---|
| rpt_samplehyperstore__billing | invoices | invoices →（請求書ID）invoice_lines →（商品ID）products。invoice_lines →（請求明細ID）credit_memos。invoices →（営業地域ID、チャネル、会計月）sales_targets。invoices →（注文ID）orders |
| rpt_samplehyperstore__sales_orders | products | products →（商品ID）order_lines →（注文ID）orders |
| rpt_samplehyperstore__merchandising | products | sales_orders と同じ。products →（商品ID）promotion_products →（販促ID）promotions |
| rpt_samplehyperstore__shipments | products | products →（商品ID）shipment_lines →（出荷ID）shipments |
| rpt_samplehyperstore__returns_refunds | returns | returns →（商品ID）products。returns →（返品ID）refunds |
| rpt_samplehyperstore__web_analytics | web_sessions | web_sessions →（セッションID）web_searches |
| rpt_samplehyperstore__support | support_tickets | support_tickets →（出荷ID）shipments |
| rpt_samplehyperstore__inventory | inventory_daily | inventory_daily →（商品ID）products |
| rpt_samplehyperstore__procurement | purchase_order_lines | purchase_order_lines →（発注ID）purchase_orders →（仕入先ID）suppliers。purchase_order_lines →（発注明細ID）receipts。purchase_order_lines →（商品ID）products |
| rpt_samplehyperstore__marketing | campaigns | campaigns →（キャンペーンID）campaign_daily。campaigns →（販促ID）promotions。campaigns →（キャンペーンID）web_sessions |
| rpt_samplehyperstore__customers | customers | customers →（顧客ID）orders。customers →（顧客ID）web_sessions |

ルートのテーブルは、関係のツリーの起点になるテーブルです。1つのデータソースに、ルートは1つだけです。

### やること

まず `--dry-run` で実行します。このモードは、生の層の定義をダウンロードして部門の層のファイルを `work/compose/` に書くだけで、パブリッシュはしません。ダウンロードのため、手順1の `--dry-run` と違ってサインインします。エラーが出なければ、`--dry-run` を外して実行します。

```
python scripts/compose_rpt.py --raw-project "<raw のパス>" --project "<marts のパス>" --data ../../ja --dry-run
python scripts/compose_rpt.py --raw-project "<raw のパス>" --project "<marts のパス>" --data ../../ja
```

1本だけ先に作るときは、`--datasources billing` を付けます。marts にすでにあるデータソースは飛ばします。`--overwrite` を付けると JSON から作り直します。その場合、Web エディターで加えた変更は消えます。

データソースごとに `[publish] <名前>: <ID>` の行が出ます。エラーで止まらず、最後に `not composed: [...]` の行が出なければ成功です。すでにあって飛ばしたデータソースは、`[publish]` の代わりに `[skip]` と出ます。

---

## 手順3. 部門の層を確かめる

### 確かめ方

1. **計算フィールドと説明**: 次のコマンドで、各データソースの `calculated fields 件数/件数`・`formula match 件数/件数`・`described 件数/件数` が揃い、最後に `all present` と出れば合格です。

   ```
   python scripts/check_metadata.py --project "<marts のパス>" --layer rpt --data ../../ja
   ```

2. **合計の値**: データソースのページから新しいワークブックを開き、下の項目の合計を出します。値は英語版と日本語版で同じです。

   | データソース | 項目 | 期待する値 |
   |---|---|---:|
   | billing | 総売上 / 売上目標 / 注文数目標 | 13,347,403.19 / 13,635,600.00 / 31,502 |
   | sales_orders | 数量 | 111,008 |
   | merchandising | 数量 / 注文明細数 / 販促対象SKU数 | 115,435 / 71,007 / 199 |
   | shipments | 数量 | 110,762 |
   | returns_refunds | 返品申請数量 / 返品受領数量 / 返金額 | 7,944 / 6,704 / 907,537.58 |
   | web_analytics | セッション数 / トランザクション数 / カート投入数量 | 455,057 / 24,484 / 191,594 |
   | support | チケット数 / 解決済みチケット数 / CSAT | 6,587 / 6,556 / 3.9102 |
   | inventory | 在庫管理SKU日数 / 欠品SKU日数 / 在庫の正味増減 | 575,899 / 35,255 / 3,494 |
   | procurement | 発注数量合計 / 受領数量合計 / 合格数量合計 / 仕入運賃 | 148,292 / 140,382 / 139,376 / 2,613,503.93 |
   | marketing | 広告費 / 媒体コンバージョン額合計 / セッション数 / サイト注文数 | 179,220.56 / 13,340,939.05 / 190,602 / 8,648 |
   | customers | 顧客数 / 注文顧客数 / 注文数 / リピート顧客数 | 16,008 / 12,993 / 31,281 / 7,210 |

   sales_orders と merchandising は組み方が同じですが、「数量」の定義が違います。sales_orders はキャンセルされた数量を除き、merchandising は含みます。

   marketing のセッション数は、キャンペーンが付いたセッションだけを数えます。そのため web_analytics のセッション数より少なくなります。

3. **関係**: products を含む7本（billing、sales_orders、merchandising、shipments、returns_refunds、inventory、procurement）を、商品の `カテゴリ` で分けます。billing は総売上、inventory は在庫管理SKU日数、procurement は発注数量合計、ほかは数量を使います。すべてのカテゴリで同じ値が出たら、関係が効いていません。`rpt_layer.json` のキーを確かめ、そのデータソースについて手順2を `--overwrite` 付きでやり直します。

部門の層のデータソースは、ほかのデータソースと同じように Web エディターで開けます。そこで編集し、同じデータソースに上書きでパブリッシュできます。

---

## 手順4. Tableau Knowledge を設定する（任意）

Tableau Knowledge は、AI エージェントに「何をいつ使うべきか」を伝える仕組みです。使うには Tableau+ が必要です。Knowledge は公式には英語だけに対応しているため、日本語版では効き方が弱い可能性があります。

### やること

1. Tableau Cloud の左のメニューから「Tableau Knowledge」を開き、「Manage Graphs」を選びます。
2. 「New knowledge graph」でグラフを作ります。データソースには、生の層と部門の層の 35 本（`samplehyperstore` で検索して出るもの）をすべて選びます。
3. 作ったグラフを開き、右上の「Actions」→「Add Business Preferences」→「Add Preference」を選びます。
4. [付録](#付録-ビジネス設定の一覧)の32件を1件ずつ、次のように入力して「Save」を押します。
   - Name: 付録の「名前」
   - Scope: 「Global (all entities)」のまま
   - Preference Rules: 付録の「本文」（上限は 1,000 文字。どの本文も収まります）
   - 1件目の本文にある `{{RPT_PROJECT_PATH}}` は、部門の層のプロジェクトのパスに書き換えます。階層の間は「 > 」でつなぎます（例: `Sandbox > 20261121_SampleHyperStore > marts`）。

### 確かめ方

- グラフにビジネス設定が 32 件あることを確かめます。
- 最後にデータソースをパブリッシュしてから 15 分ほど待ってから使います。Knowledge は、パブリッシュの時に列の説明を読み込みます。

---

## 手順5. 試す

セットアップはこれで完了です。ここまで AI は使っていません。

- Tableau だけで確かめる場合: 手順3の合計の表が、そのまま確認になります。
- AI エージェントから試す場合: Tableau MCP をつないだ AI エージェントに、[`questions.md`](questions.md) の問いを尋ねます。Tableau MCP のつなぎ方は、使う AI エージェントの説明を参照してください。

---

## 手順6. サンプルのダッシュボードを公開する（任意）

部門の層を使ったワークブックを 3 つ公開します。ダッシュボードは各 1 枚で、2025年11月の値と前年同月との比較を見せます。

- 経営の月次レビュー
- 需要とデジタル
- オペレーションと顧客体験

### やること

1. ワークブックを置くプロジェクトを決めます。既存のプロジェクトなら、どこでもかまいません（例: 手順0で作った `<yyyymmdd>_SampleHyperStore`）。
2. 次のコマンドを実行します。`--dry-run` を付けた 1 行目は、ファイルを作るだけで公開しません。

   ```
   python scripts/build_dashboards.py --rpt-project "<marts のパス>" --project "<ワークブックのプロジェクトのパス>" --data ../../ja --dry-run
   python scripts/build_dashboards.py --rpt-project "<marts のパス>" --project "<ワークブックのプロジェクトのパス>" --data ../../ja
   ```

   - `--data ../../ja` は、手順1・2と同じく必ず付けます。付けると見出しが日本語になり、日本語版のフィールド名を探します。付け忘れると英語のフィールド名を探すため、`no column` などで止まります。
   - 同じ名前のワークブックがすでにあれば、そのワークブックは飛ばします。置き換える時は `--overwrite` を付けます。

### 確かめ方

- 3 つのダッシュボードを開き、上の段の KPI カードが次の値になっていることを確かめます。日本語版と英語版で同じ値です（2026年12月、新しいプロジェクトで手順0〜2の後に確認）。

  | ダッシュボード | KPI の値（前年同月との比較） |
  |---|---|
  | 経営の月次レビュー | $417,323（+10.8%、目標達成率 90.2%）・$549,387（+16.6%）・1,542（+18.9%）・55.5% |
  | 需要とデジタル | 21,991（+15.5%）・5.79%（+0.3pt）・$9,336（+18.7%）・79.83（-3.69） |
  | オペレーションと顧客体験 | 80.3%（-11.3pt）・1.5%（-10.9pt）・361（+33.7%）・289（+26.8%） |

- スクリプトが `no column` や `expected one field named` で止まった場合は、次の順に確かめます。
  1. `--data ../../ja` を付けたか。
  2. `--rpt-project` が、日本語版で組んだ部門の層のプロジェクトを指しているか。
  3. どちらも合っていれば、部門の層のデータソースが手順2の後に変えられています。手順2を `--overwrite` 付きでやり直すと直りますが、Web の画面で加えた変更は消えます。

---

## 終わったら

サインインの記録を消しておきます。記録はリポジトリの外（Windows では `%LOCALAPPDATA%\samplehyperstore`）に保存されています。

```
python scripts/tableau_auth.py logout
```

---

## うまくいかない時

| 症状 | 対処 |
|---|---|
| `publish_raw.py` が `done` ではなく `check these tables: [...]` で終わる | 初回のパブリッシュなら、そのテーブルを `--tables` で指定して実行し直します（例: `--tables orders`）。raw にそのデータソースがすでにできていたら、先に Web の画面で削除します。rpt_ データソースをすでに組んだ後なら、削除しません（作り直すと ID が変わり、rpt_ データソースからそのテーブルが外れます）。`work/raw/report.json` でそのテーブルを見て、[`en/setup/SETUP_FOR_AI.md`](../../en/setup/SETUP_FOR_AI.md) の Step 1「Data sources that already exist」に従います。コマンドには `--data ../../ja` を付けます。 |
| `check_metadata.py` で `[missing]` が出る | パブリッシュの直後なら、数分おいて実行し直します。プロジェクトのパスが親から順に合っているかも確かめます。 |
| `compose_rpt.py` が `[missing] ... raw data sources not in ...` と出し、最後に `not composed` と出る | 生の層がそろっていないか、`--raw-project` のパスが違います。足りないテーブルについて手順1を行うか、パスを直します。 |
| 合計が期待する値と合わない | 生の層が手順1の確かめ方に合格しているかを見ます。そのうえで、そのデータソースについて手順2を `--overwrite` 付きでやり直します。 |

## 気をつけること

- **部門の層の列の説明**: 部門の層の列には、生の層の列の説明がそのまま付いて見えます（Metadata API で確認）。部門の層で自分で付けるのは、計算フィールドの説明だけです。
- **部門の層の既定の集計**: 部門の層の列は、生の層の既定の集計を引き継ぎません。数値の列は SUM が既定になります。Tableau MCP で問い合わせるエージェントには影響しません。集計はクエリごとに指定するためです。
- **Tableau MCP で説明が見えない時**: Tableau MCP の `get-datasource-metadata` は、説明を返さないことがあります。MCP は説明を Metadata API から取りますが、Metadata API を使わない設定（`DISABLE_METADATA_API_REQUESTS`）の時や、その呼び出しが失敗した時は、エラーを出さずに説明なしで返します。データソースの設定の問題ではありません。説明が付いているかは `check_metadata.py` で確かめてください。
- **データソースのページの URL**: 上書きするたびに変わります。データソースは名前で検索して開いてください。

---

## 付録: ビジネス設定の一覧

手順4で入力する32件です。内容は `ja/setup/metadata/business_preferences.json` と同じです。

| # | 名前 | 本文 |
|---|---|---|
| 1 | 使い方: 使うデータソース | 分析には {{RPT_PROJECT_PATH}} にある `rpt_samplehyperstore__` のデータソースを使う。`SampleHyperStore - <table>` のデータソースはリネージのための元テーブルにすぎない。 |
| 2 | 使い方: 使った指標とデータソースを示す | 同じ名前の指標を持つデータソースが複数ある。使った指標の名前と、そのデータソースを必ず示す。 |
| 3 | 使い方: 部門ごとに違う指標を指す言葉 | 部門ごとに、違う指標を同じような言葉で呼ぶことがある。名前が一致するという理由だけで計算フィールドを選ばない。問い、ビジネス設定、列やデータソースの説明から指標が 1 つに決まらないときは、候補の指標と、それぞれ何を見るためのものかを示して、ユーザーに選んでもらう。 |
| 4 | 用語: 売上の既定の意味 | 修飾のない「売上」は `rpt_samplehyperstore__sales_orders` の `売上` を指す。質問が会計期間、純売上、返品、マーケットプレイス手数料に触れているときは `rpt_samplehyperstore__billing` の `売上` を使う。 |
| 5 | 用語: 経理の質問での会計期間 | 経理の質問では、「今年」「昨年」「月次」は会計期間を指す: `会計月` でまとめる。 |
| 6 | 用語: 配達遅れは約束日より後 | `配達日` が `約束配達日` より後なら配達遅れとする。`配送業者予定配達日` は配送業者の実績を見るときにだけ使う。 |
| 7 | 用語: 検索の結果なしと在庫なし | 検索の質問では、「結果なし」は `検索結果ゼロ率`（一致する商品がない）、「在庫なし」は `在庫あり結果ゼロ率` を指す。 |
| 8 | 用語: 相対的な日付はデータの終わりを基準にする | このサンプルのデータは 2023-01-01 から 2025-12-31（会計月は FY2022-P12 から FY2025-P11）で、これ以上増えない。「今年」「先月」「最近」は、今日の日付ではなく 2025-12-31 を基準に読む。`配送状況` や `返品状況` などの状況は 2025-12-31 時点の値。 |
| 9 | 方法: 2025-01-01 の営業地域の再編 | 2025-01-01 をまたいで年ごとに営業地域を比べるときは、`rpt_samplehyperstore__billing` の `営業地域（現行の区割り）` を使う。どの日付も 2025-01-01 以降のテリトリー表で集計される。目標対比など、計上時点の地域で評価するときは、請求の額は `営業地域ID`、クレジットメモの額は `営業地域ID (credit_memos.csv)` を使う。 |
| 10 | 既定の日付: rpt_samplehyperstore__billing | `rpt_samplehyperstore__billing` の指標は `請求日`（または `会計月`）で推移を見る。例外: `クレジット` と `純返金コスト` は `クレジットメモ日`（または `会計月 (credit_memos.csv)`）。経理の計上ベースでは、クレジットメモの金額もすべて、元の請求書の月ではなく `会計月 (credit_memos.csv)` でまとめる。 |
| 11 | 既定の日付: rpt_samplehyperstore__sales_orders | `rpt_samplehyperstore__sales_orders` の指標はすべて `注文日` の暦月で推移を見る。 |
| 12 | 既定の日付: rpt_samplehyperstore__merchandising | `rpt_samplehyperstore__merchandising` の指標はすべて `注文日` の暦月で推移を見る。 |
| 13 | 既定の日付: rpt_samplehyperstore__shipments | `rpt_samplehyperstore__shipments` の指標は `出荷日` の暦月で推移を見る。例外: `パーフェクトオーダー率` は `注文日`。 |
| 14 | 既定の日付: rpt_samplehyperstore__returns_refunds | `rpt_samplehyperstore__returns_refunds` の指標は `申請日` の暦月で推移を見る。例外: `返金額` と `現金返金額` は `返金日`、`返品受領数量` は `受領日`、`注文から返品申請までの日数` と `返品注文明細数` は `注文日`（注文コホート）。 |
| 15 | 既定の日付: rpt_samplehyperstore__web_analytics | `rpt_samplehyperstore__web_analytics` の指標は `セッション開始日` の暦月で推移を見る。例外: `検索結果ゼロ率`、`在庫あり結果ゼロ率`、`ノークリック率` は `検索日`、`カート投入数量` は `カート追加日`。 |
| 16 | 使い分け: 返品率 | 「返品率」は部門ごとに 4 つの指標を指す。窓口に来た返品の量なら申請ベースの返品率（カスタマーサポート）、注文した月ごとに最終的に返品された割合なら注文コホートの返品率（マーチャンダイジング。返品の時期がずれても変わらない）、倉庫に戻った量なら受領ベースの返品率（物流）、月次決算なら `rpt_samplehyperstore__billing` の `返品率`（経理。クレジットメモで取り消した返品を、元の請求書の月に数える）。 |
| 17 | 複数ソースの指標: 申請ベースの返品率 | 申請ベースの返品率（カスタマーサポート）= `rpt_samplehyperstore__returns_refunds` の `返品申請数量`（`申請日` の月別） ÷ `rpt_samplehyperstore__sales_orders` の `数量`（`注文日` の月別）。 |
| 18 | 複数ソースの指標: 注文コホートの返品率 | 注文コホートの返品率（マーチャンダイジング）= `rpt_samplehyperstore__returns_refunds` の `返品申請数量` ÷ `rpt_samplehyperstore__merchandising` の `純注文数量`。どちらも `注文日` の月別で、両方に同じフィルターをかける。 |
| 19 | 複数ソースの指標: 受領ベースの返品率 | 受領ベースの返品率（物流）= `rpt_samplehyperstore__returns_refunds` の `返品受領数量`（`受領日` の月別） ÷ `rpt_samplehyperstore__shipments` の `数量`（`出荷日` の月別）。 |
| 20 | 複数ソースの指標: 返品明細の発生率 | 返品明細の発生率（マーチャンダイジング）= `rpt_samplehyperstore__returns_refunds` の `返品注文明細数` ÷ `rpt_samplehyperstore__merchandising` の `注文明細数`。商品別、`注文日` の月別。 |
| 21 | 複数ソースの指標: 純送料コスト | 純送料コスト（経理）= `rpt_samplehyperstore__shipments` の `運賃`（`出荷日` の月別） − `rpt_samplehyperstore__billing` の `請求送料`（`請求日` の月別）。 |
| 22 | 複数ソースの指標: セッションあたり注文数 | セッションあたり注文数（営業）= `rpt_samplehyperstore__sales_orders` の `注文数`（Webとアプリのチャネル、`注文日` 基準） ÷ `rpt_samplehyperstore__web_analytics` の `セッション数`（`セッション開始日` 基準）。 |
| 23 | 複数ソースの指標: 数量ベースのカート放棄率 | 数量ベースのカート放棄率（マーチャンダイジング）= 1 − `rpt_samplehyperstore__merchandising` の `数量`（Webとアプリの注文） ÷ `rpt_samplehyperstore__web_analytics` の `カート投入数量`。どちらも週別（`注文日` と `カート追加日`）。 |
| 24 | 複数ソースの指標: 受注売上に対するマーケットプレイス手数料率 | 受注売上に対するマーケットプレイス手数料率（営業）= `rpt_samplehyperstore__billing` の `マーケットプレイス手数料`（`請求日` の月別） ÷ `rpt_samplehyperstore__sales_orders` の `売上`（マーケットプレイスチャネル、`注文日` の月別）。 |
| 25 | 既定の日付: rpt_samplehyperstore__support | `rpt_samplehyperstore__support` の指標はすべて `作成日` の暦月で推移を見る。 |
| 26 | 既定の日付: rpt_samplehyperstore__inventory | `rpt_samplehyperstore__inventory` の指標はすべて `スナップショット日` で推移を見る。`手持在庫数量` と `発注残数量` は終業時点の残高なので、日付をまたいで合計しない。`平均手持在庫数量` を使うか、1つの日付に絞る。 |
| 27 | 既定の日付: rpt_samplehyperstore__procurement | `rpt_samplehyperstore__procurement` では、入荷の指標（`受領数量合計`、`合格数量合計`、`不合格率`、`納期回答日からの遅れ日数`、`納期どおり入荷率`、`リードタイム日数`）は `受領日` で、`発注数量合計` と `仕入運賃` は `発注日` で推移を見る。 |
| 28 | 既定の日付: rpt_samplehyperstore__marketing | `rpt_samplehyperstore__marketing` では、プラットフォームの指標（`広告費`、`媒体コンバージョン額合計`、`媒体ROAS`、`クリック率`、`メール開封率`）は `レポート日` で、サイトの指標（`セッション数`、`サイト注文数`、`サイト計測売上`）は `セッション開始日` で推移を見る。`セッション単価` と `サイト注文単価` は、2つの日付を同じ期間に絞る。 |
| 29 | 既定の日付: rpt_samplehyperstore__customers | `rpt_samplehyperstore__customers` では、新規顧客は `顧客数` を `作成日` で数え、`注文数` は `注文日` の暦月で推移を見る。 |
| 30 | 用語: 広告媒体のコンバージョンは売上ではない | `媒体コンバージョン額合計` と `媒体ROAS` は、各広告プラットフォームが自身のアトリビューション期間で主張する値で、同じ注文を複数のプラットフォームが主張することがあり、税と送料を含む。売上として報告しない。広告費1ドルあたりの売上（「ROAS」「広告費用対効果」）は、`rpt_samplehyperstore__billing` の `売上` を `キャンペーンID` 別に、`rpt_samplehyperstore__marketing` の `広告費` で、同じキャンペーンと期間について割る。 |
| 31 | 用語: 欠品は手持在庫がない SKU 日 | 欠品とは、終業時点の手持在庫が 0 だった倉庫 × SKU × 日のこと。`rpt_samplehyperstore__inventory` の `欠品SKU日数` で数え、`欠品率` で比べる。 |
| 32 | 用語: 仕入先の納品遅れは納期回答日より後 | 仕入先の納品は、`受領日` が仕入先の `納期回答日` より後なら遅れとする。`rpt_samplehyperstore__procurement` の `納期どおり入荷率` と `納期回答日からの遅れ日数` で測り、`申請日` とは比べない。 |
