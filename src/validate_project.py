"""Verify PBIP bindings, canvas layout and the published Microsoft JSON schemas."""

import argparse
import csv
import hashlib
import json
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

from jsonschema import validators
from referencing import Registry, Resource

from build_model import CALENDAR, DATE_COLUMNS, FACT, FACT_COLUMNS, MEASURES, MODEL_FOLDER, ROOT, USER_COLUMNS, USERS
from build_report import PAGE_HEIGHT, PAGE_WIDTH, PBIP, REPORT


CACHE = ROOT / ".cache" / "powerbi" / "validation" / "schemas"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def walk(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from walk(item)
    if isinstance(value, list):
        for item in value:
            yield from walk(item)


def schema_cache(url, fetch):
    filename = CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    if not filename.exists():
        if not fetch:
            raise FileNotFoundError(f"Schema missing from local cache: {url}. Use --fetch-schemas once.")
        if urlsplit(url).hostname not in ("developer.microsoft.com", "raw.githubusercontent.com"):
            raise ValueError(f"Unexpected schema host: {url}")
        with urlopen(url, timeout=20) as response:
            data = json.load(response)
        CACHE.mkdir(parents=True, exist_ok=True)
        filename.write_text(json.dumps(data), encoding="utf-8")
    return load(filename)


def validate_schemas(documents, fetch):
    seen = {}

    def retrieve(url):
        if url not in seen:
            seen[url] = schema_cache(url, fetch)
        return Resource.from_contents(seen[url])

    registry = Registry(retrieve=retrieve)
    errors = []
    for path, content in documents.items():
        url = content.get("$schema")
        if not url:
            continue
        schema = retrieve(url).contents
        validator = validators.validator_for(schema)(schema, registry=registry)
        for error in validator.iter_errors(content):
            errors.append(f"{path.relative_to(ROOT)} {error.json_path}: {error.message}")
    if errors:
        raise ValueError("\n".join(errors))
    return len(seen)


def verify_bindings(documents):
    fields = {
        FACT: {c[0] for c in FACT_COLUMNS}, CALENDAR: {c[0] for c in DATE_COLUMNS},
        USERS: {c[0] for c in USER_COLUMNS},
    }
    definitions = "\n".join(p.read_text(encoding="utf-8-sig") for p in (MODEL_FOLDER / "definition/tables").glob("*.tmdl"))
    def names(kind):
        return {
            (quoted or plain).strip()
            for quoted, plain in re.findall(
                rf"(?m)^\t{kind} (?:'([^']+)'|([^\r\n=]+?))\s*(?:=|$)", definitions
            )
        }

    model_columns = names("column")
    model_measures = names("measure")
    ambiguous_names = {name.casefold() for name in model_columns} & {name.casefold() for name in model_measures}
    if ambiguous_names:
        raise ValueError(f"Case-insensitive measure/column name conflicts: {sorted(ambiguous_names)}")
    missing_columns = set().union(*fields.values()) - model_columns
    missing_measures = set(MEASURES) - model_measures
    if missing_columns or missing_measures:
        raise ValueError(f"Missing from written TMDL: {sorted(missing_columns | missing_measures)}")
    count = 0
    for path, content in documents.items():
        for item in walk(content):
            for kind in ("Column", "Measure"):
                node = item.get(kind)
                if not node or not isinstance(node, dict):
                    continue
                source = node.get("Expression", {}).get("SourceRef", {})
                table = source.get("Entity") or (FACT if source.get("Source") == "c" else None)
                if table is None:
                    continue
                valid = model_measures if table == FACT and kind == "Measure" else fields.get(table, ())
                if node["Property"] not in valid:
                    raise ValueError(f"Broken {kind.lower()} {table}.{node['Property']} in {path}")
                count += 1
    for measure, (dax, _, _) in MEASURES.items():
        for table, prop in re.findall(r"(Collisions|'Calendar'|'Road Users')\[([^]]+)\]", dax):
            if prop not in fields[table.strip("'")]:
                raise ValueError(f"DAX field {table}[{prop}] in {measure} does not exist")
        for ref in re.findall(r"(?<![\w'])\[([^]]+)\]", dax):
            if ref.startswith("@"):
                continue
            if ref not in model_measures:
                raise ValueError(f"DAX measure [{ref}] in {measure} does not exist")
    return count


def verify_layout(documents):
    pages = documents[REPORT / "definition/pages/pages.json"]
    if len(set(pages["pageOrder"])) != 4 or pages["activePageName"] not in pages["pageOrder"]:
        raise ValueError("Expected four unique pages with a valid active page")
    visuals = 0
    for name in pages["pageOrder"]:
        page_folder = REPORT / "definition/pages" / name
        page = documents[page_folder / "page.json"]
        if (page["width"], page["height"]) != (PAGE_WIDTH, PAGE_HEIGHT):
            raise ValueError(f"Unexpected canvas size in {page['displayName']}")
        page_visuals = [data for path, data in documents.items()
                        if path.name == "visual.json" and path.is_relative_to(page_folder)]
        if len(page_visuals) < 7 or len({v["name"] for v in page_visuals}) != len(page_visuals):
            raise ValueError(f"Missing or duplicated visuals in {page['displayName']}")
        for v in page_visuals:
            pos = v["position"]
            if (min(pos["x"], pos["y"]) < 0 or min(pos["width"], pos["height"]) <= 0 or
                pos["x"] + pos["width"] > PAGE_WIDTH or pos["y"] + pos["height"] > PAGE_HEIGHT):
                raise ValueError(f"Visual {v['name']} exceeds the {page['displayName']} canvas")
            for link in v["visual"].get("visualContainerObjects", {}).get("visualLink", []):
                target = link["properties"]["navigationSection"]["expr"]["Literal"]["Value"].strip("'")
                if target not in pages["pageOrder"]:
                    raise ValueError(f"Visual {v['name']} links to a missing page")
        visuals += len(page_visuals)
    return visuals


def verify_resources(documents):
    report = documents[REPORT / "definition/report.json"]
    for package in report["resourcePackages"]:
        for item in package["items"]:
            resource = REPORT / "StaticResources" / package["name"] / item["path"]
            if not resource.is_file():
                raise ValueError(f"Registered report resource is missing: {resource}")


def verify_project_paths(documents):
    pbir = REPORT / "definition.pbir"
    report_refs = [artifact["report"]["path"] for artifact in documents[PBIP]["artifacts"]]
    model_ref = documents[pbir]["datasetReference"]["byPath"]["path"]
    if report_refs != [REPORT.name] or (PBIP.parent / report_refs[0]).resolve() != REPORT.resolve():
        raise ValueError("The PBIP must reference the adjacent report folder")
    if model_ref != f"../{MODEL_FOLDER.name}" or (pbir.parent / model_ref).resolve() != MODEL_FOLDER.resolve():
        raise ValueError("The PBIR must reference the sibling semantic model folder")


def check_csv_inputs():
    for filename, columns in (
        ("nyc_collisions_enriched.csv", FACT_COLUMNS), ("calendar.csv", DATE_COLUMNS)
    ):
        with (ROOT / "data/processed" / filename).open(encoding="utf-8", newline="") as stream:
            header = next(csv.reader(stream))
        if not {column[1] for column in columns}.issubset(header):
            raise ValueError(f"Model inputs missing from {filename}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-schemas", action="store_true", help="Download public schema files to the local cache.")
    parser.add_argument("--static-only", action="store_true", help="Run local binding, input and layout checks.")
    options = parser.parse_args()
    files = [PBIP, REPORT / "definition.pbir",
             MODEL_FOLDER / "definition.pbism", *sorted((REPORT / "definition").rglob("*.json"))]
    documents = {path: load(path) for path in files}
    verify_project_paths(documents)
    print(f"Static checks: four pages, {verify_layout(documents)} visual definitions, "
          f"{verify_bindings(documents)} field references")
    check_csv_inputs()
    verify_resources(documents)
    if not options.static_only:
        print(f"Schema checks: {len(files)} documents, {validate_schemas(documents, options.fetch_schemas)} schemas")


if __name__ == "__main__":
    main()
