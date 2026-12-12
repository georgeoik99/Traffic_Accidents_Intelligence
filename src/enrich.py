"""Validate the NYC collision grain and publish the Power BI input CSVs."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
BOROUGHS = ("Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
HOURS = tuple(f"{hour:02d}:00" for hour in range(24))
BANDS = ("Night", "Morning", "Afternoon", "Evening")
RENAME = {
    "Collision ID": "CollisionID", "Street Name": "Street", "Cross Street": "CrossStreet",
    "Contributing Factor": "Factor", "Vehicle Type": "VehicleType",
    "Persons Injured": "ReportedInjuries", "Persons Killed": "PersonsKilled",
    "Pedestrians Injured": "PedestriansInjured", "Pedestrians Killed": "PedestriansKilled",
    "Cyclists Injured": "CyclistsInjured", "Cyclists Killed": "CyclistsKilled",
    "Motorists Injured": "MotoristsInjured", "Motorists Killed": "MotoristsKilled",
}
OUTCOMES = tuple(list(RENAME.values())[5:])
REQUIRED = tuple(RENAME) + ("Date", "Time", "Borough", "Latitude", "Longitude")


def validated_integers(source, field, allow_missing=False):
    numbers = pd.to_numeric(source, errors="coerce")
    invalid = (numbers.isna() & (source.notna() | (not allow_missing))) | (
        numbers.notna() & (~np.isfinite(numbers) | numbers.lt(0) | numbers.mod(1).ne(0))
    )
    if invalid.any():
        raise ValueError(f"{field} has {invalid.sum()} invalid or required-missing values")
    return numbers.astype("Int64")


def enrich(raw):
    missing_columns = set(REQUIRED) - set(raw.columns)
    if missing_columns or raw.empty:
        raise ValueError(f"Expected a populated NYC extract. Missing columns: {sorted(missing_columns)}")
    fact = raw.loc[:, REQUIRED].rename(columns=RENAME).copy()
    fact["CollisionID"] = validated_integers(fact.CollisionID, "CollisionID")
    if not fact.CollisionID.is_unique or fact.CollisionID.eq(0).any():
        raise ValueError("CollisionID must be unique and positive")

    date_time = pd.to_datetime(
        fact.pop("Date") + " " + fact.pop("Time"), format="%Y-%m-%d %H:%M:%S", errors="coerce"
    )
    if date_time.isna().any():
        raise ValueError(f"Invalid or missing crash date/time on {date_time.isna().sum()} rows")
    fact["AccidentDateTime"] = date_time
    fact["AccidentDate"] = date_time.dt.normalize()
    fact["Year"] = date_time.dt.year
    fact["YearMonth"] = date_time.dt.strftime("%Y-%m")
    fact["YearMonthSort"] = fact.Year * 100 + date_time.dt.month
    fact["Hour"] = date_time.dt.hour
    fact["HourLabel"] = fact.Hour.map(dict(enumerate(HOURS)))
    fact["DayOfWeekSort"] = date_time.dt.dayofweek + 1
    fact["DayOfWeek"] = fact.DayOfWeekSort.map(dict(enumerate(DAYS, 1)))
    fact["MonthSort"] = date_time.dt.month
    fact["Month"] = fact.MonthSort.map(dict(enumerate(MONTHS, 1)))
    fact["TimeBandSort"] = fact.Hour // 6 + 1
    fact["TimeBand"] = fact.TimeBandSort.map(dict(enumerate(BANDS, 1)))
    fact["WeekendFlag"] = fact.DayOfWeekSort.ge(6).astype(int)
    fact["DayType"] = np.where(fact.WeekendFlag.eq(1), "Weekend", "Weekday")

    for column in OUTCOMES:
        fact[column] = validated_integers(fact[column], column, column == "ReportedInjuries")
    classified_injuries = fact.PedestriansInjured + fact.CyclistsInjured + fact.MotoristsInjured
    classified_deaths = fact.PedestriansKilled + fact.CyclistsKilled + fact.MotoristsKilled
    if (classified_injuries.gt(fact.ReportedInjuries).fillna(False) |
            classified_deaths.gt(fact.PersonsKilled)).any():
        raise ValueError("Road-user subtotals exceed reported totals. Review outcome definitions.")
    fact["InjuriesImputedFlag"] = fact.ReportedInjuries.isna().astype(int)
    fact["NonFatalInjuries"] = fact.ReportedInjuries.fillna(classified_injuries)
    fact["TotalCasualties"] = fact.NonFatalInjuries + fact.PersonsKilled
    fact["UnclassifiedInjuries"] = fact.NonFatalInjuries - classified_injuries
    fact["UnclassifiedDeaths"] = fact.PersonsKilled - classified_deaths
    fact["FatalAccidentFlag"] = fact.PersonsKilled.gt(0).astype(int)
    fact["SeveritySort"] = np.select(
        [fact.FatalAccidentFlag.eq(1).to_numpy(dtype=bool), fact.NonFatalInjuries.gt(0).to_numpy(dtype=bool)],
        [3, 2], default=1
    )
    fact["Severity"] = fact.SeveritySort.map({1: "No reported casualty", 2: "Injury crash", 3: "Fatal crash"})
    fact["VulnerableRoadUserCasualties"] = (
        fact.PedestriansInjured + fact.PedestriansKilled + fact.CyclistsInjured + fact.CyclistsKilled
    )

    for column in ("Borough", "Street", "CrossStreet", "Factor", "VehicleType"):
        fact[column] = fact[column].astype("string").str.strip().replace("", pd.NA)
    unexpected = set(fact.Borough.dropna().unique()) - set(BOROUGHS)
    if unexpected:
        raise ValueError(f"Unknown borough labels: {sorted(unexpected)}")
    fact["Borough"] = fact.Borough.fillna("Not reported")
    fact["Factor"] = fact.Factor.fillna("Not reported")

    latitude = pd.to_numeric(fact.Latitude, errors="coerce")
    longitude = pd.to_numeric(fact.Longitude, errors="coerce")
    # Broad NYC bounds, not a borough assignment or point-in-polygon test.
    valid = latitude.between(40.48, 40.94) & longitude.between(-74.27, -73.68)
    fact["Latitude"] = latitude.where(valid)
    fact["Longitude"] = longitude.where(valid)
    # The cell label and centroid derive from the same rounded coordinate pair.
    lat_cell = (fact.Latitude * 200).round().astype("Int64")
    lon_cell = (fact.Longitude * 200).round().astype("Int64")
    fact["GridLatitude"] = lat_cell / 200
    fact["GridLongitude"] = lon_cell / 200
    fact["GridCell"] = lat_cell.astype("string") + " / " + lon_cell.astype("string")
    return fact


def calendar(fact):
    dates = pd.Series(pd.date_range(fact.AccidentDate.min(), fact.AccidentDate.max()), name="Date")
    return pd.DataFrame({
        "Date": dates, "Year": dates.dt.year, "YearMonth": dates.dt.strftime("%Y-%m"),
        "YearMonthSort": dates.dt.year * 100 + dates.dt.month,
        "Month": dates.dt.month.map(dict(enumerate(MONTHS, 1))), "MonthSort": dates.dt.month,
        "DayType": np.where(dates.dt.dayofweek.ge(5), "Weekend", "Weekday"),
    })


def write_csv(frame, destination):
    temporary = destination.with_suffix(".csv.tmp")
    frame.to_csv(temporary, index=False, lineterminator="\n", encoding="utf-8")
    temporary.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/NYC_Collisions.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed")
    options = parser.parse_args()
    fact = enrich(pd.read_csv(options.input, keep_default_na=False, na_values=[""]))
    options.output.mkdir(parents=True, exist_ok=True)
    write_csv(fact, options.output / "nyc_collisions_enriched.csv")
    write_csv(calendar(fact), options.output / "calendar.csv")
    print(json.dumps({
        "collisions": len(fact), "injuries": int(fact.NonFatalInjuries.sum()),
        "deaths": int(fact.PersonsKilled.sum()), "fatal_crashes": int(fact.FatalAccidentFlag.sum()),
        "imputed_injury_totals": int(fact.InjuriesImputedFlag.sum()),
        "coordinates_available": int(fact.GridCell.count()),
    }, indent=2))


if __name__ == "__main__":
    main()
