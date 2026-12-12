import unittest

import pandas as pd

from src.enrich import calendar, enrich


def fixture(**updates):
    row = {
        "Collision ID": 1, "Date": "2023-01-07", "Time": "18:00:00", "Borough": "Queens",
        "Street Name": "Main Street", "Cross Street": None, "Latitude": 40.733,
        "Longitude": -73.851, "Contributing Factor": None, "Vehicle Type": "Taxi",
        "Persons Injured": 3, "Persons Killed": 1, "Pedestrians Injured": 1,
        "Pedestrians Killed": 1, "Cyclists Injured": 1, "Cyclists Killed": 0,
        "Motorists Injured": 0, "Motorists Killed": 0,
    }
    return {**row, **updates}


class EnrichmentTests(unittest.TestCase):
    def test_outcomes_are_disjoint_and_reconcile(self):
        row = enrich(pd.DataFrame([fixture()])).iloc[0]
        self.assertEqual(row.NonFatalInjuries, 3)
        self.assertEqual(row.TotalCasualties, 4)
        self.assertEqual(row.UnclassifiedInjuries, 1)
        self.assertEqual(row.VulnerableRoadUserCasualties, 3)
        self.assertEqual(row.Severity, "Fatal crash")

    def test_missing_injury_total_uses_reported_components(self):
        row = enrich(pd.DataFrame([fixture(**{"Persons Injured": None})])).iloc[0]
        self.assertEqual(row.InjuriesImputedFlag, 1)
        self.assertEqual(row.NonFatalInjuries, 2)
        self.assertTrue(pd.isna(row.ReportedInjuries))

    def test_rejects_bad_keys_or_inconsistent_outcomes(self):
        with self.assertRaisesRegex(ValueError, "CollisionID"):
            enrich(pd.DataFrame([fixture(), fixture()]))
        for value in (1, -1, 1.5, "invalid"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                enrich(pd.DataFrame([fixture(**{"Persons Injured": value})]))

    def test_time_band_edges_and_calendar_gaps(self):
        times = ("00:00:00", "05:59:59", "06:00:00", "12:00:00", "18:00:00", "23:59:59")
        rows = [fixture(**{"Collision ID": index + 1, "Time": time}) for index, time in enumerate(times)]
        rows.append(fixture(**{"Collision ID": 7, "Date": "2023-01-09"}))
        fact = enrich(pd.DataFrame(rows))
        self.assertEqual(list(fact.TimeBand[:6]), ["Night", "Night", "Morning", "Afternoon", "Evening", "Evening"])
        self.assertEqual(list(fact.WeekendFlag), [1, 1, 1, 1, 1, 1, 0])
        self.assertEqual(list(calendar(fact).DayType), ["Weekend", "Weekend", "Weekday"])

    def test_failed_coordinates_preserve_crash(self):
        row = enrich(pd.DataFrame([fixture(Latitude=0, Borough=None)])).iloc[0]
        self.assertTrue(pd.isna(row.GridCell))
        self.assertTrue(pd.isna(row.Longitude))
        self.assertEqual(row.Borough, "Not reported")
        self.assertEqual(row.Factor, "Not reported")

    def test_malformed_timestamp_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "date/time"):
            enrich(pd.DataFrame([fixture(Time="24:00:00")]))
