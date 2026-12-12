import csv
import unittest
from collections import Counter

from src.enrich import ROOT


class SnapshotReconciliationTests(unittest.TestCase):
    def test_processed_snapshot_matches_independent_raw_totals(self):
        raw_hour, processed_hour = Counter(), Counter()
        raw_year, processed_year = Counter(), Counter()
        raw, processed = Counter(), Counter()
        with (ROOT / "data/raw/NYC_Collisions.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                injured = row["Persons Injured"]
                components = sum(int(row[f"{kind} Injured"]) for kind in ("Pedestrians", "Cyclists", "Motorists"))
                killed = int(row["Persons Killed"])
                injuries = int(injured) if injured else components
                valid_pair = (
                    bool(row["Latitude"] and row["Longitude"])
                    and 40.48 <= float(row["Latitude"]) <= 40.94
                    and -74.27 <= float(row["Longitude"]) <= -73.68
                )
                raw.update(rows=1, injuries=injuries, deaths=killed, fatal=int(killed > 0),
                           imputed=int(not injured), casualties=injuries + killed, mappable=int(valid_pair))
                raw_hour[row["Time"][:2]] += 1
                raw_year[row["Date"][:4]] += 1
        path = ROOT / "data/processed/nyc_collisions_enriched.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                mapped = float(row["GridLatitude"] or "0") > 0 and float(row["GridLongitude"] or "0") < 0
                processed.update(rows=1, injuries=int(row["NonFatalInjuries"]), deaths=int(row["PersonsKilled"]),
                                 fatal=int(row["FatalAccidentFlag"]), imputed=int(row["InjuriesImputedFlag"]),
                                 casualties=int(row["TotalCasualties"]), mappable=int(mapped))
                processed_hour[row["HourLabel"][:2]] += 1
                processed_year[row["Year"]] += 1
        self.assertEqual(raw, processed)
        self.assertEqual(raw_hour, processed_hour)
        self.assertEqual(raw_year, processed_year)
        self.assertEqual(dict(raw), dict(rows=238421, injuries=116227, deaths=635, fatal=613,
                                         imputed=1, casualties=116862, mappable=216098))
        self.assertEqual(raw_hour.most_common(1), [("16", 15065)])


if __name__ == "__main__":
    unittest.main()
