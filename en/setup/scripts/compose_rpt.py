"""Compose the rpt_ data sources from the raw-layer data sources and publish them through REST.

For each rpt_ data source in setup/metadata/rpt_layer.json:
  1. Download the .tds (no extract) of each raw data source it uses, from the raw project, and read
     three things from it: the id of its logical table, the name of its relation, and its columns
     (field names and display names). Tableau assigns the logical-table id when the raw data source
     is published, so it is read from there and cannot be known beforehand.
  2. Write a .tds that relates those published data sources: one tree from "root", the relationships
     and keys of the JSON, and the calculated fields with their descriptions. A column whose name is
     already taken by a table added earlier is suffixed " (<table>.csv)", in the order root, then
     "parent_tables"; the formulas in the JSON use that suffix.
  3. Publish it with the data source description and the list of its parent data sources
     (REST "Publish Data Source", parentDataSourceUrls, API 3.29 and later).

The raw data sources are only read. A data source that already exists in the rpt_ project is skipped
unless --overwrite is given; overwriting keeps its id, and a calculated field keeps its internal name as long as
its name in the JSON stays the same (the internal name is made from the data source and field names).

Usage (from en/setup):
    python scripts/compose_rpt.py --raw-project "SampleHyperStore/raw" --project "SampleHyperStore/marts" --dry-run
    python scripts/compose_rpt.py --raw-project "SampleHyperStore/raw" --project "SampleHyperStore/marts"
    python scripts/compose_rpt.py --raw-project "SampleHyperStore/raw" --project "SampleHyperStore/marts" --datasources billing
    python scripts/compose_rpt.py --raw-project "SampleHyperStore/raw" --project "SampleHyperStore/marts" --datasources billing --overwrite
    python scripts/compose_rpt.py --raw-project "SampleHyperStore/raw" --project "SampleHyperStore/marts" --data ../../ja

--dry-run downloads the raw .tds files and writes the rpt_ .tds files to setup/work/compose/, without publishing.
Sign-in: scripts/tableau_auth.py (browser sign-in; .env holds SERVER and SITE_NAME only).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
SETUP = HERE.parent
WORK = SETUP / "work" / "compose"
sys.path.insert(0, str(HERE))
from publish_raw import _esc, caption, dataset_dir, find_project, read_tdsx  # noqa: E402

PREFIX = "rpt_samplehyperstore__"
FCP = "_.fcp.ExtendedPublishedDataSourceUI.true..."
AGG_FUNC = re.compile(r"\b(SUM|COUNTD|COUNT|AVG|MIN|MAX|MEDIAN|ATTR)\s*\(", re.I)


# ----------------------------------------------------------------- read a raw .tds
def read_raw(txt: str, table: str) -> dict:
    """The logical-table id and relation name of a raw .tds, and its columns in order."""
    root = ET.fromstring(txt.split("?>", 1)[1] if txt.startswith("<?xml") else txt)
    objs = root.findall("./object-graph/objects/object")
    if len(objs) != 1:
        raise SystemExit(f"{table}: expected one logical table in the raw data source, found {len(objs)}")
    obj = objs[0]
    rel = obj.find("./properties/relation")
    captions = {c.get("name"): c.get("caption") for c in root.findall("./column") if c.get("caption")}
    fields = []
    for r in root.find("./connection/metadata-records"):
        if r.get("class") != "column":
            continue
        local = r.findtext("local-name")                      # e.g. [product_id]
        fields.append({"name": local[1:-1], "caption": captions.get(local) or caption(local[1:-1])})
    return {"object_id": obj.get("id"), "object_caption": obj.get("caption"),
            "relation": rel.get("name"), "fields": fields}


# ----------------------------------------------------------------- write the rpt_ .tds
def calc_name(ds: str, cap: str) -> str:
    """A stable internal name for a calculated field, so an overwrite keeps the names."""
    return "Calculation_" + str(int(hashlib.sha1(f"{ds}/{cap}".encode("utf-8")).hexdigest(), 16))[:19]


DATATYPES = {"integer", "real", "date", "datetime", "boolean", "string"}


def is_whole_count(formula: str) -> bool:
    """True when the whole formula is one COUNT(...) or COUNTD(...) call, nested parentheses allowed."""
    f = formula.strip()
    m = re.match(r"COUNTD?\s*\(", f, re.I)
    if not m:
        return False
    depth = 0
    for i in range(m.end() - 1, len(f)):
        depth += {"(": 1, ")": -1}.get(f[i], 0)
        if depth == 0:
            return i == len(f) - 1
    return False


def calc_type(field: str, formula: str, declared: str | None) -> tuple[str, str, str]:
    """(datatype, role, type) of a calculated field. A formula with an aggregate (outside a level-of-detail
    expression) is a measure, typed integer for a whole COUNT/COUNTD and real otherwise. Any other formula
    needs "datatype" in the JSON: its type cannot be told from the text."""
    if declared is not None and declared not in DATATYPES:
        raise SystemExit(f"{field}: datatype {declared!r} is not one of {sorted(DATATYPES)}")
    lod = formula.strip().startswith("{")
    if AGG_FUNC.search(formula) and not lod:
        return declared or ("integer" if is_whole_count(formula) else "real"), "measure", "quantitative"
    if declared is None:
        raise SystemExit(f"{field}: the formula has no aggregate, so give \"datatype\" "
                         f"({', '.join(sorted(DATATYPES))}) in rpt_layer.json")
    numeric = declared in ("integer", "real")
    return declared, ("measure" if numeric else "dimension"), ("quantitative" if numeric else "nominal")


def check_tree(name: str, spec: dict) -> list[str]:
    """The tables in tree order (root, then parent_tables). Stops unless the relationships make one tree
    from the root: every other table joined exactly once, from a table already in the tree."""
    order = [spec["root"]] + [t for t in spec["parent_tables"] if t != spec["root"]]
    if len(set(order)) != len(order):
        raise SystemExit(f"{name}: parent_tables lists a table twice")
    into: dict[str, list[str]] = {t: [] for t in order}
    for r in spec["relationships"]:
        bad = [t for t in (r["from"], r["to"]) if t not in into]
        if bad:
            raise SystemExit(f"{name}: relationship {r['from']} -> {r['to']} uses {bad}, not in root/parent_tables")
        if not r.get("keys"):
            raise SystemExit(f"{name}: relationship {r['from']} -> {r['to']} has no keys")
        into[r["to"]].append(r["from"])
    if into[spec["root"]]:
        raise SystemExit(f"{name}: the root {spec['root']} must not be the target of a relationship")
    reached, todo = {spec["root"]}, [spec["root"]]
    while todo:
        t = todo.pop()
        for child, parents in into.items():
            if t in parents and child not in reached:
                reached.add(child)
                todo.append(child)
    for t in order[1:]:
        if len(into[t]) != 1 or t not in reached:
            raise SystemExit(f"{name}: {t} must be joined exactly once and reachable from the root {spec['root']} "
                             f"(joined from {into[t] or 'nothing'})")
    return order


def compose(name: str, spec: dict, raws: dict[str, dict], urls: dict[str, str], root_name: str) -> str:
    """The .tds text of one rpt_ data source. raws/urls are keyed by table name, in tree order;
    root_name is the display name of the root's raw data source."""
    order = list(raws)
    conn = "sqlproxy." + uuid.uuid5(uuid.NAMESPACE_URL, name).hex[:28]
    # relation aliases must be unique: Extract, Extract1, ...
    used: dict[str, int] = {}
    alias = {}
    for t in order:
        base = raws[t]["relation"]
        alias[t] = base if base not in used else f"{base}{used[base]}"
        used[base] = used.get(base, 0) + 1
    # field names: a name taken by an earlier table gets " (<table>.csv)"
    taken_names, taken_caps, by_caption, cols = set(), set(), {}, {t: {} for t in order}
    for t in order:
        suffix = f" ({raws[t]['object_caption']})"
        for f in raws[t]["fields"]:
            new = f["name"] + suffix if f["name"] in taken_names else f["name"]
            cap = f["caption"] + suffix if f["caption"] in taken_caps else f["caption"]
            taken_names.add(new); taken_caps.add(cap)
            cols[t][f["caption"]] = (new, f["name"])                # raw caption -> (name here, name in raw)
            by_caption[cap] = new
    calcs = spec.get("calculated_fields", [])
    for c in calcs:
        if c["name"] in by_caption:
            # the formula's references would point at the calculated field itself
            raise SystemExit(f"{name}: calculated field {c['name']!r} has the name of a column or of another "
                             "calculated field; rename it in rpt_layer.json")
        by_caption[c["name"]] = calc_name(name, c["name"])

    def ref(cap: str) -> str:
        return by_caption[cap]

    def formula(text: str) -> str:
        unknown = [m for m in re.findall(r"\[([^\[\]]+)\]", text) if m not in by_caption]
        if unknown:
            raise SystemExit(f"{name}: formula refers to unknown fields {unknown}")
        return re.sub(r"\[([^\[\]]+)\]", lambda m: f"[{ref(m.group(1))}]", text)

    def key(table: str, cap: str) -> str:
        if cap not in cols[table]:
            raise SystemExit(f"{name}: key {cap!r} is not a column of {table}")
        return cols[table][cap][0]

    obj = {t: raws[t]["object_id"] for t in order}

    def relationships(ind: str) -> list[str]:
        out = [f"{ind}<relationships>"]
        for r in spec["relationships"]:
            eqs = [(f"<expression op='='><expression op='[{_esc(key(r['from'], a))}]' />"
                    f"<expression op='[{_esc(key(r['to'], b))}]' /></expression>") for a, b in r["keys"]]
            expr = eqs[0] if len(eqs) == 1 else "<expression op='AND'>" + "".join(eqs) + "</expression>"
            out += [f"{ind}  <relationship>", f"{ind}    {expr}",
                    f"{ind}    <first-end-point object-id='{_esc(obj[r['from']])}' />",
                    f"{ind}    <second-end-point object-id='{_esc(obj[r['to']])}' />", f"{ind}  </relationship>"]
        return out + [f"{ind}</relationships>"]

    root = order[0]
    L = ["<?xml version='1.0' encoding='utf-8' ?>",
         f"<datasource formatted-name='{_esc(name)}' inline='true' version='18.1' "
         "xmlns:user='http://www.tableausoftware.com/xml/user'>",
         "  <document-format-change-manifest>", f"    <{FCP}ExtendedPublishedDataSourceUI />",
         "    <ISO8601DefaultCalendarPref />", "    <ObjectModelEncapsulateLegacy />",
         "    <ObjectModelTableType />", "    <SchemaViewerObjectModel />", "  </document-format-change-manifest>",
         f"  <connection {FCP}composed-connection-name='{conn}' channel='http' class='sqlproxy' "
         f"dbname='{_esc(urls[root])}' directory='dataserver' local-dataserver='true' port='8080' "
         f"server='localhost' server-ds-friendly-name='{_esc(root_name)}' username=''>",
         "    <relation type='collection'>"]
    L += [f"      <relation connection='{conn}' name='sqlproxy' table='[sqlproxy]' type='table' />" for _ in order]
    L += ["    </relation>", "  </connection>", "  <aliases enabled='yes' />"]
    for t in order:
        L.append(f"  <column aggregation='Count' caption='{_esc(raws[t]['object_caption'])}' datatype='table' "
                 f"default-type='quantitative' name='[__tableau_internal_object_id__].[{_esc(obj[t])}]' pivot='key' "
                 "role='measure' type='quantitative' user-datatype='table' visual-totals='Default' />")
    for c in calcs:
        dt, role, typ = calc_type(f"{name}: {c['name']}", c["formula"], c.get("datatype"))
        L.append(f"  <column caption='{_esc(c['name'])}' datatype='{dt}' name='[{ref(c['name'])}]' role='{role}' type='{typ}'>")
        L.append(f"    <calculation class='tableau' formula='{_esc(formula(c['formula']))}' />")
        if c.get("description"):
            L.append(f"    <desc><formatted-text><run>{_esc(c['description'])}</run></formatted-text></desc>")
        L.append("  </column>")
    L += ["  <layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-structure='true' />",
          "  <object-graph>", "    <objects>"]
    for t in order:
        L += [f"      <object {FCP}origin-pds='{_esc(urls[t])}' caption='{_esc(raws[t]['object_caption'])}' id='{_esc(obj[t])}'>",
              "        <properties context=''>",
              f"          <relation connection='{conn}' name='sqlproxy' table='[sqlproxy]' type='table' />",
              "        </properties>", "      </object>"]
    L += ["    </objects>", *relationships("    "), "  </object-graph>",
          f"  <{FCP}data-source-tree>", "    <pds caption='' datasource-url='' name='' name-in-immediate-child=''>",
          "      <parents>"]
    L += [f"        <pds caption='{_esc(urls[t])}' datasource-url='{_esc(urls[t])}' name='{_esc(urls[t])}' "
          f"name-in-immediate-child='{_esc(urls[t])}' />" for t in order]
    L += ["      </parents>", *relationships("      "), "    </pds>", "    <name-persistence-map>", "      <relation-alias-map>"]
    L += [f"        <map alias-in-genesis-datasource='{_esc(raws[t]['relation'])}' current-alias='{_esc(alias[t])}' "
          f"genesis-datasource-name='{_esc(urls[t])}' />" for t in order]
    L += ["      </relation-alias-map>", "      <object-id-map>"]
    L += [f"        <map current-id='{_esc(obj[t])}' genesis-datasource-name='{_esc(urls[t])}' "
          f"id-in-genesis-datasource='{_esc(obj[t])}' />" for t in order]
    L += ["      </object-id-map>", "      <database-column-name-map>"]
    L += [f"        <map current-name='[{_esc(new)}]' name-in-remote-database='[{_esc(orig)}]' relation-current-alias='{_esc(alias[t])}' />"
          for t in order for new, orig in cols[t].values()]
    L += ["      </database-column-name-map>", "    </name-persistence-map>", f"  </{FCP}data-source-tree>", "</datasource>", ""]
    txt = "\n".join(L)
    ET.fromstring(txt.split("?>", 1)[1])  # well-formed or raise
    return txt


# ----------------------------------------------------------------- publish
def publish(server, project_id: str, name: str, description: str, tds: Path, parents: list[str], overwrite: bool):
    """REST Publish Data Source with parentDataSourceUrls. Returns the new data source's id."""
    import requests
    payload = (f"<tsRequest><datasource name='{_esc(name)}' description='{_esc(description)}'>"
               f"<project id='{project_id}' />"
               + "".join(f"<parentDataSourceUrls>{_esc(u)}</parentDataSourceUrls>" for u in parents)
               + "</datasource></tsRequest>")
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: name=\"request_payload\"\r\nContent-Type: text/xml\r\n\r\n{payload}\r\n"
            f"--{b}\r\nContent-Disposition: name=\"tableau_datasource\"; filename=\"{tds.name}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8") + tds.read_bytes() + f"\r\n--{b}--\r\n".encode()
    url = f"{server.datasources.baseurl}?datasourceType=tds&overwrite={'true' if overwrite else 'false'}"
    r = requests.post(url, data=body, headers={"X-Tableau-Auth": server.auth_token,
                                               "Content-Type": f"multipart/mixed; boundary={b}"}, timeout=600)
    if r.status_code != 201:
        raise SystemExit(f"{name}: publish failed ({r.status_code}): {r.text[-800:]}")
    return re.search(r'<datasource [^>]*\bid="([^"]+)"', r.text).group(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw-project", required=True, help='project path that holds the raw data sources, e.g. "SampleHyperStore/raw"')
    ap.add_argument("--project", required=True, help='project path for the rpt_ data sources, e.g. "SampleHyperStore/marts"')
    ap.add_argument("--datasources", nargs="+", help="short names, e.g. billing shipments (default: all)")
    ap.add_argument("--overwrite", action="store_true", help="replace rpt_ data sources that already exist (ids kept)")
    ap.add_argument("--dry-run", action="store_true", help="download and write the .tds files; do not publish")
    ap.add_argument("--data", help="dataset folder (default: en; the Japanese edition: ../../ja)")
    ap.add_argument("--name-format", default="SampleHyperStore - {table}", help=argparse.SUPPRESS)  # test runs only
    ap.add_argument("--prefix", default=PREFIX, help=argparse.SUPPRESS)  # test runs only
    a = ap.parse_args()

    meta = json.loads((dataset_dir(a.data) / "setup" / "metadata" / "rpt_layer.json").read_text(encoding="utf-8"))
    spec = {k[len(PREFIX):]: v for k, v in meta.items() if not k.startswith("_")}
    shorts = a.datasources or list(spec)
    unknown = [s for s in shorts if s not in spec]
    if unknown:
        raise SystemExit(f"not in rpt_layer.json: {unknown}")
    for short in shorts:  # stop on a JSON mistake before anything is downloaded or published
        check_tree(PREFIX + short, spec[short])

    import tableauserverclient as TSC
    from tableau_auth import signed_in_server

    with signed_in_server() as server:
        raw_project = find_project(server, a.raw_project)
        project = find_project(server, a.project)
        in_raw = {d.name: d for d in TSC.Pager(server.datasources) if d.project_id == raw_project.id}
        in_rpt = {d.name: d for d in TSC.Pager(server.datasources) if d.project_id == project.id}
        cache: dict[str, tuple[dict, str]] = {}
        failed = []
        for short in shorts:
            s, name = spec[short], a.prefix + short
            order = check_tree(name, s)
            missing = [t for t in order if a.name_format.format(table=t) not in in_raw]
            if missing:
                print(f"[missing] {name}: raw data sources not in {a.raw_project}: {missing}")
                failed.append(name)
                continue
            for t in order:
                if t not in cache:
                    ds = in_raw[a.name_format.format(table=t)]
                    d = WORK / "raw"
                    d.mkdir(parents=True, exist_ok=True)
                    path = Path(server.datasources.download(ds.id, filepath=str(d / t), include_extract=False))
                    z, _, txt = read_tdsx(path)
                    z.close()
                    path.unlink()
                    (d / f"{t}.tds").write_text(txt, encoding="utf-8")
                    cache[t] = (read_raw(txt, t), ds.content_url)
            raws = {t: cache[t][0] for t in order}
            urls = {t: cache[t][1] for t in order}
            txt = compose(name, s, raws, urls, a.name_format.format(table=order[0]))
            out = WORK / f"{name}.tds"
            out.write_text(txt, encoding="utf-8")
            print(f"[compose] {name}: {len(order)} tables, {len(s['relationships'])} relationships, "
                  f"{len(s.get('calculated_fields', []))} calculated fields -> {out.relative_to(SETUP)}")
            if a.dry_run:
                continue
            if name in in_rpt and not a.overwrite:
                print(f"[skip] {name}: already in {a.project} (use --overwrite to replace it)")
                continue
            luid = publish(server, project.id, name, s["datasource_description"], out, [urls[t] for t in order],
                           overwrite=name in in_rpt)
            kept = "" if name not in in_rpt else f", id kept={luid == in_rpt[name].id}"
            print(f"[publish] {name}: {luid}{kept}")
        if a.dry_run:
            print("dry run: nothing published")
        if failed:
            raise SystemExit(f"not composed: {failed}")


if __name__ == "__main__":
    main()
