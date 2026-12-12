"""Author the four-page PBIR report using native Power BI visual definitions."""

import hashlib
import json

from build_model import CALENDAR, FACT, MODEL_NAME, POWERBI, SOURCE, USERS, build as build_model, write


REPORT = SOURCE / f"{MODEL_NAME}.Report"
PBIP = SOURCE / f"{MODEL_NAME}.pbip"
THEME_FILE = "Traffic_Accidents_Risk_Intelligence_Theme.json"
BASEMAP = "nyc_borough_basemap.png"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
BACKGROUND = "#141116"
CARD = "#1C171D"
STROKE = "#362B35"
GRAPE = "#7A284B"
BURGUNDY = "#5B2333"
ROSE = "#B76E79"
MAUVE = "#A77B9B"
TEXT = "#F8F2F5"
MUTED = "#B9AAB2"
FONT = "Segoe UI"
PAGE_WIDTH, PAGE_HEIGHT = 1440, 810
NAVIGATION = (
    ("overview", "Overview", 145),
    ("patterns", "Time & Risk", 151),
    ("hotspots", "Location & Hotspots", 181),
    ("severity", "Road Users & Severity", 199),
)


def save(path, data):
    write(path, json.dumps(data, ensure_ascii=False, indent=2))


def schema(kind, version):
    return {"$schema": f"{SCHEMA}/item/report/definition/{kind}/{version}/schema.json"}


def identifier(name):
    return hashlib.sha256(name.encode()).hexdigest()[:20]


def raw_literal(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return f"{value}D"
    return "'" + value.replace("'", "''") + "'"


def expr(value):
    return {"expr": {"Literal": {"Value": raw_literal(value)}}}


def fill(color):
    return {"solid": {"color": expr(color)}}


def properties(**values):
    return {"properties": {key: value if isinstance(value, (dict, list)) else expr(value)
                           for key, value in values.items()}}


def obj(**values):
    return [properties(**values)]


def button_style(style, **values):
    return properties(**values) | {"selector": {"id": style}}


def field(table, name, kind="Column", source=False):
    return {kind: {"Expression": {"SourceRef": {"Source" if source else "Entity": table}}, "Property": name}}


def column(name, table=FACT):
    return field(table, name)


def measure(name):
    return field(FACT, name, "Measure")


def query_ref(value):
    details = next(iter(value.values()))
    return f"{details['Expression']['SourceRef']['Entity']}.{details['Property']}"


def project(value):
    key, details = next(iter(value.items()))
    projection = {"field": value, "queryRef": query_ref(value), "nativeQueryRef": details["Property"]}
    if key == "Column":
        projection["active"] = True
    return projection


def filter_base(tag, name, kind):
    return {"name": identifier(tag), "field": column(name), "type": kind, "howCreated": "User",
            "isHiddenInViewMode": True}


def exclude(name, values):
    values = [[{"Literal": {"Value": "null" if v is None else raw_literal(v)}}] for v in values]
    return filter_base("exclude-" + name, name, "Categorical") | {"filter": {
        "Version": 2, "From": [{"Name": "c", "Entity": FACT, "Type": 0}],
        "Where": [{"Condition": {"Not": {"Expression": {"In": {
            "Expressions": [field("c", name, source=True)], "Values": values,
        }}}}}],
    }}


def top_n(name, count, metric, skip=()):
    target = field("c", name, source=True)
    entity = {"Name": "c", "Entity": FACT, "Type": 0}
    subquery = {
        "Version": 2, "From": [entity], "Select": [target | {"Name": "field"}],
        "OrderBy": [{"Direction": 2, "Expression": field("c", metric, "Measure", source=True)},
                    {"Direction": 1, "Expression": target}],
        "Top": count,
    }
    if skip:
        subquery["Where"] = exclude(name, skip)["filter"]["Where"]
    return filter_base("top-" + name, name, "TopN") | {"filter": {
        "Version": 2,
        "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": subquery}}, "Type": 2}, entity],
        "Where": [{"Condition": {"In": {"Expressions": [target], "Table": {"SourceRef": {"Source": "subquery"}}}}}],
    }}


class Page:
    def __init__(self, slug, display_name):
        self.name = identifier(slug)
        self.path = REPORT / "definition" / "pages" / self.name
        self.order = 0
        self.visual_names = set()
        save(self.path / "page.json", schema("page", "2.1.0") | {
            "name": self.name, "displayName": display_name,
            "displayOption": "FitToPage", "width": PAGE_WIDTH, "height": PAGE_HEIGHT,
            "objects": {"background": obj(color=fill(BACKGROUND), transparency=0),
                        "outspace": obj(color=fill(BACKGROUND), transparency=0)},
        })

    def visual(self, slug, kind, rect, title=None, roles=None, objects=None,
               sort=None, filters=(), transparent=False, extra_container=None, sync=None, padding=12):
        self.order += 1
        name = identifier(self.name + slug)
        if name in self.visual_names:
            raise ValueError(f"Duplicate visual definition on page {self.name}: {slug}")
        self.visual_names.add(name)
        x, y, width, height = rect
        container = {
            "background": obj(show=not transparent, color=fill(CARD), transparency=0),
            "border": obj(show=not transparent, color=fill(STROKE), radius=9),
            "padding": obj(left=padding, right=padding, top=padding, bottom=padding),
            "visualHeader": obj(show=False),
            "subTitle": obj(show=False),
        }
        if title:
            container["title"] = obj(show=True, text=title, fontColor=fill(TEXT), fontSize=15,
                                     fontFamily="Segoe UI Semibold", alignment="left")
        else:
            container["title"] = obj(show=False)
        if extra_container:
            container.update(extra_container)
        visual = {"visualType": kind, "objects": objects or {}, "visualContainerObjects": container}
        if roles:
            query = {"queryState": {role: {"projections": [project(item) for item in items]}
                                    for role, items in roles.items()}}
            if sort:
                target, descending = sort
                query["sortDefinition"] = {"sort": [
                    {"field": target, "direction": "Descending" if descending else "Ascending"}
                ]}
            visual["query"] = query
            visual["drillFilterOtherVisuals"] = True
        if sync:
            visual["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        definition = schema("visualContainer", "2.9.0") | {
            "name": name, "position": {"x": x, "y": y, "width": width, "height": height,
                                       "z": self.order * 100, "tabOrder": self.order * 100},
            "visual": visual,
        }
        if filters:
            definition["filterConfig"] = {"filters": list(filters)}
        save(self.path / "visuals" / name / "visual.json", definition)

    def text(self, slug, value, rect, size, color=TEXT, bold=False):
        self.visual(slug, "textbox", rect, objects={"general": obj(paragraphs=[{
            "textRuns": [{"value": value, "textStyle": {"fontFamily": FONT, "fontSize": f"{size}px",
                          "fontWeight": "bold" if bold else "normal", "color": color}}],
            "horizontalTextAlignment": "left",
        }])}, transparent=True, padding=0)

    def shell(self, title, description, footer):
        self.text("brand", "TRAFFIC ACCIDENTS INTELLIGENCE  /  NEW YORK CITY",
                  (32, 18, 970, 23), 13, "#D39AA7", True)
        self.text("header", title, (32, 42, 940, 55), 35, bold=True)
        self.text("subtitle", description, (32, 98, 965, 23), 15, MUTED)
        x = 32
        for index, (slug, label, width) in enumerate(NAVIGATION):
            target = identifier(slug)
            self.visual("navigation" if index == 0 else f"navigation-{slug}", "actionButton",
                        (x, 127, width, 31), transparent=True, padding=0, objects={
                            "shape": [properties(tileShape="rectangleRounded", roundEdge={"expr": {"Literal": {"Value": "7L"}}}),
                                      button_style("default", tileShape="rectangleRounded")],
                            "text": [properties(show=True), button_style(
                                "default", text=label, fontColor=fill(TEXT), fontSize=12,
                                fontFamily="Segoe UI Semibold", horizontalAlignment="center")],
                            "fill": [properties(show=True),
                                     button_style("default", fillColor=fill(GRAPE if self.name == target else "#28212A")),
                                     button_style("hover", fillColor=fill(BURGUNDY))],
                            "outline": obj(show=False),
                            "icon": obj(show=False),
                        }, extra_container={"visualLink": obj(show=True, type="PageNavigation",
                                                              navigationSection=target, tooltip=f"Open {label}")})
            x += width + 10
        self.slicer("year", "Year", column("Year", CALENDAR), (1024, 60, 174, 84))
        self.slicer("borough", "Borough", column("Borough"), (1214, 60, 194, 84))
        self.text("footer", footer, (32, 767, 1376, 25), 13, MUTED)

    def slicer(self, slug, label, value, rect):
        self.visual(slug, "slicer", rect, roles={"Values": [value]}, sync=slug, padding=8, objects={
            "data": obj(mode="Dropdown"),
            "header": obj(show=True, title=label, fontColor=fill(TEXT), textSize=12, background=fill(CARD)),
            "items": obj(fontColor=fill(TEXT), background=fill("#2C232D"), textSize=12),
            "selection": obj(singleSelect=False),
        })

    def card(self, metric, rect, color=TEXT):
        self.visual(metric, "card", rect, metric, {"Values": [measure(metric)]}, {
            "labels": obj(color=fill(color), fontSize=39, fontFamily="Segoe UI Semibold",
                          labelDisplayUnits=1),
            "categoryLabels": obj(show=False),
        })

    def chart(self, slug, kind, rect, title, category, metric, color=ROSE, chronological=False,
              filters=(), tips=(), labels=False, compact=False):
        metric_field = measure(metric)
        roles = {"Category": [category], "Y": [metric_field]}
        if tips:
            roles["Tooltips"] = [measure(name) for name in tips]
        self.visual(slug, kind, rect, title, roles, {
            **({"general": obj(responsive=False)} if compact else {}),
            "categoryAxis": obj(show=True, showAxisTitle=False, labelColor=fill(MUTED), fontSize=11,
                                concatenateLabels=False, innerPadding=20, maxMarginFactor=42,
                                minimumCategoryWidth=13),
            "valueAxis": obj(show=True, showAxisTitle=False, labelColor=fill(MUTED), fontSize=10,
                             gridlineShow=True, gridlineColor=fill(STROKE)),
            "dataPoint": obj(defaultColor=fill(color)),
            "legend": obj(show=False),
            "labels": obj(show=labels, color=fill(TEXT), fontSize=10, labelDisplayUnits=1),
            **({"lineStyles": obj(strokeWidth=3, showMarker=False, lineChartType="linear")}
               if kind == "lineChart" else {}),
        }, (category if chronological else metric_field, not chronological), filters)

    def heatmap(self):
        metric = measure("Total Accidents")
        query = query_ref(metric)
        gradient = {"FillRule": {
            "Input": {"SelectRef": {"ExpressionName": query}},
            "FillRule": {"linearGradient2": {
                "min": {"color": expr("#30222F")["expr"]},
                "max": {"color": expr("#94506B")["expr"]},
                "nullColoringStrategy": {"strategy": expr("noColor")["expr"]},
            }},
        }}
        cell = {
            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": query},
            "properties": {"backColor": {"solid": {"color": {"expr": gradient}}}},
        }
        self.visual("heatmap", "pivotTable", (32, 337, 1376, 216), "Crashes by weekday and hour",
                    {"Rows": [column("Weekday")], "Columns": [column("Hour")], "Values": [metric]}, {
                        "columnHeaders": obj(backColor=fill(CARD), fontColor=fill(MUTED), fontSize=9,
                                             columnAdjustment="growToFit", autoSizeColumnWidth=True),
                        "rowHeaders": obj(backColor=fill(CARD), fontColor=fill(TEXT), fontSize=9,
                                          showExpandCollapseButtons=False),
                        "values": obj(backColorPrimary=fill("#342331"), backColorSecondary=fill("#342331"),
                                     fontColorPrimary=fill(TEXT), fontColorSecondary=fill(TEXT), fontSize=9) + [cell],
                        "grid": obj(rowPadding=1, gridHorizontal=False, gridVertical=False),
                        "subTotals": obj(rowSubtotals=False, columnSubtotals=False),
                        "grandTotal": obj(rowGrandTotal=False, columnGrandTotal=False),
                    }, (column("Weekday"), False), extra_container={"stylePreset": obj(name="None")}, padding=8)

    def map(self):
        backdrop = {"image": {
            "name": expr(BASEMAP),
            "url": {"expr": {"ResourcePackageItem": {
                "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": BASEMAP}}},
            "scaling": expr("Fit"),
        }}
        self.visual("map", "scatterChart", (32, 168, 694, 579), "NYC crash density", {
            "Category": [column("Grid cell")], "X": [measure("Map Longitude")],
            "Y": [measure("Map Latitude")], "Size": [measure("Mapped Accidents")],
            "Tooltips": [measure("Total Casualties"), measure("Fatal Accidents")],
        }, {
            "categoryAxis": obj(start=-74.27, end=-73.68, show=False, showAxisTitle=False, gridlineShow=False),
            "valueAxis": obj(start=40.48, end=40.94, show=False, showAxisTitle=False, gridlineShow=False),
            "dataPoint": obj(defaultColor=fill(ROSE), transparency=20),
            "bubbles": obj(bubbleSize=-40, preventOverflow=False, markerRangeType="magnitude"),
            "plotArea": obj(transparency=0, image=backdrop),
            "legend": obj(show=False),
        }, filters=(exclude("Grid cell", (None,)),), extra_container={"subTitle": obj(
            show=True, text="Bubble size represents the number of crashes per coordinate cell",
            fontColor=fill(MUTED), fontSize=11)})


def overview():
    page = Page("overview", "Executive Overview")
    page.shell("Executive Overview", "Reported motor vehicle collisions and human impact",
               "NYPD collision extract • Jan 2021–9 Apr 2023 • Fatality rate is the share of crashes with at least one death.")
    for index, (metric, color) in enumerate((
        ("Total Accidents", TEXT), ("Persons Injured", TEXT), ("Persons Killed", "#D99BA8"),
        ("Fatality Rate", "#D99BA8"), ("Peak Accident Hour", TEXT),
    )):
        page.card(metric, (32 + index * 278, 168, 264, 120), color)
    page.chart("trend", "lineChart", (32, 304, 786, 443), "Monthly reported crashes",
               column("Year month", CALENDAR), "Total Accidents", chronological=True,
               tips=("Persons Injured", "Persons Killed", "Accidents per Calendar Day"))
    skip = ("Unspecified", "Not reported")
    page.chart("factors", "clusteredBarChart", (834, 304, 574, 443), "Leading specified contributing factors",
               column("Factor"), "Total Accidents", color=MAUVE,
               filters=(exclude("Factor", skip), top_n("Factor", 7, "Total Accidents", skip)),
               tips=("Total Casualties", "Fatal Accidents"), labels=True)
    return page


def patterns():
    page = Page("patterns", "Time & Risk Patterns")
    page.shell("Time & Risk Patterns", "When crash reports concentrate across the week",
               "Daily averages use observed calendar days. Neither volume nor daily averages adjust for travel exposure.")
    page.chart("hour", "lineChart", (32, 168, 835, 160), "Crashes by hour of day", column("Hour"),
               "Total Accidents", chronological=True, tips=("Total Casualties",), compact=True)
    page.chart("weekday", "clusteredColumnChart", (883, 168, 525, 160), "Crashes by weekday", column("Weekday"),
               "Total Accidents", color=MAUVE, chronological=True, compact=True)
    page.heatmap()
    page.chart("seasonality", "lineChart", (32, 562, 574, 185), "Monthly crashes per day",
               column("Month", CALENDAR), "Accidents per Calendar Day", chronological=True, compact=True)
    page.chart("time-band", "clusteredColumnChart", (622, 562, 426, 185), "Crashes by time band",
               column("Time band"), "Total Accidents", color=MAUVE, chronological=True, compact=True)
    page.chart("day-type", "clusteredColumnChart", (1064, 562, 344, 185), "Daily crashes by day type",
               column("Day type", CALENDAR), "Accidents per Calendar Day", labels=True, compact=True)
    return page


def hotspots():
    page = Page("hotspots", "Location & Hotspots")
    page.shell("Location & Hotspots", "Crash volume by street and human impact by borough",
               "Map uses 0.005° coordinate cells • Crashes without coordinates stay in all applicable non-map totals.")
    page.map()
    page.chart("streets", "clusteredBarChart", (742, 168, 666, 343), "Top 10 streets by reported crashes",
               column("Street"), "Total Accidents", filters=(exclude("Street", (None,)),
               top_n("Street", 10, "Total Accidents", (None,))),
               tips=("Street Rank", "Total Casualties", "Fatal Accidents"), labels=True)
    page.chart("borough-outcomes", "clusteredBarChart", (742, 527, 666, 220), "Casualties by reported borough",
               column("Borough"), "Total Casualties", color=MAUVE,
               filters=(exclude("Borough", ("Not reported",)),),
               tips=("Total Accidents", "Persons Injured", "Persons Killed", "Coordinate Coverage"), labels=True)
    return page


def severity():
    page = Page("severity", "Road Users, Causes & Severity")
    page.shell("Road Users, Causes & Severity", "Who was hurt, and the factors and vehicles recorded",
               "Unclassified reconciles road-user counts to the reported totals • Vehicle category describes the recorded vehicle.")
    user = column("Road user", USERS)
    page.chart("injuries", "clusteredBarChart", (32, 168, 680, 232), "Nonfatal injuries by road user",
               user, "Injuries by Road User", color=MAUVE, chronological=True, labels=True)
    page.chart("deaths", "clusteredBarChart", (728, 168, 680, 232), "Deaths by road user",
               user, "Deaths by Road User", chronological=True, labels=True)
    skip = ("Unspecified", "Not reported")
    page.chart("factor-impact", "clusteredBarChart", (32, 416, 552, 331), "Casualties by specified factor",
               column("Factor"), "Total Casualties", filters=(exclude("Factor", skip),
               top_n("Factor", 6, "Total Casualties", skip)), tips=("Total Accidents", "Persons Killed"), labels=True)
    page.chart("vehicles", "clusteredBarChart", (600, 416, 408, 331), "Leading recorded vehicle categories",
               column("Vehicle category"), "Total Accidents", color=MAUVE,
               filters=(top_n("Vehicle category", 6, "Total Accidents"),), labels=True)
    page.chart("severity", "clusteredBarChart", (1024, 416, 384, 331), "Crashes by severity",
               column("Severity"), "Total Accidents", chronological=True,
               tips=("Persons Injured", "Persons Killed"), labels=True)
    return page


def build():
    theme = json.loads((POWERBI / THEME_FILE).read_text(encoding="utf-8-sig"))
    save(REPORT / "StaticResources/RegisteredResources" / THEME_FILE, theme)
    save(REPORT / "definition/version.json", schema("versionMetadata", "1.0.0") | {"version": "2.0.0"})
    save(REPORT / "definition.pbir", {
        "$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{MODEL_NAME}.SemanticModel"}},
    })
    save(PBIP, {
        "$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{MODEL_NAME}.Report"}}], "settings": {"enableAutoRecovery": True},
    })
    pages = [overview(), patterns(), hotspots(), severity()]
    save(REPORT / "definition/pages/pages.json", schema("pagesMetadata", "1.1.0") | {
        "pageOrder": [page.name for page in pages], "activePageName": pages[0].name,
    })


if __name__ == "__main__":
    build_model()
    build()
