"""Profile the two CSV snapshots independently and reconcile the selected input."""

import argparse
import json
from pathlib import Path

import pandas as pd

from enrich import ROOT, DAYS, MONTHS, enrich


def top(values, count=10):
    return {str(key): int(value) for key, value in values.value_counts().head(count).items()}


def quality(raw):
    return {
        "rows": len(raw), "columns": len(raw.columns),
        "missing_by_field": raw.isna().sum().to_dict(),
        "exact_duplicate_rows_beyond_first": int(raw.duplicated().sum()),
    }


def temporal(dates):
    weekday = dates.dt.dayofweek.map(dict(enumerate(DAYS)))
    month = dates.dt.month.map(dict(enumerate(MONTHS, 1)))
    periods = dates.dt.to_period("M")
    return {
        "first_timestamp": str(dates.min()), "last_timestamp": str(dates.max()),
        "rows_by_year": top(dates.dt.year, 100),
        "rows_by_year_month": {str(k): int(v) for k, v in periods.value_counts().sort_index().items()},
        "rows_by_calendar_month_name": top(month, 12),
        "rows_by_weekday": top(weekday, 7), "rows_by_hour": top(dates.dt.hour, 24),
        "rows_by_weekday_and_hour": {
            day: {str(hour): int(value) for hour, value in values.items()}
            for day, values in pd.crosstab(weekday, dates.dt.hour).to_dict(orient="index").items()
        },
    }


def nyc_audit(raw):
    fact = enrich(raw)
    hot = fact.groupby(["GridLatitude", "GridLongitude"]).agg(
        crashes=("CollisionID", "size"), casualties=("TotalCasualties", "sum")
    ).sort_values(["crashes", "casualties"], ascending=False).head(10)
    street_outcomes = fact.groupby("Street").agg(
        crashes=("CollisionID", "size"), casualties=("TotalCasualties", "sum")
    ).sort_values(["crashes", "casualties"], ascending=False).head(10)
    borough_outcomes = fact.groupby("Borough").agg(
        crashes=("CollisionID", "size"), casualties=("TotalCasualties", "sum")
    )
    classified_fields = ("PedestriansInjured", "PedestriansKilled", "CyclistsInjured",
                         "CyclistsKilled", "MotoristsInjured", "MotoristsKilled",
                         "UnclassifiedInjuries", "UnclassifiedDeaths")
    return {
        **quality(raw), **temporal(fact.AccidentDateTime),
        "duplicate_collision_ids": int(raw["Collision ID"].duplicated().sum()),
        "boroughs": list(sorted(set(fact.Borough) - {"Not reported"})),
        "borough_outcomes": borough_outcomes.to_dict(orient="index"),
        "coordinates_available": int(fact.GridCell.count()),
        "coordinates_rejected": int(raw.Latitude.notna().sum() - fact.GridCell.count()),
        "top_coordinate_cells": [
            {"latitude": lat, "longitude": lon, "crashes": int(row.crashes),
             "casualties": int(row.casualties)} for (lat, lon), row in hot.iterrows()
        ],
        "top_street_outcomes": street_outcomes.to_dict(orient="index"),
        "top_cross_streets": top(fact.CrossStreet),
        "severity": top(fact.Severity),
        "recorded_injuries": int(fact.ReportedInjuries.sum()),
        "imputed_injuries": int(fact.loc[fact.InjuriesImputedFlag.eq(1), "NonFatalInjuries"].sum()),
        "imputed_collision_ids": fact.loc[fact.InjuriesImputedFlag.eq(1), "CollisionID"].tolist(),
        "nonfatal_injuries": int(fact.NonFatalInjuries.sum()),
        "fatalities": int(fact.PersonsKilled.sum()),
        "fatal_crashes": int(fact.FatalAccidentFlag.sum()),
        "fatal_crash_share": float(fact.FatalAccidentFlag.mean()),
        "total_casualties": int(fact.TotalCasualties.sum()),
        "vulnerable_road_user_casualties": int(fact.VulnerableRoadUserCasualties.sum()),
        "road_user_totals": {field: int(fact[field].sum()) for field in classified_fields},
        "rows_with_unclassified_injuries": int(fact.UnclassifiedInjuries.gt(0).sum()),
        "rows_with_unclassified_deaths": int(fact.UnclassifiedDeaths.gt(0).sum()),
        "top_reported_factors": top(fact.loc[~fact.Factor.isin(["Not reported", "Unspecified"]), "Factor"]),
        "factor_not_reported": int(fact.Factor.eq("Not reported").sum()),
        "factor_unspecified": int(fact.Factor.eq("Unspecified").sum()),
        "top_vehicle_categories": top(fact.VehicleType),
        "crash_type_available": False,
    }


def chicago_audit(raw):
    dates = pd.to_datetime(raw.crash_date, format="%m/%d/%Y %I:%M:%S %p", errors="raise")
    severity_columns = ["injuries_fatal", "injuries_incapacitating",
                        "injuries_non_incapacitating", "injuries_reported_not_evident"]
    return {
        **quality(raw), **temporal(dates),
        "geography": "Chicago CPD schema inferred from official field names. Local extract has no streets, boroughs or coordinates.",
        "identifier_available": False,
        "road_user_classes_available": False,
        "fatal_crashes": int(raw.injuries_fatal.gt(0).sum()),
        "fatalities": int(raw.injuries_fatal.sum()),
        "nonfatal_injuries": int((raw.injuries_total - raw.injuries_fatal).sum()),
        "total_casualties": int(raw.injuries_total.sum()),
        "injury_definition_mismatches": int(raw.injuries_total.ne(raw[severity_columns].sum(axis=1)).sum()),
        "hour_mismatches": int(dates.dt.hour.ne(raw.crash_hour).sum()),
        "weekday_mismatches": int(((dates.dt.dayofweek + 1) % 7 + 1).ne(raw.crash_day_of_week).sum()),
        "month_mismatches": int(dates.dt.month.ne(raw.crash_month).sum()),
        "severity": top(raw.most_severe_injury),
        "crash_types": top(raw.first_crash_type),
        "primary_causes": top(raw.prim_contributory_cause),
        "weather": top(raw.weather_condition),
        "lighting": top(raw.lighting_condition),
        "road_surfaces": top(raw.roadway_surface_cond),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/dataset_audit.json")
    options = parser.parse_args()
    result = {
        "nyc": nyc_audit(pd.read_csv(options.raw / "NYC_Collisions.csv")),
        "chicago_schema_extract": chicago_audit(pd.read_csv(options.raw / "traffic_accidents.csv")),
    }
    options.output.parent.mkdir(exist_ok=True, parents=True)
    options.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Audited {result['nyc']['rows']:,} NYC and {result['chicago_schema_extract']['rows']:,} Chicago rows")


if __name__ == "__main__":
    main()
