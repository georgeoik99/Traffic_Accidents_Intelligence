"""Write the import model and DAX as Microsoft Power BI TMDL."""

import json
from pathlib import Path

from enrich import ROOT


MODEL_NAME = "Traffic Accidents Intelligence"
POWERBI = ROOT / "powerbi"
SOURCE = POWERBI / "source"
MODEL_FOLDER = SOURCE / f"{MODEL_NAME}.SemanticModel"
DEFAULT_PROCESSED_DATA_FOLDER = r"C:\path\to\Traffic_Accidents_Intelligence\data\processed"
FACT = "Collisions"
CALENDAR = "Calendar"
USERS = "Road Users"

# model name, CSV name, TMDL type, sort column, hidden flag
FACT_COLUMNS = (
    ("Collision ID", "CollisionID", "int64", None, True),
    ("Crash timestamp", "AccidentDateTime", "dateTime", None, True),
    ("Crash date", "AccidentDate", "dateTime", None, True),
    ("Borough", "Borough", "string", None, False),
    ("Street", "Street", "string", None, False),
    ("Cross street", "CrossStreet", "string", None, False),
    ("Factor", "Factor", "string", None, False),
    ("Vehicle category", "VehicleType", "string", None, False),
    ("Latitude", "Latitude", "double", None, True),
    ("Longitude", "Longitude", "double", None, True),
    ("Grid latitude", "GridLatitude", "double", None, True),
    ("Grid longitude", "GridLongitude", "double", None, True),
    ("Grid cell", "GridCell", "string", None, True),
    ("Hour number", "Hour", "int64", None, True),
    ("Hour", "HourLabel", "string", "Hour number", False),
    ("Weekday number", "DayOfWeekSort", "int64", None, True),
    ("Weekday", "DayOfWeek", "string", "Weekday number", False),
    ("Time band number", "TimeBandSort", "int64", None, True),
    ("Time band", "TimeBand", "string", "Time band number", False),
    ("Severity number", "SeveritySort", "int64", None, True),
    ("Severity", "Severity", "string", "Severity number", False),
    ("Source injuries", "ReportedInjuries", "int64", None, True),
    ("Injury imputation flag", "InjuriesImputedFlag", "int64", None, True),
    ("Injuries", "NonFatalInjuries", "int64", None, True),
    ("Deaths", "PersonsKilled", "int64", None, True),
    ("Casualties", "TotalCasualties", "int64", None, True),
    ("Fatal crash flag", "FatalAccidentFlag", "int64", None, True),
    ("Pedestrians injured", "PedestriansInjured", "int64", None, True),
    ("Cyclists injured", "CyclistsInjured", "int64", None, True),
    ("Motorists injured", "MotoristsInjured", "int64", None, True),
    ("Unclassified injuries", "UnclassifiedInjuries", "int64", None, True),
    ("Pedestrians killed", "PedestriansKilled", "int64", None, True),
    ("Cyclists killed", "CyclistsKilled", "int64", None, True),
    ("Motorists killed", "MotoristsKilled", "int64", None, True),
    ("Unclassified deaths", "UnclassifiedDeaths", "int64", None, True),
    ("Vulnerable road user outcome count", "VulnerableRoadUserCasualties", "int64", None, True),
)
DATE_COLUMNS = (
    ("Date", "Date", "dateTime", None, False),
    ("Year", "Year", "int64", None, False),
    ("Year month", "YearMonth", "string", "Year month number", False),
    ("Year month number", "YearMonthSort", "int64", None, True),
    ("Month", "Month", "string", "Month number", False),
    ("Month number", "MonthSort", "int64", None, True),
    ("Day type", "DayType", "string", None, False),
)
USER_COLUMNS = (
    ("Road user", "RoadUser", "string", "Road user order", False),
    ("Road user order", "RoadUserOrder", "int64", None, True),
)
INTEGER = "#,0"
MEASURES = {
    "Total Accidents": ("COUNTROWS ( Collisions )", INTEGER, "Crash counts"),
    "Persons Injured": ("SUM ( Collisions[Injuries] )", INTEGER, "Persons"),
    "Persons Killed": ("SUM ( Collisions[Deaths] )", INTEGER, "Persons"),
    "Total Casualties": ("SUM ( Collisions[Casualties] )", INTEGER, "Persons"),
    "Fatal Accidents": ("SUM ( Collisions[Fatal crash flag] )", INTEGER, "Crash counts"),
    "Fatality Rate": ("DIVIDE ( [Fatal Accidents], [Total Accidents] )", "0.00%", "Crash counts"),
    "Vulnerable Road User Casualties": (
        "SUM ( Collisions[Vulnerable road user outcome count] )", INTEGER, "Persons"
    ),
    "Accidents per Calendar Day": (
        "DIVIDE ( [Total Accidents], COUNTROWS ( 'Calendar' ) )", "0.0", "Time patterns"
    ),
    "Peak Accident Hour": ("""VAR Hours =
    FILTER ( ADDCOLUMNS ( VALUES ( Collisions[Hour number] ), "@Crashes", [Total Accidents] ), [@Crashes] > 0 )
VAR Peak = TOPN ( 1, Hours, [@Crashes], DESC, Collisions[Hour number], ASC )
RETURN IF ( ISEMPTY ( Peak ), BLANK (), FORMAT ( MAXX ( Peak, Collisions[Hour number] ), "00" ) & ":00" )""",
        None, "Time patterns"),
    "Mapped Accidents": (
        """CALCULATE (
    [Total Accidents],
    KEEPFILTERS ( Collisions[Grid latitude] > 0 ),
    KEEPFILTERS ( Collisions[Grid longitude] < 0 )
)""",
        INTEGER, "Geography"
    ),
    "Coordinate Coverage": ("DIVIDE ( [Mapped Accidents], [Total Accidents] )", "0.0%", "Geography"),
    "Map Longitude": ("SELECTEDVALUE ( Collisions[Grid longitude] )", "0.000", "Geography"),
    "Map Latitude": ("SELECTEDVALUE ( Collisions[Grid latitude] )", "0.000", "Geography"),
    "Street Rank": ("""IF (
    ISINSCOPE ( Collisions[Street] ) && NOT ISBLANK ( SELECTEDVALUE ( Collisions[Street] ) ),
    RANKX (
        FILTER ( ALLSELECTED ( Collisions[Street] ), NOT ISBLANK ( Collisions[Street] ) ),
        [Total Accidents],, DESC, DENSE
    )
)""", INTEGER, "Geography"),
    "Injuries by Road User": ("""SWITCH (
    SELECTEDVALUE ( 'Road Users'[Road user] ),
    "Pedestrians", SUM ( Collisions[Pedestrians injured] ),
    "Cyclists", SUM ( Collisions[Cyclists injured] ),
    "Motorists", SUM ( Collisions[Motorists injured] ),
    "Unclassified", SUM ( Collisions[Unclassified injuries] ),
    [Persons Injured]
)""", INTEGER, "Persons"),
    "Deaths by Road User": ("""SWITCH (
    SELECTEDVALUE ( 'Road Users'[Road user] ),
    "Pedestrians", SUM ( Collisions[Pedestrians killed] ),
    "Cyclists", SUM ( Collisions[Cyclists killed] ),
    "Motorists", SUM ( Collisions[Motorists killed] ),
    "Unclassified", SUM ( Collisions[Unclassified deaths] ),
    [Persons Killed]
)""", INTEGER, "Persons"),
}
DESCRIPTIONS = {
    "Total Accidents": "Reported collision records in the filter context.",
    "Persons Injured": "Reported nonfatal injuries. One missing headline total is recovered from reported road-user subtotals.",
    "Fatality Rate": "Share of reported crashes involving at least one death.",
    "Accidents per Calendar Day": "Counts divided by selected calendar days in the observed period. No traffic exposure denominator.",
    "Mapped Accidents": "Collisions with a valid coordinate pair assigned to a 0.005-degree cell.",
    "Vulnerable Road User Casualties": "Injured or killed pedestrians and cyclists.",
}


def write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8")


def quoted(name):
    return "'" + name.replace("'", "''") + "'"


def csv_source(filename, columns):
    types = {"int64": "Int64.Type", "double": "type number", "string": "type text", "dateTime": "type datetime"}
    selections = ", ".join(json.dumps(source) for _, source, *_ in columns)
    conversions = ", ".join(
        "{" + json.dumps(source) + ", " + types[datatype] + "}" for _, source, datatype, *_ in columns
    )
    nullable_text = {"Street", "CrossStreet", "GridCell", "VehicleType"}
    null_fields = ", ".join(json.dumps(source) for _, source, *_ in columns if source in nullable_text)
    if null_fields:
        normalized = f'    Normalized = Table.ReplaceValue(Select, "", null, Replacer.ReplaceValue, {{{null_fields}}}),\n'
    else:
        normalized = ""
    input_step = "Normalized" if null_fields else "Select"
    return f'''let
    Source = Csv.Document(File.Contents(ProcessedDataFolder & (if Text.EndsWith(ProcessedDataFolder, "\\") then "" else "\\") & "{filename}"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Select = Table.SelectColumns(Headers, {{{selections}}}),
{normalized}    Typed = Table.TransformColumnTypes({input_step}, {{{conversions}}}, "en-US")
in
    Typed'''


def table(name, columns, source, calendar_table=False):
    lines = [f"table {quoted(name)}"]
    if calendar_table:
        lines += ["\tdataCategory: Time"]
    for label, field, datatype, sort, hidden in columns:
        lines += ["", f"\tcolumn {quoted(label)}", f"\t\tdataType: {datatype}",
                  f"\t\tsourceColumn: {field}", "\t\tsummarizeBy: none"]
        if label == "Date":
            lines += ["\t\tisKey"]
        if label in ("Date", "Crash date"):
            lines += ["\t\tformatString: yyyy-MM-dd"]
        if label in ("Grid latitude", "Latitude", "Grid longitude", "Longitude"):
            lines += [f"\t\tdataCategory: {label.split()[-1].title()}"]
        if sort:
            lines += [f"\t\tsortByColumn: {quoted(sort)}"]
        if hidden:
            lines += ["\t\tisHidden"]
        if label in ("Date", "Crash date"):
            lines += ["\t\tannotation UnderlyingDateTimeDataType = Date"]
    if name == FACT:
        for label, (dax, fmt, folder) in MEASURES.items():
            lines.append("")
            if label in DESCRIPTIONS:
                lines.append("\t/// " + DESCRIPTIONS[label])
            if "\n" in dax:
                lines += [f"\tmeasure {quoted(label)} ="]
                lines += ["\t\t\t" + line for line in dax.splitlines()]
            else:
                lines += [f"\tmeasure {quoted(label)} = {dax}"]
            lines += [f"\t\tdisplayFolder: {folder}"]
            if fmt:
                lines += [f"\t\tformatString: {fmt}"]
    lines += ["", f"\tpartition {quoted(name)} = m", "\t\tmode: import", "\t\tsource ="]
    lines += ["\t\t\t\t" + line for line in source.splitlines()]
    lines += ["", "\tannotation PBI_ResultType = Table"]
    return "\n".join(lines)


def build():
    definition = MODEL_FOLDER / "definition"
    write(MODEL_FOLDER / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {},
    }, indent=2))
    write(definition / "database.tmdl", "database\n\tcompatibilityLevel: 1604")
    write(definition / "model.tmdl", """model Model
\tculture: en-US
\tdefaultPowerBIDataSourceVersion: powerBI_V3
\tsourceQueryCulture: en-US
\tannotation __PBI_TimeIntelligenceEnabled = 0
\tannotation PBI_QueryOrder = ["ProcessedDataFolder","Calendar","Collisions","Road Users"]

ref table Calendar
ref table Collisions
ref table 'Road Users'""")
    folder = DEFAULT_PROCESSED_DATA_FOLDER
    write(definition / "expressions.tmdl",
          f'expression ProcessedDataFolder = "{folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          "\tannotation PBI_ResultType = Text")
    write(definition / "relationships.tmdl",
          """relationship a3829757-2e5b-4c87-88ea-8290137c41bd
\tfromColumn: Collisions.'Crash date'
\ttoColumn: Calendar.Date""")
    write(definition / "tables/Collisions.tmdl", table(FACT, FACT_COLUMNS,
          csv_source("nyc_collisions_enriched.csv", FACT_COLUMNS)))
    write(definition / "tables/Calendar.tmdl", table(CALENDAR, DATE_COLUMNS,
          csv_source("calendar.csv", DATE_COLUMNS), calendar_table=True))
    write(definition / "tables/Road Users.tmdl", table(USERS, USER_COLUMNS,
          '#table(type table [RoadUser=text, RoadUserOrder=Int64.Type], '
          '{{"Pedestrians", 1}, {"Cyclists", 2}, {"Motorists", 3}, {"Unclassified", 4}})'))


if __name__ == "__main__":
    build()
