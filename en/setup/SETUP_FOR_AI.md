# SampleHyperStore setup — instructions for an AI agent

You are helping a user put SampleHyperStore on their own Tableau Cloud site, so that they can ask an AI agent (through Tableau MCP) analysis questions about it. Read this whole file before acting. Work from the folder `en/setup/`.

## What you will build

```
Project A (raw layer)      24 published data sources "SampleHyperStore - <table>", one per CSV,
                           with column display names and column descriptions          <- script
Project B (rpt_ layer)     11 published data sources "rpt_samplehyperstore__<dept>", each composed
                           from raw-layer data sources, with 94 calculated fields
                           and their descriptions                                     <- script
Tableau Knowledge (opt.)   a graph over the 35 data sources + 32 Business Preferences <- web UI + Tableau MCP
Sample dashboards (opt.)   3 workbooks, one dashboard each, on the rpt_ data sources  <- script
```

The 24 tables are: products, orders, order_lines, shipments, shipment_lines, returns, refunds, invoices, invoice_lines, credit_memos, web_sessions, web_searches, customers, campaigns, campaign_daily, promotions, promotion_products, support_tickets, inventory_daily, suppliers, purchase_orders, purchase_order_lines, receipts, sales_targets. Their CSVs are in `../csv/in_use/`.

## Rules

- **Ask the user before every step that writes to Tableau** (publish, overwrite, Knowledge writes). Say which project and which data sources.
- **Never ask for, or accept, a password or token in chat.** Sign-in happens in the user's browser.
- **Use a new, empty project for the first setup.** Do not publish over data sources that already exist on the site. Updating this dataset's own raw data sources after the CSVs were regenerated is the exception: follow "Data sources that already exist" in step 1.
- VizQL Data Service allows about 100 requests per hour per Creator. `query-datasource` and `get-datasource-metadata` both use it. Read metadata with `scripts/check_metadata.py` (Metadata API) and keep queries to the checks below.
- Do not edit `../csv/`. The files are checked against `../SHA256SUMS`.

## Prerequisites (confirm with the user)

| Need | Why |
|---|---|
| Tableau Cloud, Creator role, permission to publish to two projects | publishing |
| Python 3.10+ on the user's machine | scripts |
| Tableau MCP connected to this AI agent | checks, Business Preferences |
| Tableau+ (Knowledge enabled) — optional | step 6 only |

## Step 0. Prepare

1. **Ask the user which edition to set up**, and use it for every script below:

   | Edition | Folder | `--data` | Status |
   |---|---|---|---|
   | English | `en` | (omit) | raw layer: the first 12 raw data sources tested on a fresh project, the other 12 added to an existing setup. rpt_ layer: all 11 composed by `compose_rpt.py` in a fresh project from those raw data sources and checked against the totals in step 3 (2026-12) |
   | Japanese | `ja` | `--data ../../ja` | same structure and numbers; steps 0–3 tested on a fresh project, totals equal to the English ones (2026-12). Step 6 untested |

   The Japanese edition has Japanese column names, values, descriptions, calculated-field names and Business Preferences. Data source names stay English. `compose_rpt.py` reads `metadata/rpt_layer.json` from the chosen edition. Tableau Knowledge officially supports English only, so Knowledge results on the Japanese edition may be weaker.
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in `SERVER` and `SITE_NAME` (ask the user for these two values; they are not secret).
4. `python scripts/tableau_auth.py status` — if no session is cached, the first script run opens the browser for sign-in.
5. Create the projects. Ask the user under which existing project to put them (for example a sandbox project), then:

   ```
   python scripts/create_projects.py --parent "<parent project path>"
   ```

   This creates the structure below and prints the two paths you will use. Tableau MCP cannot create projects. If the script is refused (it needs site admin, or project leader on the parent), ask the user to create the same three projects in the web UI.

   ```
   <parent>/
     <yyyymmdd>_SampleHyperStore/
       raw/     24 data sources "SampleHyperStore - <table>"
       marts/   11 data sources "rpt_samplehyperstore__<dept>"
   ```

   Do not put the data sources in a project that already holds other "SampleHyperStore" data sources: an AI agent that lists data sources would see both.

## Step 1. Publish the raw layer (script)

```
python scripts/publish_raw.py --project "<raw project path>" --dry-run   # builds .hyper files only
python scripts/publish_raw.py --project "<raw project path>"
```

For each table the script publishes a .hyper extract, writes display names and descriptions from `metadata/raw_layer.json` into the data source, overwrites it, downloads it again and checks every column. It ends with `done`, or lists tables to look at; details are in `work/raw/report.json`. It also removes the "Number of Records" field that Tableau adds to a published .hyper, so the rpt_ data sources do not inherit it.

Check without spending query quota: `python scripts/check_metadata.py --project "<raw project path>" --layer raw` (Metadata API; the catalog can lag a few minutes behind a publish). Optionally query row counts for two or three data sources with Tableau MCP:

| Data source | Rows | | Data source | Rows |
|---|---:|---|---|---:|
| products | 202 | | invoices | 32,568 |
| orders | 31,281 | | invoice_lines | 68,616 |
| order_lines | 71,007 | | credit_memos | 6,717 |
| shipments | 32,568 | | web_sessions | 455,057 |
| shipment_lines | 68,616 | | web_searches | 100,524 |
| returns | 6,680 | | refunds | 6,493 |
| customers | 16,008 | | support_tickets | 6,587 |
| campaigns | 82 | | campaign_daily | 9,295 |
| promotions | 59 | | promotion_products | 821 |
| inventory_daily | 575,899 | | suppliers | 20 |
| purchase_orders | 5,837 | | purchase_order_lines | 13,044 |
| receipts | 13,766 | | sales_targets | 584 |

### Data sources that already exist

After the CSVs were regenerated, update raw data sources that already exist in one of two ways. Both keep each data source's id. Neither writes to the rpt_ data sources, but both need each rpt_ data source that uses the table republished from the web editor afterwards: after `--replace` without changes, after `--republish` with relationships and formulas redrawn (more work). Recomposing the rpt_ data sources with `compose_rpt.py --overwrite` (step 2) instead has not been tried after `--replace` or `--republish`.

**The columns did not change: `--replace --tables <table>`.** The script empties each table and loads the new rows in one job ("Update Data in Hyper Data Source" in the REST API). The data source definition is not republished: the logical table, display names and descriptions stay.

Before writing anything, the script compares every table's columns with `columns.yaml` and stops if a table differs; use `--republish` for that table. `--dry-run` only builds the .hyper files: the comparison needs a sign-in. For the Japanese edition add `--data ../../ja` to every command in this section; without it no column matches and the script says so.

The rpt_ data sources keep reading the old rows until they are published again. Open each rpt_ data source that uses the table in the web editor and publish it over the same data source without changing anything. Its relationships, calculated fields and descriptions stay. The publish dialog lists the rpt_ data source's own calculated fields and descriptions as changes ("overrides"); this is expected. Then run the totals query in step 3.

**The columns changed: `--republish --tables <table>`.** The script publishes the new .hyper over each data source and writes the metadata again. Each rpt_ data source that uses the table needs the web editor afterwards: it either loses the table (queries no longer find the calculated fields that read it) or keeps reading the old rows until it is published again, and then loses the table. Check its descriptions with `check_metadata.py --layer rpt` and run `describe_rpt.py --datasources <dept>` only if they are missing (see the script's docstring). Then open each one in the web editor and:

1. Refresh the data source (toolbar) if the table's new columns are missing. After the refresh the table stands apart from the tree.
2. If the tables stand apart (several base tables), draw every relationship again with the keys in step 2. In our runs a computer-use agent's drag registered only from the table at the top of the canvas; a person draws the rest.
3. In the Scratchpad, every calculated field that reads the table shows "!". Edit each one, replace the whole formula with the one in `metadata/rpt_layer.json`, and wait for "The calculation is valid."
4. Publish over the same data source. The descriptions are kept.

Then run the totals query in step 3.

**"Number of Records" left over from an earlier publish.** A raw data source published by an earlier version of the script may still have a "Number of Records" field, and the rpt_ data sources that use it show "Number of Records" or "Number of Records (<data source>)". The web editor cannot delete these fields from the rpt_ data source; it can only hide them. Remove them at the source instead: run `--update --tables <table>` for those raw data sources, then open each rpt_ data source that uses them in the web editor and publish it without changes. The fields disappear when the web editor opens the data source, and relationships, calculated fields and row counts stay.

**When a run ends with `check these tables`.** Look up each listed table in `work/raw/report.json`:

- `failed`: the run stopped at this table, and the tables after it were not processed. Run the same command again for these tables (replacing rows twice gives the same result). On the first publish, delete the table's data source in the web UI first if it was created.
- `missing_caption_or_description` or `numrec_after` above 0: run `--update --tables <table>`.
- `tds_unchanged: false` (`--replace`): compare `work/raw/<table>/before.tds` and `after.tds` before going on.

Do not delete a raw data source that rpt_ data sources use: a new one gets a new id and the rpt_ data sources lose the table.

## Step 2. Compose the 11 rpt_ data sources (script)

```
python scripts/compose_rpt.py --raw-project "<raw project path>" --project "<rpt_ project path>" --dry-run
python scripts/compose_rpt.py --raw-project "<raw project path>" --project "<rpt_ project path>"
```

For each data source in `metadata/rpt_layer.json` the script downloads the .tds (no extract) of the raw data sources it uses, writes a .tds that relates them, and publishes it through the REST API with its description. The .tds holds one tree from the root, the relationships and keys below, and the calculated fields with their descriptions. `--dry-run` downloads and writes the files to `work/compose/` without publishing. To do one data source first, add `--datasources billing`. Nothing needs the web editor.

What the script relies on:

- Tableau assigns each raw data source's logical-table id when it is published. The script reads it from the downloaded .tds; the relationships do not work without it.
- A column whose name is already taken by a table added earlier is named "<Column> (<table>.csv)", in the order root, then `parent_tables`. The formulas in the JSON use that suffix (for example `[Order Id (order_lines.csv)]` in sales_orders). `publish_raw.py` names each raw data source's logical table "<table>.csv" for this.
- The publish request lists the parent data sources (`parentDataSourceUrls`, REST API 3.29 and later).

| rpt_ data source | Base table (root) | Relationships |
|---|---|---|
| rpt_samplehyperstore__billing | invoices | invoices →(Invoice Id) invoice_lines →(Product Id) products; invoice_lines →(Invoice Line Id) credit_memos; invoices →(Sales Region Id, Channel, Fiscal Month) sales_targets; invoices →(Order Id) orders |
| rpt_samplehyperstore__sales_orders | products | products →(Product Id) order_lines →(Order Id) orders |
| rpt_samplehyperstore__merchandising | products | same as sales_orders; products →(Product Id) promotion_products →(Promotion Id) promotions |
| rpt_samplehyperstore__shipments | products | products →(Product Id) shipment_lines →(Shipment Id) shipments |
| rpt_samplehyperstore__returns_refunds | returns | returns →(Product Id) products; returns →(Return Id) refunds |
| rpt_samplehyperstore__web_analytics | web_sessions | web_sessions →(Session Id) web_searches |
| rpt_samplehyperstore__support | support_tickets | support_tickets →(Shipment Id) shipments |
| rpt_samplehyperstore__inventory | inventory_daily | inventory_daily →(Product Id) products |
| rpt_samplehyperstore__procurement | purchase_order_lines | purchase_order_lines →(Po Id) purchase_orders →(Supplier Id) suppliers; purchase_order_lines →(Po Line Id) receipts; purchase_order_lines →(Product Id) products |
| rpt_samplehyperstore__marketing | campaigns | campaigns →(Campaign Id) campaign_daily; campaigns →(Promotion Id) promotions; campaigns →(Campaign Id) web_sessions |
| rpt_samplehyperstore__customers | customers | customers →(Customer Id) orders; customers →(Customer Id) web_sessions |

A data source that already exists in the rpt_ project is skipped. `--overwrite` replaces it and keeps its id; the data source is rebuilt from the JSON, so anything changed in the web editor since is lost.

## Step 3. Check the rpt_ data sources

`python scripts/check_metadata.py --project "<rpt_ project path>" --layer rpt` shows, for each data source, the calculated fields, whether each formula matches, their descriptions and the data source description. (Prefer this to `get-datasource-metadata` in Tableau MCP, which calls VizQL Data Service and counts against the query quota.) Then one query per data source (no dimensions) against these totals:

| Data source | Field | Expected |
|---|---|---:|
| sales_orders | Units | 111,008 |
| merchandising | Units / Order Lines / Promoted SKUs | 115,435 / 71,007 / 199 |
| shipments | Units | 110,762 |
| returns_refunds | Requested Units / Received Units / Refunds | 7,944 / 6,704 / 907,537.58 |
| web_analytics | Sessions / Transactions / Units Added to Cart | 455,057 / 24,484 / 191,594 |
| support | Tickets / Resolved Tickets / CSAT | 6,587 / 6,556 / 3.9102 |
| inventory | Stocked SKU-Days / Stockout SKU-Days / Net Stock Movement | 575,899 / 35,255 / 3,494 |
| procurement | Units Ordered / Units Received / Units Accepted / Inbound Freight | 148,292 / 140,382 / 139,376 / 2,613,503.93 |
| marketing | Spend / Platform Conversion Value / Sessions / Site Orders | 179,220.56 / 13,340,939.05 / 190,602 / 8,648 |
| customers | Customers / Ordering Customers / Orders / Repeat Customers | 16,008 / 12,993 / 31,281 / 7,210 |
| billing | Gross Revenue / Sales Target / Order Target | 13,347,403.19 / 13,635,600.00 / 31,502 |

Then one split check per data source with a product attribute (for example Units by Category). If a measure shows the same value in every category, the relationship to that attribute's table is not working: check the keys in `metadata/rpt_layer.json` and compose that data source again with `--overwrite`.

The 11 queries and split checks spend about 20 of the hourly VizQL Data Service requests. Run them a few at a time rather than all at once.

## Step 4. Change an rpt_ data source later

- **A change in `metadata/rpt_layer.json`** (a calculated field, a description, a relationship): run `compose_rpt.py --datasources <dept> --overwrite`, then step 3 for that data source.
- **A change in the web editor:** the data sources open in the web editor and can be edited and published over themselves; their relationships, calculated fields and descriptions stay (confirmed on billing, 2026-12, by adding one calculated field). The next `compose_rpt.py --overwrite` of that data source drops the change unless it is also in the JSON.
- **An rpt_ data source built in the web editor by an earlier version of these instructions:** its calculated-field descriptions can still be written with `python scripts/describe_rpt.py --project "<rpt_ project path>" --datasources <dept>`, followed by a republish from the web editor without changes (see the script's docstring). Composing it again with `compose_rpt.py --overwrite` also works and needs no web editor, but it gives the calculated fields new internal names. If workbooks already use that data source, keep the `describe_rpt.py` path: whether their references survive the rename has not been tested.

## Step 5. Try it

The setup is usable now. Give the user `../docs/questions.md`: all 40 questions can be asked against these 11 data sources.

## Step 6. Tableau Knowledge (optional, Tableau+)

1. The user creates a knowledge graph in the web UI (a site holds up to 5 graphs): Manage Graphs → New knowledge graph → Published Data Sources → search `samplehyperstore` → select all 35 → create. It does not need to be the primary graph.
2. Find the graph id with `inspect-knowledge-context` (action `status`).
3. For each item in `metadata/business_preferences.json`, call `manage-knowledge-context` with `action: create`, `isGlobal: true`, the graph id, `name` = title, `statements` = [text]. Replace `{{RPT_PROJECT_PATH}}` with the rpt_ project path written as `A > B`. Show the user the 32 items before writing.
   If Tableau MCP cannot write them, the user can add each item in the web UI instead: open the graph → Actions → Add Business Preferences → Add Preference (Name = title, Scope = Global, Preference Rules = text). The appendix of `../docs/setup_manual.md` lists all 32.
4. Check with `inspect-knowledge-context` (action `list`, `isGlobal: true`): 32 items.
5. Knowledge reads field descriptions when a data source is published. Allow about 15 minutes after the last publish before relying on it.

Knowledge is English only. Business Preferences can only be global on this setup (attaching to a field node was refused).

## Step 7. Sample dashboards (optional)

Three workbooks with one dashboard each, built on the rpt_ data sources: Executive Monthly Review, Demand and Digital, and Operations and Customer Experience. Each shows November 2025 and the change from a year earlier. Ask the user which existing project the workbooks go to, for example the project that holds the raw and rpt_ projects.

```
python scripts/build_dashboards.py --rpt-project "<rpt_ project path>" --project "<workbook project path>" --dry-run
python scripts/build_dashboards.py --rpt-project "<rpt_ project path>" --project "<workbook project path>"
```

- The text follows the dataset: English by default, Japanese with `--data ../../ja`.
- The script downloads the 10 rpt_ data sources it uses (all but procurement) and looks up each field by name. If a field is not found, it stops with `no column` or `expected one field named` before publishing. Check in this order: `--data` matches the edition the rpt_ data sources were composed from; `--rpt-project` is the right project; only then, the data source was changed after step 2. Composing it again with `compose_rpt.py --overwrite` fixes that, but drops changes made in the web editor (step 4).
- A workbook that already exists in the project is skipped. `--overwrite` replaces it.
- `--dry-run` writes the .twb files to `work/dashboards/` and publishes nothing.

Check: open each dashboard. The KPI cards read as below in both editions:

| Dashboard | KPI values (change from a year earlier) |
|---|---|
| Executive Monthly Review | $417,323 (+10.8%, attainment 90.2%) · $549,387 (+16.6%) · 1,542 (+18.9%) · 55.5% |
| Demand and Digital | 21,991 (+15.5%) · 5.79% (+0.3pt) · $9,336 (+18.7%) · 79.83 (-3.69) |
| Operations and Customer Experience | 80.3% (-11.3pt) · 1.5% (-10.9pt) · 361 (+33.7%) · 289 (+26.8%) |

Tested on both editions (2026-12): the English edition on an existing rpt_ project, the Japanese edition on a new project set up with steps 0-2.

## When you are done

Tell the user they can remove the saved sign-in with `python scripts/tableau_auth.py logout`. The session is cached outside the repository (`%LOCALAPPDATA%\samplehyperstore` on Windows, `~/.config/samplehyperstore` elsewhere).

## Known limits

- The rpt_ data sources show the raw layer's column descriptions on their columns (confirmed through the Metadata API, 2026-11). The rpt_ layer adds only calculated-field descriptions.
- The rpt_ data sources do not take the raw layer's default aggregations: their numeric columns default to SUM (confirmed with `get-datasource-metadata`, 2026-11). This does not affect agents that query through Tableau MCP: `query-datasource` aggregates only with the function named in the query, and a field without one returns row-level values.
- `get-datasource-metadata` in Tableau MCP takes descriptions from the Metadata API; when Metadata API requests are turned off (`DISABLE_METADATA_API_REQUESTS`) or the call fails, it returns the fields without descriptions, roles or data categories, and without an error. If the result has no `role` or `dataCategory` on any field, this has happened. This is MCP behaviour, not a problem with the data sources. Check descriptions with `scripts/check_metadata.py`.
- The address of a data source page (`.../datasources/<number>`) changes on every overwrite. Open data sources by searching for their name.
