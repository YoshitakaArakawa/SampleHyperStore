"""Build three sample dashboards on the rpt_ data sources and publish them as workbooks through REST.

The three workbooks, one dashboard each, show November 2025 at a glance:
  - Executive Monthly Review: billed and ordered revenue, target attainment, ordering customers
  - Demand and Digital: sessions, CVR, ad spend, platform ROAS, search and stock visibility, markdowns
  - Operations and Customer Experience: on-time delivery, stockouts, returns, support tickets

The text follows the dataset: English with the English edition, Japanese with --data ../../ja (whose
column names and values are Japanese). The script:
  1. Downloads the .tds (no extract) of the 10 rpt_ data sources it uses from the rpt_ project and
     looks up each field it needs there: a column by its name, a calculated field by its name as
     published (JA_CALCS holds the Japanese names). The internal names of calculated fields therefore
     need not be known beforehand.
  2. Writes the three .twb files to setup/work/dashboards/.
  3. Publishes them to --project. A workbook that already exists there is skipped unless --overwrite
     is given.

Usage (from en/setup):
    python scripts/build_dashboards.py --rpt-project "SampleHyperStore/marts" --project "SampleHyperStore" --dry-run
    python scripts/build_dashboards.py --rpt-project "SampleHyperStore/marts" --project "SampleHyperStore"
    python scripts/build_dashboards.py --rpt-project "SampleHyperStore/marts" --project "SampleHyperStore" --data ../../ja

--dry-run downloads the .tds files and writes the .twb files, without publishing.
Sign-in: scripts/tableau_auth.py (browser sign-in; .env holds SERVER and SITE_NAME only).
The dashboards are fixed at 1200 x 900 px. The charts show 2024-01 to 2025-11; the KPIs, November 2025.
"""
from __future__ import annotations

import argparse
import re
import sys
import uuid
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
SETUP = HERE.parent
WORK = SETUP / "work" / "dashboards"
sys.path.insert(0, str(HERE))
from publish_raw import dataset_dir, find_project, read_tdsx  # noqa: E402

PREFIX = "rpt_samplehyperstore__"

# Set by configure(): the language of the text, and the site the data sources live on.
LANG = "en"
SERVER = ""
SITE = ""
SP = "   "  # gap between inline items in a title or KPI line

# Field names of the Japanese edition. Columns: tools/build_ja/translation/columns.yaml.
# Calculated fields: ja/setup/metadata/rpt_layer.json.
JA_COLUMNS = {
    "fiscal_month": "会計月", "sales_region_id": "営業地域ID", "order_date": "注文日", "channel": "チャネル",
    "session_start_date": "セッション開始日", "report_date": "レポート日", "marketing_channel": "マーケティングチャネル",
    "shipped_date": "出荷日", "carrier_name": "配送業者名", "snapshot_date": "スナップショット日", "warehouse_id": "倉庫ID",
    "requested_date": "申請日", "return_reason": "返品理由", "created_date": "作成日", "category": "カテゴリ",
    "ticket_id": "チケットID",
}
JA_CALCS = {
    "Revenue": "売上", "Sales Target": "売上目標", "Ordering Customers": "注文顧客数",
    "Repeat Customer Rate": "リピート顧客率", "Sessions": "セッション数", "Transactions": "トランザクション数",
    "No-results Rate": "検索結果ゼロ率", "Out-of-stock View Share": "在庫切れ閲覧比率", "Spend": "広告費",
    "Platform ROAS": "媒体ROAS", "Markdown Rate": "値下げ率", "On-time Rate": "定時配達率", "Stockout Rate": "欠品率",
    "Requested Units": "返品申請数量", "Tickets": "チケット数",
}

# Display text is written in Japanese; in English every Japanese string goes through EN
# (a missing entry stops the build).
EN = {
    # labels for codes
    "アプリ": "App", "マーケットプレイス": "Marketplace", "法人": "B2B",
    "西部": "West", "山岳部": "Mountain", "中部": "Central", "南部": "South", "東部": "East",
    "東倉庫": "East", "中央倉庫": "Central", "西倉庫": "West",
    "検索広告": "Paid search", "SNS 広告": "Paid social", "ディスプレイ広告": "Display", "メール": "Email",
    "プッシュ通知": "Push notification", "アフィリエイト": "Affiliate", "マーケットプレイス広告": "Marketplace ads",
    "気が変わった": "Changed mind", "サイズ違い": "Wrong size", "説明と違う": "Not as described", "その他": "Other",
    "不良品": "Defective", "輸送中の破損": "Damaged in transit", "到着が遅い": "Arrived late",
    "商品の質問": "Product question", "配送状況": "Where is my order", "返品の依頼": "Return request",
    "返金の状況": "Refund status", "サイズ・フィット": "Sizing and fit", "破損品": "Damaged item", "請求": "Billing",
    # calculated field captions
    "会計月の初日": "Fiscal month start", "営業地域": "Region name", "目標達成率": "Attainment",
    "達成率90%未満": "Attainment below 90%", "チャネル": "Sales channel", "マーケティングチャネル": "Ad channel",
    "倉庫": "Warehouse name", "返品理由": "Reason for return", "問い合わせカテゴリ": "Ticket topic",
    "問い合わせ件数（2025年11月）": "Tickets (Nov 2025)", "問い合わせ件数（2024年11月）": "Tickets (Nov 2024)",
    "前年同月の1.5倍以上": "At least 1.5x prior year", "定時配達率80%未満": "On-time rate below 80%",
    "前年同月比": "YoY change", "前年同月差": "YoY difference", "前年同月差（pt）": "YoY difference (pt)",
    "最新月": "Latest month", "前年同月比 ": "YoY ", "前年同月差 ": "YoY ",
    # A
    "経営の月次レビュー": "Executive Monthly Review",
    "2025年11月時点の定点観測。KPI は2025年11月（請求は会計月 FY2025-P10）の値と前年同月比。":
        "Snapshot as of November 2025. KPIs show November 2025 (billing: fiscal month FY2025-P10) and the change from a year earlier.",
    "請求の売上（FY2025-P10）": "Billed revenue (FY2025-P10)", "受注の売上（2025年11月）": "Order revenue (Nov 2025)",
    "注文顧客数（2025年11月）": "Ordering customers (Nov 2025)", "リピート顧客率（全期間）": "Repeat customer rate (all time)",
    "請求の売上と目標（会計月ごと）": "Billed revenue and target (by fiscal month)", "請求の売上": "Billed revenue",
    "売上": "Revenue", "目標": "Target",
    "地域別の目標達成率（FY2025 の2〜11月累計）": "Attainment by region (FY2025 Feb-Nov)",
    "地域別の目標達成率（FY2025 2〜11月累計）": "Attainment by region (FY2025 Feb-Nov)", "90%未満": "Below 90%",
    "チャネル別の受注の売上（注文月ごと）": "Order revenue by channel (by order month)", "受注の売上": "Order revenue",
    "注文顧客数（注文月ごと）": "Ordering customers (by order month)", "注文顧客数": "Ordering customers",
    # B
    "需要とデジタル": "Demand and Digital",
    "2025年11月時点の定点観測。KPI は2025年11月の値と前年同月との比較。":
        "Snapshot as of November 2025. KPIs show November 2025 and the change from a year earlier.",
    "セッション数（2025年11月）": "Sessions (Nov 2025)", "CVR（2025年11月）": "CVR (Nov 2025)",
    "広告費（2025年11月）": "Ad spend (Nov 2025)", "媒体 ROAS（2025年11月）": "Platform ROAS (Nov 2025)",
    "セッション数（月ごと）": "Sessions (monthly)", "セッション数": "Sessions", "CVR（月ごと）": "CVR (monthly)",
    "広告費（月ごと）": "Ad spend (monthly)", "広告費": "Ad spend",
    "媒体 ROAS（チャネル別・2025年11月）": "Platform ROAS by channel (Nov 2025)", "媒体 ROAS": "Platform ROAS",
    "検索と在庫の見え方（月ごと）": "Search and stock visibility (monthly)", "割合": "Share",
    "欠品閲覧割合": "Out-of-stock view share", "該当なし率": "No-results rate",
    "値下げ率（月ごと）": "Markdown rate (monthly)", "値下げ率": "Markdown rate",
    # C
    "オペレーションと顧客体験": "Operations and Customer Experience",
    "定時配達率（2025年11月の出荷）": "On-time rate (Nov 2025)",
    "欠品率（全倉庫・2025年11月）": "Stockout rate (Nov 2025)",
    "返品申請数量（2025年11月）": "Return units (Nov 2025)",
    "定時配達率（出荷月ごと）": "On-time rate (by ship month)", "定時配達率": "On-time rate",
    "配送業者別の定時配達率（2025年11月）": "On-time rate by carrier (Nov 2025)", "80%未満": "Below 80%",
    "カテゴリ別の問い合わせ（2025年11月）": "Tickets by category (Nov 2025)", "前年の1.5倍以上": "At least 1.5x prior year",
    "問い合わせ件数": "Tickets",
    "欠品率（倉庫別・月ごと）": "Stockout rate by warehouse (monthly)", "欠品率": "Stockout rate",
    "返品申請数量（申請月ごと）": "Return units requested (by request month)", "返品申請数量": "Return units requested",
    "返品理由別の申請数量（2025年11月）": "Return units by reason (Nov 2025)",
}


def t(s):
    """Display text in the chosen language. ASCII-only text (codes, CVR, FY2025-P10) is the same in both."""
    if LANG == "ja" or s is None or str(s).isascii():
        return s
    return EN[s]




GRAY_TXT = "#6b6f76"
INK = "#1d1f24"
MAIN = "#676f7a"
ACCENT = "#2063b0"
LIGHT = "#b5bac1"
BAR = "#9a9fa6"
CANVAS = "#eef1f4"
AXIS_W = 84  # px; same width for y axes and bar headers so plot areas line up
CARD = "#ffffff"
RED = "#a83634"

USD = 'c"$"#,##0;-"$"#,##0'
PCT = "p0.0%"
INT = "n#,##0"
DEC2 = "#,##0.00"
SPCT = "*+0.0%;-0.0%;0.0%"
SDEC2 = "*+0.00;-0.00;0.00"
SDEC1 = "*+0.0;-0.0;0.0"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("'", "&apos;").replace('"', "&quot;"))


def gid(*parts):
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "/".join(parts))).upper() + "}"


def case(field, mapping):
    whens = " ".join(f"WHEN '{k}' THEN '{t(v)}'" for k, v in mapping.items())
    return f"CASE [{field}] {whens} ELSE [{field}] END"


CHANNEL = {"web": "Web", "app": "アプリ", "marketplace": "マーケットプレイス", "b2b": "法人"}
REGION = {"R-WEST": "西部", "R-MOUNTAIN": "山岳部", "R-CENTRAL": "中部", "R-SOUTH": "南部", "R-EAST": "東部"}
WAREHOUSE = {"WH-E": "東倉庫", "WH-C": "中央倉庫", "WH-W": "西倉庫"}
MKT = {"paid_search": "検索広告", "paid_social": "SNS 広告", "display": "ディスプレイ広告", "email": "メール",
       "push_notification": "プッシュ通知", "affiliate": "アフィリエイト", "marketplace_ads": "マーケットプレイス広告"}
REASON = {"changed_mind": "気が変わった", "wrong_size": "サイズ違い", "not_as_described": "説明と違う", "other": "その他",
          "defective": "不良品", "damaged_in_transit": "輸送中の破損", "arrived_late": "到着が遅い"}
TICKET = {"product_question": "商品の質問", "where_is_my_order": "配送状況", "return_request": "返品の依頼",
          "refund_status": "返金の状況", "other": "その他", "sizing_fit": "サイズ・フィット", "defective_item": "不良品",
          "damaged_item": "破損品", "billing": "請求"}


class Field:
    def __init__(self, name, datatype, role, typ, caption=None, fmt=None, formula=None, deps=()):
        self.name, self.datatype, self.role, self.typ = name, datatype, role, typ
        self.caption, self.fmt, self.formula, self.deps = caption, fmt, formula, list(deps)

    def xml(self):
        a = ""
        if self.caption:
            a += f" caption='{esc(self.caption)}'"
        a += f" datatype='{self.datatype}'"
        if self.fmt:
            a += f" default-format='{esc(self.fmt)}'"
        a += f" name='[{esc(self.name)}]' role='{self.role}' type='{self.typ}'"
        if self.formula is None:
            return f"<column{a} />"
        return f"<column{a}><calculation class='tableau' formula='{esc(self.formula)}' /></column>"


class DS:
    def __init__(self, key, caption, content_url):
        self.key, self.caption, self.content_url = key, caption, content_url
        self.name = "sqlproxy." + ("shsmon0" + key.replace("_", "0") + "0" * 30)[:28]
        self.fields = {}
        self.palettes = []  # (instance, {value: color}, is_bool)

    def f(self, name, datatype, role, typ, **kw):
        if name not in self.fields:
            self.fields[name] = Field(name, datatype, role, typ, **kw)
        return name

    def date(self, name):
        return self.f(name, "date", "dimension", "ordinal")

    def string(self, name):
        return self.f(name, "string", "dimension", "nominal")

    def measure(self, name, caption, fmt, datatype="real"):
        return self.f(name, datatype, "measure", "quantitative", caption=caption, fmt=fmt)

    def calc(self, name, caption, formula, deps, datatype="real", role="measure", typ="quantitative", fmt=None):
        return self.f(name, datatype, role, typ, caption=t(caption), formula=formula, deps=deps, fmt=fmt)

    def closure(self, names):
        out, todo = [], list(names)
        while todo:
            n = todo.pop(0)
            if n in out:
                continue
            out.append(n)
            todo += self.fields[n].deps
        return out

    def ref(self, inst):
        return f"[{self.name}].[{inst}]"

    def xml(self):
        cu = self.content_url
        L = [f"<datasource caption='{self.caption}' inline='true' name='{self.name}' version='18.1'>",
             f"  <repository-location derived-from='https://{SERVER}/t/{SITE}/datasources/{cu}?rev=1.0' id='{cu}' "
             f"path='/t/{SITE}/datasources' revision='1.1' site='{SITE}' />",
             f"  <connection channel='https' class='sqlproxy' dbname='{cu}' directory='/dataserver' port='443' "
             f"server='{SERVER}' username='' workgroup-auth-mode='prompt'>",
             "    <relation name='sqlproxy' table='[sqlproxy]' type='table' />",
             "  </connection>",
             "  <aliases enabled='yes' />"]
        L += ["  " + f.xml() for f in self.fields.values()]
        for inst, _, _ in self.palettes:
            L.append("  " + instance_xml(inst))
        L.append("  <layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true' />")
        if self.palettes:
            L.append("  <style><style-rule element='mark'>")
            for inst, mapping, is_bool in self.palettes:
                L.append(f"    <encoding attr='color' field='[{inst}]' type='palette'>")
                for v, c in mapping.items():
                    b = v if is_bool else f"&quot;{esc(t(v))}&quot;"
                    L.append(f"      <map to='{c}'><bucket>{b}</bucket></map>")
                L.append("    </encoding>")
            L.append("  </style-rule></style>")
        L.append("</datasource>")
        return "\n".join(L)


def instance_xml(inst, table_calc=None):
    deriv_map = {"none": "None", "usr": "User", "tmn": "Month-Trunc"}
    prefix, col, suffix = inst.split(":", 2) if inst.count(":") == 2 else (None, None, None)
    typ = {"nk": "nominal", "ok": "ordinal", "qk": "quantitative"}[suffix]
    tc = "<table-calc ordering-type='Rows' />" if table_calc else ""
    head = (f"<column-instance column='[{esc(col)}]' derivation='{deriv_map[prefix]}' name='[{esc(inst)}]' "
            f"pivot='key' type='{typ}'")
    return f"{head}>{tc}</column-instance>" if tc else f"{head} />"


MONTH_MIN, MONTH_MAX = "2024-01-01", "2025-11-01"
KPI_MONTHS = ["2024-11-01", "2025-11-01"]


class Sheet:
    def __init__(self, name, ds):
        self.name, self.ds = t(name), ds
        self.cols_used, self.instances, self.table_calcs = [], [], {}
        self.filters, self.slices, self.extra_view = [], [], []
        self.style, self.panes, self.rows, self.cols = [], [], "", ""
        self.title_runs = None

    def use(self, *fields):
        for f in fields:
            if f not in self.cols_used:
                self.cols_used.append(f)

    def inst(self, prefix, field, suffix, table_calc=None):
        self.use(field)
        i = f"{prefix}:{field}:{suffix}"
        if i not in self.instances:
            self.instances.append(i)
        if table_calc:
            self.table_calcs[i] = table_calc
        return i

    def xml(self):
        d = self.ds
        cols = d.closure(self.cols_used)
        L = [f"<worksheet name='{esc(self.name)}'>"]
        if self.title_runs:
            L.append(f"  <layout-options><title><formatted-text>{self.title_runs}</formatted-text></title></layout-options>")
        L += ["  <table>", "    <view>",
             "      <datasources>", f"        <datasource caption='{d.caption}' name='{d.name}' />", "      </datasources>",
             f"      <datasource-dependencies datasource='{d.name}'>"]
        L += ["        " + d.fields[c].xml() for c in cols]
        L += ["        " + instance_xml(i, self.table_calcs.get(i)) for i in self.instances]
        L.append("      </datasource-dependencies>")
        L += ["      " + x for x in self.filters]
        L += ["      " + x for x in self.extra_view]
        if self.slices:
            L.append("      <slices>")
            L += [f"        <column>{d.ref(s)}</column>" for s in self.slices]
            L.append("      </slices>")
        L += ["      <aggregation value='true' />", "    </view>", "    <style>"]
        L += ["      " + x for x in self.style]
        L += ["    </style>", "    <panes>"]
        L += ["      " + x for x in self.panes]
        L += ["    </panes>",
              f"    <rows>{self.rows}</rows>" if self.rows else "    <rows />",
              f"    <cols>{self.cols}</cols>" if self.cols else "    <cols />",
              "  </table>", f"  <simple-id uuid='{gid(self.name)}' />", "</worksheet>"]
        return "\n".join(L)


def month_filter(sheet, inst, members):
    d = sheet.ds
    inner = "".join(f"<groupfilter function='member' level='[{esc(inst)}]' member='#{m} 00:00:00#' />" for m in members)
    if len(members) == 1:
        g = inner.replace("<groupfilter function='member'",
                          "<groupfilter function='member' user:ui-domain='database' user:ui-enumeration='inclusive' "
                          "user:ui-marker='enumerate'", 1)
    else:
        g = ("<groupfilter function='union' user:ui-domain='database' user:ui-enumeration='inclusive' "
             f"user:ui-marker='enumerate'>{inner}</groupfilter>")
    sheet.filters.append(f"<filter class='categorical' column='{d.ref(inst)}'>{g}</filter>")
    sheet.slices.append(inst)


def string_filter(sheet, inst, members):
    d = sheet.ds
    inner = "".join(f"<groupfilter function='member' level='[{esc(inst)}]' member='&quot;{esc(m)}&quot;' />"
                    for m in members)
    g = ("<groupfilter function='union' user:ui-domain='database' user:ui-enumeration='inclusive' "
         f"user:ui-marker='enumerate'>{inner}</groupfilter>")
    sheet.filters.append(f"<filter class='categorical' column='{d.ref(inst)}'>{g}</filter>")
    sheet.slices.append(inst)


def range_filter(sheet, inst):
    sheet.filters.append(f"<filter class='quantitative' column='{sheet.ds.ref(inst)}' included-values='in-range'>"
                         f"<min>#{MONTH_MIN} 00:00:00#</min><max>#{MONTH_MAX} 00:00:00#</max></filter>")
    sheet.slices.append(inst)


def titled(sheet, title, keys=(), wrap=False):
    """Chart title in ink, with a color key: keys = [(color, label), ...]. wrap puts the key on its own line."""
    runs = f"<run bold='true' fontcolor='{INK}' fontsize='12'>{esc(t(title))}</run>"
    if keys and wrap:
        runs += "<run>Æ&#10;</run>"
    for n, (color, label) in enumerate(keys):
        lead = "" if (wrap and n == 0) else SP
        runs += f"<run fontcolor='{color}' fontsize='10'>{lead}— {esc(t(label))}</run>"
    sheet.title_runs = runs
    return sheet


def no_lines():
    return ["<style-rule element='table-div'><format attr='line-visibility' scope='rows' value='off' />"
            "<format attr='line-visibility' scope='cols' value='off' /></style-rule>",
            "<style-rule element='pane'><format attr='border-style' value='none' /></style-rule>","<style-rule element='gridline'><format attr='line-visibility' value='off' /></style-rule>",
            "<style-rule element='zeroline'><format attr='line-visibility' value='off' /></style-rule>"]


def kpi(name, ds, measure, date_field, label, yoy=None, months=KPI_MONTHS, extra=None):
    """Text KPI: label over a big number for the latest month, with a year-over-year line.
    yoy: 'ratio' (% change), 'diff_pct' (difference of rates), 'diff' (difference), or None (no date filter)."""
    s = Sheet(name, ds)
    m = s.inst("usr", measure, "qk")
    runs = [f"<run fontcolor='{GRAY_TXT}' fontsize='11'>{esc(t(label))}</run>", "<run>Æ&#10;</run>",
            f"<run fontcolor='{INK}' fontsize='26'><![CDATA[<{ds.ref(m)}>]]></run>"]
    enc = [f"<text column='{ds.ref(m)}' />"]
    if yoy:
        dm = s.inst("tmn", date_field, "ok")
        month_filter(s, dm, months)
        ycal = f"Calc_wb_yoy_{measure}"
        if yoy == "ratio":
            ds.calc(ycal, "前年同月比", f"[{measure}] / LOOKUP([{measure}], -1) - 1", [measure], fmt=SPCT)
            ytxt = "前年同月比 "
        elif yoy == "diff_pct":
            # Difference of two rates in percentage points: shown as a number with "pt" after it.
            ds.calc(ycal, "前年同月差（pt）", f"([{measure}] - LOOKUP([{measure}], -1)) * 100", [measure], fmt=SDEC1)
            ytxt = "前年同月差 "
        else:
            ds.calc(ycal, "前年同月差", f"[{measure}] - LOOKUP([{measure}], -1)", [measure], fmt=SDEC2)
            ytxt = "前年同月差 "
        last = ds.calc("Calc_wb_last", "最新月", "LAST()", [], datatype="integer")
        yi = s.inst("usr", ycal, "qk", table_calc=ds.ref(dm))
        li = s.inst("usr", last, "qk", table_calc=ds.ref(dm))
        s.filters.append(f"<filter class='quantitative' column='{ds.ref(li)}' included-values='in-range'>"
                         "<min>0</min><max>0</max></filter>")
        s.slices.append(li)
        enc.append(f"<text column='{ds.ref(yi)}' />")
        runs += ["<run>Æ&#10;</run>", f"<run fontcolor='{GRAY_TXT}' fontsize='10'>{esc(t(ytxt))}</run>",
                 f"<run fontcolor='{GRAY_TXT}' fontsize='10'><![CDATA[<{ds.ref(yi)}>]]></run>"]
        if yoy == "diff_pct":
            runs.append(f"<run fontcolor='{GRAY_TXT}' fontsize='10'>pt</run>")
        if extra:
            xlabel, xfield = extra
            xi = s.inst("usr", xfield, "qk")
            enc.append(f"<text column='{ds.ref(xi)}' />")
            runs += [f"<run fontcolor='{GRAY_TXT}' fontsize='10'>{SP}{esc(t(xlabel))} </run>",
                     f"<run fontcolor='{GRAY_TXT}' fontsize='10'><![CDATA[<{ds.ref(xi)}>]]></run>"]
        s.cols = ds.ref(dm)
        s.style.append(f"<style-rule element='label'><format attr='display' field='{ds.ref(dm)}' value='false' />"
                       "</style-rule>")
    s.style.append("<style-rule element='worksheet'><format attr='display-field-labels' scope='rows' value='false' />"
                   "<format attr='display-field-labels' scope='cols' value='false' /></style-rule>")
    s.style.append("<style-rule element='table'><format attr='band-color' scope='rows' value='#00000000' />"
                   "</style-rule>")
    s.style += no_lines()[:2]
    s.panes.append("<pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' />"
                   "</view><mark class='Text' /><encodings>" + "".join(enc) + "</encodings>"
                   "<customized-label><formatted-text>" + "".join(runs) + "</formatted-text></customized-label>"
                   "<style><style-rule element='mark'><format attr='mark-labels-show' value='true' />"
                   "</style-rule><style-rule element='cell'><format attr='text-align' value='left' />"
                   "</style-rule></style></pane>")
    return s


def line(name, ds, measures, date_field, y_title, color_dim=None):
    """measures: list of (field, color). Two measures make a synchronized dual axis."""
    s = Sheet(name, ds)
    di = s.inst("tmn", date_field, "qk")
    range_filter(s, di)
    s.cols = ds.ref(di)
    ins = [s.inst("usr", f, "qk") for f, _ in measures]
    axis = [f"<format attr='title' class='0' field='{ds.ref(ins[0])}' scope='rows' value='' />",
            f"<format attr='title' class='0' field='{ds.ref(di)}' scope='cols' value='' />"]
    end = ("<format attr='mark-labels-show' value='true' /><format attr='mark-labels-mode' value='line-ends' />"
           "<format attr='mark-labels-line-first' value='false' /><format attr='mark-labels-line-last' value='true' />")
    enc = f"<encodings><text column='{ds.ref(ins[0])}' /></encodings>"
    if color_dim:
        ci = s.inst("none", color_dim, "nk")
        enc = f"<encodings><color column='{ds.ref(ci)}' /></encodings>"
        end = ""
    if len(ins) == 1:
        s.rows = ds.ref(ins[0])
        color = "" if color_dim else f"<format attr='mark-color' value='{measures[0][1]}' />"
        s.panes.append("<pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' />"
                       f"</view><mark class='Line' />{enc}<style><style-rule element='mark'>{color}{end}"
                       "</style-rule></style></pane>")
    else:
        a, b = ins
        s.rows = f"({ds.ref(a)} + {ds.ref(b)})"
        axis.append(f"<encoding attr='space' class='0' field='{ds.ref(b)}' field-type='quantitative' fold='true' "
                    "scope='rows' synchronized='true' type='space' />")
        axis.append(f"<format attr='display' class='0' field='{ds.ref(b)}' scope='rows' value='false' />")
        s.panes.append("<pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' />"
                       "</view><mark class='Automatic' /></pane>")
        for pid, (inst, (_, colr)) in enumerate(zip(ins, measures), start=1):
            s.panes.append(f"<pane id='{pid}' selection-relaxation-option='selection-relaxation-allow' "
                           f"y-axis-name='{ds.ref(inst)}'><view><breakdown value='auto' /></view>"
                           "<mark class='Line' />"
                           + (f"<encodings><text column='{ds.ref(inst)}' /></encodings>" if pid == 1 else "")
                           + "<style><style-rule element='mark'>"
                           f"<format attr='mark-color' value='{colr}' />{end if pid == 1 else ''}</style-rule></style></pane>")
    axis.append(f"<format attr='width' field='{ds.ref(ins[0])}' value='{AXIS_W}' />")
    s.style.append("<style-rule element='axis'>" + "".join(axis) + "</style-rule>")
    s.style += no_lines()
    return s


def bar(name, ds, dim, measure, x_title, month=None, flag=None):
    """Horizontal bars, sorted descending. month: (date_field, 'YYYY-MM-01'). flag: boolean calc colored red."""
    s = Sheet(name, ds)
    di = s.inst("none", dim, "nk")
    mi = s.inst("usr", measure, "qk")
    if month:
        dm = s.inst("tmn", month[0], "ok")
        month_filter(s, dm, [month[1]])
    s.extra_view.append(f"<computed-sort column='{ds.ref(di)}' direction='DESC' using='{ds.ref(mi)}' />")
    s.rows, s.cols = ds.ref(di), ds.ref(mi)
    enc = f"<text column='{ds.ref(mi)}' />"
    color = f"<format attr='mark-color' value='{BAR}' />"
    if flag:
        fi = s.inst("usr", flag, "nk")
        enc += f"<color column='{ds.ref(fi)}' />"
        color = ""
    s.panes.append("<pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' />"
                   f"</view><mark class='Bar' /><encodings>{enc}</encodings><style><style-rule element='mark'>"
                   f"{color}<format attr='mark-labels-show' value='true' /></style-rule></style></pane>")
    s.style.append(f"<style-rule element='axis'><format attr='title' class='0' field='{ds.ref(mi)}' scope='cols' "
                   f"value='' /><format attr='display' class='0' field='{ds.ref(mi)}' scope='cols' value='false' />"
                   "</style-rule>")
    s.style.append("<style-rule element='worksheet'><format attr='display-field-labels' scope='rows' value='false' />"
                   "</style-rule>")
    s.style.append(f"<style-rule element='cell'><format attr='width' field='{ds.ref(di)}' value='{AXIS_W}' /></style-rule>")
    s.style += no_lines()
    return s


def card_style(pad):
    return (f"<zone-style><format attr='border-style' value='none' /><format attr='background-color' value='{CARD}' />"
            f"<format attr='margin' value='5' /><format attr='padding' value='{pad}' /></zone-style>")


def workbook(title, dash_name, note, dss, kpis, charts, col_widths):
    dash_name, note = t(dash_name), t(note)
    sheets = kpis + charts
    # Pixel layout on a 1200x900 canvas, converted to Tableau's 100000-unit zone grid.
    W, H, M, GAP = 1200, 900, 24, 20
    def zx(px): return round(px * 100000 / W)
    def zy(px): return round(px * 100000 / H)
    def box(x, y, w, h): return f"x='{zx(x)}' y='{zy(y)}' w='{zx(x + w) - zx(x)}' h='{zy(y + h) - zy(y)}'"
    inner = W - 2 * M
    Z = []
    zid = 200
    Z.append(f"<zone {box(M + 5, M, inner - 10, 40)} id='101' type-v2='title' />")
    Z.append(f"<zone {box(M + 5, M + 40, inner - 10, 28)} id='102' type-v2='text'><formatted-text>"
             f"<run fontcolor='{GRAY_TXT}' fontsize='10'>{esc(note)}</run></formatted-text></zone>")
    kpi_y, kpi_h = M + 72, 120
    kw = inner / len(kpis)
    for i, k in enumerate(kpis):
        zid += 1
        x0 = M + round(i * kw)
        Z.append(f"<zone {box(x0, kpi_y, M + round((i + 1) * kw) - x0, kpi_h)} id='{zid}' name='{esc(k.name)}' "
                 "show-title='false'>" + card_style(10) + "</zone>")
    zid += 1
    gap_y = kpi_y + kpi_h
    Z.append(f"<zone {box(M, gap_y, inner, GAP)} id='{zid}' type-v2='empty' />")
    ncol = len(col_widths)
    total = sum(col_widths)
    cws = [round(inner * c / total) for c in col_widths]
    cws[-1] = inner - sum(cws[:-1])
    xs = [M + sum(cws[:j]) for j in range(ncol)]
    top = gap_y + GAP
    rows = (len(charts) + ncol - 1) // ncol
    ch = (H - M - top) / rows
    for i, c in enumerate(charts):
        zid += 1
        j, r = i % ncol, i // ncol
        y0 = top + round(r * ch)
        Z.append(f"<zone {box(xs[j], y0, cws[j], top + round((r + 1) * ch) - y0)} id='{zid}' name='{esc(c.name)}'>"
                 + card_style(12) + "</zone>")
    # Tiled layouts stretch neighbours into any uncovered space, so the outer margin is made of blank zones.
    for edge in (box(0, 0, W, M), box(0, H - M, W, M), box(0, M, M, H - 2 * M), box(W - M, M, M, H - 2 * M)):
        zid += 1
        Z.append(f"<zone {edge} id='{zid}' type-v2='empty' />")
    Z.append(f"<zone-style><format attr='background-color' value='{CANVAS}' /></zone-style>")
    card = ("<cards><edge name='left'><strip size='160'><card type='pages' /><card type='filters' />"
            "<card type='marks' /></strip></edge><edge name='top'><strip size='2147483647'><card type='columns' />"
            "</strip><strip size='2147483647'><card type='rows' /></strip><strip size='31'><card type='title' />"
            "</strip></edge></cards>")
    L = ["<?xml version='1.0' encoding='utf-8' ?>",
         "<workbook" + (" locale='en_US'" if LANG == "en" else "") + " original-version='18.1' source-build='2026.2.0 (20262.26.0528.2205)' source-platform='mac' "
         "version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>",
         "<document-format-change-manifest><SheetIdentifierTracking /><SortTagCleanup />"
         "<WindowsPersistSimpleIdentifiers /></document-format-change-manifest>",
         "<preferences />", "<datasources>"]
    L += [d.xml() for d in dss]
    L += ["</datasources>", "<worksheets>"]
    L += [s.xml() for s in sheets]
    L += ["</worksheets>", "<dashboards>", f"<dashboard name='{esc(dash_name)}'>", "<style />",
          "<size maxheight='900' maxwidth='1200' minheight='900' minwidth='1200' sizing-mode='fixed' />",
          "<datasources />", "<zones><zone h='100000' id='100' type-v2='layout-basic' w='100000' x='0' y='0'>"]
    L += Z
    L += ["</zone></zones>", f"<simple-id uuid='{gid(title, dash_name)}' />", "</dashboard>", "</dashboards>",
          "<windows>", f"<window class='dashboard' maximized='true' name='{esc(dash_name)}'><viewpoints>"]
    L += [f"<viewpoint name='{esc(s.name)}' />" for s in sheets]
    L += ["</viewpoints><active id='-1' />", f"<simple-id uuid='{gid(title, dash_name)}' />", "</window>"]
    for s in sheets:
        L.append(f"<window class='worksheet' name='{esc(s.name)}'>{card}<viewpoint><zoom type='entire-view' />"
                 f"</viewpoint><simple-id uuid='{gid(s.name)}' /></window>")
    L += ["</windows>", "</workbook>"]
    return "\n".join(L)


# ----------------------------------------------------------------- fields of the published data sources
def unbracket(name: str) -> str:
    """[order_date] -> order_date. A name without the outer brackets is kept as it is."""
    return name[1:-1] if name.startswith("[") and name.endswith("]") else name


class Source:
    """One rpt_ data source as published: its content URL and the field names of its .tds."""

    def __init__(self, short: str, content_url: str, tds: str):
        self.short, self.content_url = short, content_url
        root = ET.fromstring(tds.split("?>", 1)[1] if tds.lstrip().startswith("<?xml") else tds)
        self.names: set[str] = set()
        self.captions: dict[str, list[str]] = {}
        for el in root.iter():
            if el.tag == "column" and el.get("name"):
                n = unbracket(el.get("name"))
                self.names.add(n)
                if el.get("caption"):
                    self.captions.setdefault(el.get("caption"), []).append(n)
            elif el.get("current-name"):
                self.names.add(unbracket(el.get("current-name")))

    def col(self, en: str) -> str:
        n = JA_COLUMNS[en] if LANG == "ja" else en
        if n not in self.names:
            raise SystemExit(f"{PREFIX}{self.short}: no column [{n}]")
        return n

    def calc(self, en: str) -> str:
        cap = JA_CALCS[en] if LANG == "ja" else en
        hits = self.captions.get(cap, [])
        if len(hits) != 1:
            raise SystemExit(f"{PREFIX}{self.short}: expected one field named '{cap}', found {len(hits)}")
        return hits[0]

    def m(self, en: str) -> tuple[str, str]:
        """A calculated field of the data source: its internal name and its name as published."""
        return self.calc(en), JA_CALCS[en] if LANG == "ja" else en

    def taken(self) -> set[str]:
        return self.names | set(self.captions)


def label_dim(ds, src, en_col, mapping, calc_name, caption, coded=False):
    """A dimension shown with readable labels. The English edition stores codes, which a CASE turns into
    labels. The Japanese edition already stores Japanese labels, except in id columns (coded=True)."""
    col = ds.string(src.col(en_col))
    if LANG == "ja" and not coded:
        return col
    return ds.calc(calc_name, caption, case(col, mapping), [col], datatype="string", role="dimension", typ="nominal")


SOURCES = ["billing", "sales_orders", "customers", "web_analytics", "marketing", "merchandising",
           "shipments", "inventory", "returns_refunds", "support"]
TITLES = {"A": "SampleHyperStore 経営の月次レビュー", "B": "SampleHyperStore 需要とデジタル",
          "C": "SampleHyperStore オペレーションと顧客体験"}
TITLES_EN = {"A": "SampleHyperStore Executive Monthly Review", "B": "SampleHyperStore Demand and Digital",
             "C": "SampleHyperStore Operations and Customer Experience"}
FILES = {"A": "monitor_exec", "B": "monitor_demand", "C": "monitor_ops"}


def check_names(dss, src) -> None:
    """The calculated fields added here must not reuse a field name of the published data source."""
    for d in dss:
        taken = {n.casefold() for n in src[d.key].taken()}  # Tableau matches field names regardless of case
        clash = [f.caption or f.name for f in d.fields.values()
                 if f.formula is not None and (f.name.casefold() in taken or (f.caption or "").casefold() in taken)]
        if clash:
            raise SystemExit(f"{d.caption}: these names are already used by the data source: {clash}")


def new_ds(src: dict, short: str) -> "DS":
    return DS(short, PREFIX + short, src[short].content_url)


def build(src: dict) -> dict[str, str]:
    """The three workbooks as TWB text, keyed A, B, C."""
    out = {}
    # ---------------- A: 経営の月次レビュー ----------------
    s = src["billing"]
    bil = new_ds(src, "billing")
    rev_b = bil.measure(*s.m("Revenue"), USD)
    tgt_b = bil.measure(*s.m("Sales Target"), USD)
    fm = bil.string(s.col("fiscal_month"))
    # fiscal_month is "FY2025-P10"; FY2025 starts in February 2025, so P10 is November 2025.
    fmd = bil.calc("Calc_wb_fiscal_month_start", "会計月の初日",
                   f"DATEADD('month', INT(RIGHT([{fm}], 2)) - 1, MAKEDATE(INT(MID([{fm}], 3, 4)), 2, 1))",
                   [fm], datatype="date", role="dimension", typ="ordinal")
    reg = label_dim(bil, s, "sales_region_id", REGION, "Calc_wb_region", "営業地域", coded=True)
    att = bil.calc("Calc_wb_attainment", "目標達成率", f"[{rev_b}] / [{tgt_b}]", [rev_b, tgt_b], fmt=PCT)
    low = bil.calc("Calc_wb_attainment_low", "達成率90%未満", f"[{att}] < 0.9", [att], datatype="boolean",
                   typ="nominal")
    bil.palettes.append((f"usr:{low}:nk", {"true": RED, "false": BAR}, True))

    s = src["sales_orders"]
    so = new_ds(src, "sales_orders")
    rev_s = so.measure(*s.m("Revenue"), USD)
    od_s = so.date(s.col("order_date"))
    ch_s = label_dim(so, s, "channel", CHANNEL, "Calc_wb_channel", "チャネル")
    so.palettes.append((f"none:{ch_s}:nk", {"Web": ACCENT, "アプリ": MAIN, "マーケットプレイス": BAR, "法人": LIGHT}, False))

    s = src["customers"]
    cu = new_ds(src, "customers")
    oc = cu.measure(*s.m("Ordering Customers"), INT, datatype="integer")
    rr = cu.measure(*s.m("Repeat Customer Rate"), PCT)
    od_c = cu.date(s.col("order_date"))

    a_kpis = [kpi("請求の売上（FY2025-P10）", bil, rev_b, fmd, "請求の売上（FY2025-P10）", "ratio", extra=("目標達成率", att)),
              kpi("受注の売上（2025年11月）", so, rev_s, od_s, "受注の売上（2025年11月）", "ratio"),
              kpi("注文顧客数（2025年11月）", cu, oc, od_c, "注文顧客数（2025年11月）", "ratio"),
              kpi("リピート顧客率（全期間）", cu, rr, None, "リピート顧客率（全期間）")]
    c1 = titled(line("請求の売上と目標（会計月ごと）", bil, [(rev_b, ACCENT), (tgt_b, LIGHT)], fmd, "請求の売上"),
                "請求の売上と目標（会計月ごと）", [(ACCENT, "売上"), (GRAY_TXT, "目標")])
    c2 = titled(bar("地域別の目標達成率（FY2025 の2〜11月累計）", bil, reg, att, "目標達成率", flag=low),
                "地域別の目標達成率（FY2025 2〜11月累計）", [(RED, "90%未満")])
    string_filter(c2, c2.inst("none", fm, "nk"), [f"FY2025-P{p:02d}" for p in range(1, 11)])
    c3 = titled(line("チャネル別の受注の売上（注文月ごと）", so, [(rev_s, MAIN)], od_s, "受注の売上", color_dim=ch_s),
                "チャネル別の受注の売上（注文月ごと）", [(ACCENT, "Web"), (MAIN, "アプリ"), (BAR, "マーケットプレイス"), (LIGHT, "法人")])
    c4 = titled(line("注文顧客数（注文月ごと）", cu, [(oc, MAIN)], od_c, "注文顧客数"), "注文顧客数（注文月ごと）")
    check_names([bil, so, cu], src)
    out["A"] = workbook("A", "経営の月次レビュー",
                        "2025年11月時点の定点観測。KPI は2025年11月（請求は会計月 FY2025-P10）の値と前年同月比。",
                        [bil, so, cu], a_kpis, [c1, c2, c3, c4], [60000, 40000])

    # ---------------- B: 需要とデジタル ----------------
    s = src["web_analytics"]
    web = new_ds(src, "web_analytics")
    ses = web.measure(*s.m("Sessions"), INT, datatype="integer")
    trx = web.measure(*s.m("Transactions"), INT, datatype="integer")
    nor = web.measure(*s.m("No-results Rate"), PCT)
    oos = web.measure(*s.m("Out-of-stock View Share"), PCT)
    sd = web.date(s.col("session_start_date"))
    cvr = web.calc("Calc_wb_cvr", "CVR", f"[{trx}] / [{ses}]", [trx, ses], fmt="p0.00%")

    s = src["marketing"]
    mk = new_ds(src, "marketing")
    spend = mk.measure(*s.m("Spend"), USD)
    roas = mk.measure(*s.m("Platform ROAS"), DEC2)
    rd = mk.date(s.col("report_date"))
    mch = label_dim(mk, s, "marketing_channel", MKT, "Calc_wb_mkt_channel", "マーケティングチャネル")

    s = src["merchandising"]
    me = new_ds(src, "merchandising")
    mdr = me.measure(*s.m("Markdown Rate"), PCT)
    od_m = me.date(s.col("order_date"))

    b_kpis = [kpi("セッション数（2025年11月）", web, ses, sd, "セッション数（2025年11月）", "ratio"),
              kpi("CVR（2025年11月）", web, cvr, sd, "CVR（2025年11月）", "diff_pct"),
              kpi("広告費（2025年11月）", mk, spend, rd, "広告費（2025年11月）", "ratio"),
              kpi("媒体 ROAS（2025年11月）", mk, roas, rd, "媒体 ROAS（2025年11月）", "diff")]
    b_charts = [
        titled(line("セッション数（月ごと）", web, [(ses, MAIN)], sd, "セッション数"), "セッション数（月ごと）"),
        titled(line("CVR（月ごと）", web, [(cvr, MAIN)], sd, "CVR"), "CVR（月ごと）"),
        titled(line("広告費（月ごと）", mk, [(spend, MAIN)], rd, "広告費"), "広告費（月ごと）"),
        titled(bar("媒体 ROAS（チャネル別・2025年11月）", mk, mch, roas, "媒体 ROAS", month=(rd, "2025-11-01")),
               "媒体 ROAS（チャネル別・2025年11月）"),
        titled(line("検索と在庫の見え方（月ごと）", web, [(oos, ACCENT), (nor, BAR)], sd, "割合"),
               "検索と在庫の見え方（月ごと）", [(ACCENT, "欠品閲覧割合"), (GRAY_TXT, "該当なし率")], wrap=True),
        titled(line("値下げ率（月ごと）", me, [(mdr, MAIN)], od_m, "値下げ率"), "値下げ率（月ごと）")]
    check_names([web, mk, me], src)
    out["B"] = workbook("B", "需要とデジタル", "2025年11月時点の定点観測。KPI は2025年11月の値と前年同月との比較。",
                        [web, mk, me], b_kpis, b_charts, [33334, 33333, 33333])

    # ---------------- C: オペレーションと顧客体験 ----------------
    s = src["shipments"]
    sh = new_ds(src, "shipments")
    otr = sh.measure(*s.m("On-time Rate"), PCT)
    shd = sh.date(s.col("shipped_date"))
    car = sh.string(s.col("carrier_name"))
    late = sh.calc("Calc_wb_ontime_low", "定時配達率80%未満", f"[{otr}] < 0.8", [otr], datatype="boolean", typ="nominal")
    sh.palettes.append((f"usr:{late}:nk", {"true": RED, "false": BAR}, True))

    s = src["inventory"]
    inv = new_ds(src, "inventory")
    sor = inv.measure(*s.m("Stockout Rate"), PCT)
    snd = inv.date(s.col("snapshot_date"))
    wh = label_dim(inv, s, "warehouse_id", WAREHOUSE, "Calc_wb_warehouse", "倉庫", coded=True)
    inv.palettes.append((f"none:{wh}:nk", {"東倉庫": ACCENT, "中央倉庫": MAIN, "西倉庫": LIGHT}, False))

    s = src["returns_refunds"]
    rt = new_ds(src, "returns_refunds")
    rqu = rt.measure(*s.m("Requested Units"), INT, datatype="integer")
    rqd = rt.date(s.col("requested_date"))
    rsn = label_dim(rt, s, "return_reason", REASON, "Calc_wb_reason", "返品理由")

    s = src["support"]
    sp = new_ds(src, "support")
    tix = sp.measure(*s.m("Tickets"), INT, datatype="integer")
    crd = sp.date(s.col("created_date"))
    tid = sp.string(s.col("ticket_id"))
    cat = label_dim(sp, s, "category", TICKET, "Calc_wb_category", "問い合わせカテゴリ")
    t25 = sp.calc("Calc_wb_tickets_2511", "問い合わせ件数（2025年11月）",
                  f"COUNTD(IF [{crd}] >= #2025-11-01# AND [{crd}] < #2025-12-01# THEN [{tid}] END)",
                  [crd, tid], datatype="integer", fmt=INT)
    t24 = sp.calc("Calc_wb_tickets_2411", "問い合わせ件数（2024年11月）",
                  f"COUNTD(IF [{crd}] >= #2024-11-01# AND [{crd}] < #2024-12-01# THEN [{tid}] END)",
                  [crd, tid], datatype="integer", fmt=INT)
    surge = sp.calc("Calc_wb_tickets_surge", "前年同月の1.5倍以上", f"[{t25}] >= 1.5 * [{t24}]", [t25, t24],
                    datatype="boolean", typ="nominal")
    sp.palettes.append((f"usr:{surge}:nk", {"true": RED, "false": BAR}, True))

    c_kpis = [kpi("定時配達率（2025年11月の出荷）", sh, otr, shd, "定時配達率（2025年11月の出荷）", "diff_pct"),
              kpi("欠品率（全倉庫・2025年11月）", inv, sor, snd, "欠品率（全倉庫・2025年11月）", "diff_pct"),
              kpi("返品申請数量（2025年11月）", rt, rqu, rqd, "返品申請数量（2025年11月）", "ratio"),
              kpi("問い合わせ件数（2025年11月）", sp, tix, crd, "問い合わせ件数（2025年11月）", "ratio")]
    c_charts = [
        titled(line("定時配達率（出荷月ごと）", sh, [(otr, MAIN)], shd, "定時配達率"), "定時配達率（出荷月ごと）"),
        titled(bar("配送業者別の定時配達率（2025年11月）", sh, car, otr, "定時配達率",
                   month=(shd, "2025-11-01"), flag=late),
               "配送業者別の定時配達率（2025年11月）", [(RED, "80%未満")], wrap=True),
        titled(bar("カテゴリ別の問い合わせ（2025年11月）", sp, cat, t25, "問い合わせ件数", flag=surge),
               "カテゴリ別の問い合わせ（2025年11月）", [(RED, "前年の1.5倍以上")], wrap=True),
        titled(line("欠品率（倉庫別・月ごと）", inv, [(sor, MAIN)], snd, "欠品率", color_dim=wh),
               "欠品率（倉庫別・月ごと）", [(ACCENT, "東倉庫"), (MAIN, "中央倉庫"), (LIGHT, "西倉庫")], wrap=True),
        titled(line("返品申請数量（申請月ごと）", rt, [(rqu, MAIN)], rqd, "返品申請数量"), "返品申請数量（申請月ごと）"),
        titled(bar("返品理由別の申請数量（2025年11月）", rt, rsn, rqu, "返品申請数量", month=(rqd, "2025-11-01")),
               "返品理由別の申請数量（2025年11月）")]
    check_names([sh, inv, rt, sp], src)
    out["C"] = workbook("C", "オペレーションと顧客体験", "2025年11月時点の定点観測。KPI は2025年11月の値と前年同月との比較。",
                        [sh, inv, rt, sp], c_kpis, c_charts, [33334, 33333, 33333])
    for txt in out.values():
        ET.fromstring(txt.split("?>", 1)[1])  # well-formed or raise
    return out


def configure(lang: str, server_url: str, site: str) -> None:
    global LANG, SERVER, SITE, SP
    LANG, SITE = lang, site
    SERVER = re.sub(r"^https?://", "", server_url).rstrip("/")
    SP = "　" if lang == "ja" else "   "  # a full-width space in Japanese


# ----------------------------------------------------------------- publish
def publish(server, project_id: str, name: str, twb: Path, overwrite: bool):
    import tableauserverclient as TSC
    item = TSC.WorkbookItem(project_id=project_id, name=name, show_tabs=True)
    mode = TSC.Server.PublishMode.Overwrite if overwrite else TSC.Server.PublishMode.CreateNew
    return server.workbooks.publish(item, str(twb), mode)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rpt-project", required=True, help='project path that holds the rpt_ data sources, e.g. "SampleHyperStore/marts"')
    ap.add_argument("--project", required=True, help='project path for the workbooks, e.g. "SampleHyperStore"')
    ap.add_argument("--overwrite", action="store_true", help="replace workbooks that already exist")
    ap.add_argument("--dry-run", action="store_true", help="download the .tds files and write the .twb files; do not publish")
    ap.add_argument("--data", help="dataset folder (default: en; the Japanese edition: ../../ja)")
    a = ap.parse_args()
    lang = "ja" if dataset_dir(a.data).name == "ja" else "en"

    import tableauserverclient as TSC
    from tableau_auth import load_credentials, signed_in_server

    cred = load_credentials()
    configure(lang, cred["server_url"], cred["site_name"])
    titles = TITLES if lang == "ja" else TITLES_EN
    with signed_in_server() as server:
        rpt = find_project(server, a.rpt_project)
        project = find_project(server, a.project)
        in_rpt = {d.name: d for d in TSC.Pager(server.datasources) if d.project_id == rpt.id}
        missing = [PREFIX + s for s in SOURCES if PREFIX + s not in in_rpt]
        if missing:
            raise SystemExit(f"not in {a.rpt_project}: {missing}")
        d = WORK / "tds"
        d.mkdir(parents=True, exist_ok=True)
        src = {}
        for short in SOURCES:
            ds = in_rpt[PREFIX + short]
            path = Path(server.datasources.download(ds.id, filepath=str(d / short), include_extract=False))
            if path.suffix == ".tdsx":
                z, _, txt = read_tdsx(path)
                z.close()
            else:
                txt = path.read_text(encoding="utf-8")
            path.unlink()
            src[short] = Source(short, ds.content_url, txt)
        twbs = build(src)
        existing = {w.name: w for w in TSC.Pager(server.workbooks) if w.project_id == project.id}
        for key, txt in twbs.items():
            out = WORK / f"{FILES[key]}_{lang}.twb"
            out.write_text(txt, encoding="utf-8")
            name = titles[key]
            print(f"[build] {name} -> {out.relative_to(SETUP)}")
            if a.dry_run:
                continue
            if name in existing and not a.overwrite:
                print(f"[skip] {name}: already in {a.project} (use --overwrite to replace it)")
                continue
            wb = publish(server, project.id, name, out, overwrite=name in existing)
            print(f"[publish] {name}: {wb.webpage_url}")
        if a.dry_run:
            print("dry run: nothing published")


if __name__ == "__main__":
    main()
