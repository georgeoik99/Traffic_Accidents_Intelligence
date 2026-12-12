# Traffic Accidents Intelligence

An interactive Power BI report on police-reported NYC motor vehicle collisions from January 1, 2021 through April 9, 2023. It combines crash timing, reported contributing factors, location, and injury outcomes to support descriptive road-safety analysis.

- [Open the portfolio PBIX](powerbi/Traffic%20Accidents%20Intelligence%20-%20Portfolio.pbix)
- [Open the editable PBIP](powerbi/source/Traffic%20Accidents%20Intelligence.pbip)
- Dataset audit: generated locally at `data/processed/dataset_audit.json` by `python src/audit.py`.

## What the data shows

| Metric | NYC extract |
|---|---:|
| Reported crashes | 238,421 |
| Nonfatal injuries | 116,227 |
| Deaths | 635 |
| Fatal crashes | 613 |
| Share of crashes involving a death | 0.2571% |
| Injured or killed pedestrians and cyclists | 30,142 |
| Busiest hour | 16:00–16:59, with 15,065 crashes |

- Friday had the highest crash count (37,496). June 2021 was the busiest individual month (10,608). The 2023 extract stops on April 9, so annual totals for 2023 cover a shorter period.
- Driver inattention or distraction led specified contributing factors (58,308). Another 58,262 reports were marked Unspecified and 1,287 had a missing factor.
- Brooklyn led the boroughs in crashes (76,416) and casualties (38,391). Belt Parkway had the most crashes among reported street names (3,728). The busiest 0.005° cell, near 40.820° N and 73.890° W, had 480 crashes.
- Pedestrians accounted for 286 deaths and cyclists for 47. Road-user subtotals leave 4,990 injuries and 34 deaths unclassified. The road-user charts include that residual.

## Report pages

| Page | What to explore |
|---|---|
| [Executive Overview](screenshots/01_Executive_Overview.jpg) | Crash, injury, and death totals, share of fatal crashes, peak hour, monthly trend, and leading specified factors |
| [Time & Risk Patterns](screenshots/02_Time_and_Risk_Patterns.jpg) | Hourly and weekday counts, weekday × hour heatmap, time bands, monthly seasonality, and weekday versus weekend daily averages |
| [Location & Hotspots](screenshots/03_Location_and_Hotspots.jpg) | Geocoded crash cells, top ten named streets, street ranking and casualty tooltips, and casualties by reported borough |
| [Road Users, Causes & Severity](screenshots/04_Road_Users_Causes_and_Severity.jpg) | Injuries and deaths on separate scales, casualties by factor, reported vehicle categories, and crash severity |

Use the Year and Borough slicers to narrow the report. The on-canvas page navigator changes pages. In Desktop edit mode, use Ctrl+click to activate navigation.

## Dashboard previews

### 1. Executive Overview

![Executive Overview — Power BI dashboard](screenshots/01_Executive_Overview.jpg)

### 2. Time & Risk Patterns

![Time and Risk Patterns — Power BI dashboard](screenshots/02_Time_and_Risk_Patterns.jpg)

### 3. Location & Hotspots

![Location and Hotspots — Power BI dashboard](screenshots/03_Location_and_Hotspots.jpg)

### 4. Road Users, Causes & Severity

![Road Users, Causes and Severity — Power BI dashboard](screenshots/04_Road_Users_Causes_and_Severity.jpg)

## Dataset selection

| Audit | NYC collision extract | Chicago-schema extract |
|---|---|---|
| Source file | `data/raw/NYC_Collisions.csv` | `data/raw/traffic_accidents.csv` |
| Dimensions | 238,421 rows × 18 columns | 209,306 rows × 24 columns |
| Observed dates | 2021-01-01 to 2023-04-09 | 2013-03-03 to 2025-01-18, with uneven annual coverage |
| Record identity | Unique collision ID on every row | Crash identifier omitted. 31 exact repeated rows remain in the audit because distinct crashes cannot be ruled out |
| Missingness | 22,323 missing coordinate pairs, 7,197 missing boroughs, 363 missing street names, and 127,130 missing cross streets | No CSV nulls. Reported placeholders such as UNKNOWN and UNABLE TO DETERMINE occur in categorical fields |
| Severity and people | 116,227 nonfatal injuries, 635 deaths, 613 fatal crashes, and reported road-user subtotals | 79,716 nonfatal injuries, 389 deaths, and 351 fatal crashes. Road-user injury and death classifications absent |
| Timing | 16:00 peak, Friday peak, June 2021 busiest month | 17:00 peak, Friday peak, July 2019 busiest month |
| Location and causes | Five boroughs, streets, coordinates, a reported factor and a reported vehicle category | No local geography fields. Leading specified cause was failing to yield (42,914). Turning was the most frequent first crash type (64,157). Clear weather led reported conditions (164,700) |

NYC supports a defensible collision grain, a geographic page, and analysis by road-user outcome. Chicago offers better road and weather context and a collision-maneuver field. Its missing crash ID and geography limit the requested dashboard. The report uses NYC only. The Chicago file is consistent with the City's CPD crash schema. The local export's selection logic is unknown. The machine-readable audit includes field-level nulls, top categories, monthly series, and weekday × hour counts for both files. [NYC crash reporting](https://catalog.data.gov/dataset/motor-vehicle-collisions-crashes), [Chicago traffic crashes](https://data.cityofchicago.org/Transportation/Traffic-Crashes-Crashes/85ca-t3if/about_data)

The supplied NYC file is the version of record for this project. Its dates differ from those described on Maven's public sample page, so the report uses dates observed in the file. [Maven dataset listing](https://status.mavenanalytics.io/data-playground/nyc-traffic-accidents)

## Methodology and model

```text
Raw extracts → independent data audit
NYC raw CSV → pandas/NumPy validation and enrichment
            → collision CSV + calendar CSV
            → Power Query imports → TMDL semantic model → native PBIR visuals
```

- Accident date and time are the local values reported in the source. Time bands are Night (00:00–05:59), Morning (06:00–11:59), Afternoon (12:00–17:59), and Evening (18:00–23:59). Weekend means Saturday or Sunday.
- NYC reports injuries and fatalities in distinct columns. Casualties add them once. For collision 4387369, the headline injury total is blank and the reported cyclist injury count is 1. The pipeline uses reported road-user subtotals for that missing value and records the imputation flag. The published injury total before that adjustment is 116,226.
- Severity assigns each collision to Fatal crash, Injury crash, or No reported casualty, in that order. Fatality rate divides crashes with a reported death by all crashes. People killed and fatal crashes have different grains.
- Chicago `injuries_total` equals the sum of fatal, incapacitating, non-incapacitating, and reported-not-evident classifications in every row. The audit subtracts fatalities to derive nonfatal injuries.
- Valid longitude and latitude pairs are rounded to 0.005° cells. Reports without coordinates remain in applicable totals. The offline map uses a native, data-bound longitude/latitude scatter layer with a bundled basemap derived from NYC Planning's shoreline-clipped borough outlines. Street names are display labels. Long roads can span several neighborhoods and repeated names can represent different roads. [NYC borough boundaries](https://data.cityofnewyork.us/City-Government/Borough-Boundaries/gthc-hcne)
- The model relates the contiguous Calendar dimension to Collisions one-to-many on crash date. A four-row Road Users axis feeds outcome measures through DAX; it has no relationship to the collision fact. Sort columns support chronological charts. Daily averages divide by observed days in the selected calendar period, including days with no matching crash rows.
- The newer baseline opened with a cached `traffic_accidents` table and a blank page. The 2023 report supplied the NYC street, road-user, and contributing-factor analysis patterns. Its implicit sums and date hierarchies were replaced with explicit, documented measures and full year-month sorting. The original reports and preferred theme are archived with the raw inputs.

## Reproduce locally

The raw and processed datasets and historical archive are not included in the public Git repository. Obtain the original source snapshots and place them in `data/raw/` using the filenames in the dataset selection table. The linked public source listings above may differ from the original snapshots; the snapshot reconciliation test requires the original NYC extract.

From the project directory, with Python 3.11+ and the listed packages available:

```powershell
python -m pip install -r requirements.txt
python src/enrich.py
python src/audit.py
python -m unittest discover -s tests -v
python src/validate_project.py --static-only
python src/validate_project.py --fetch-schemas
```

The last command downloads Microsoft’s public JSON schemas to the ignored `.cache/powerbi/validation/` directory. Subsequent schema checks can run without `--fetch-schemas` while the cache is present. The snapshot test also checks the local raw and enriched data independently with Python’s CSV reader.

Open the PBIP under `powerbi/source/` in Power BI Desktop 2.160.1151.0 or a compatible later build. Before the first refresh, select **Home → Transform data → Edit parameters** and set **ProcessedDataFolder** to the absolute path of this checkout’s `data/processed` directory. Apply the change and refresh. The PBIP uses relative links to the report and semantic model. The portfolio PBIX opens with the imported data already loaded. Update the same parameter before refreshing the PBIX from a different checkout. [Microsoft Power BI Desktop projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview)

The shared TMDL ships with an example folder value. You can also set `ProcessedDataFolder` in [expressions.tmdl](powerbi/source/Traffic%20Accidents%20Intelligence.SemanticModel/definition/expressions.tmdl) while Desktop is closed, then reopen the PBIP and select **Refresh**. Restore the example value before publishing the source. Git ignores Power BI user settings, data caches, pending local query edits, the validation cache, and the historical archive. [Microsoft semantic model folder guidance](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset)

The PBIR and TMDL are directly editable. From this checkout, `python src/build_report.py` regenerates the pages, visuals, and model from the Python specification using the bundled report resources and reusable theme. Preserve any Desktop edits before regenerating.

## Validation and caveats

- Power BI Desktop 2.160.1151.0 refreshed the model, saved the portfolio PBIX locally, and reopened it with the imported data. All four report pages rendered and were captured from the reopened file.
- After moving the editable project into `powerbi/source/`, both the PBIX and PBIP reopened and refreshed in Power BI Desktop. The PBIP refreshed from the processed CSVs after configuring `ProcessedDataFolder`, rendered all four pages, and carried the 2022 Year selection across pages. Both formats returned 238,421 crashes, 116,227 injuries, and 635 deaths before filtering.
- Seven Python tests passed, including a raw-to-enriched reconciliation independent of pandas. The Power BI checks validated 71 documents against 12 Microsoft schemas and checked 115 visual field references. The Desktop-saved PBIX retained all 61 native visual definitions.
- The Year slicer carried the 2022 selection from the road-user page to Executive Overview. Desktop matched Python for 2022 (103,780 crashes, 51,889 injuries, 285 deaths) and for Brooklyn in 2022 (32,864 crashes, 16,929 injuries, 79 deaths).
- Both result sets in [reconcile.dax](powerbi/source/reconcile.dax) ran successfully against the reopened final PBIX. The model returned 216,098 mappable crashes (90.64%), 116,862 casualties, 30,142 vulnerable road-user casualties, and a 0.2571% fatal crash share. All four road-user categories reconciled to Python. Power Query converts empty location strings to null, and mapping coverage uses the validated numeric coordinate pair.
- Reported counts reflect crash frequency. The data contains no comparable measures of traffic volume, distance travelled, or road-user exposure.
- Nearby map markers can overlap in the citywide view. The Year and Borough slicers narrow the map and its linked rankings.
- The NYC extract supplies a vehicle category, a contributing factor, and outcomes. It lacks collision maneuver or impact type. Vehicle category is labeled as such. Recorded contributing factors are police-reported classifications.
- April 2023 is partial. Daily averages account for the number of observed days in a selected time period, but cannot resolve reporting bias or unequal traffic exposure.

## Project files

| Path | Contents |
|---|---|
| `data/raw/` | Local source extracts (not tracked in Git) |
| `data/processed/` | Generated NYC collision fact, contiguous calendar, and independent source audit (not tracked in Git) |
| `src/` and `tests/` | Pipeline, audit, Power BI source authoring and validation, and automated tests |
| `powerbi/` | Final portfolio PBIX and reusable JSON theme |
| `powerbi/source/` | Editable PBIP, PBIR report and assets, TMDL semantic model, and DAX control query |
| `screenshots/` | Power BI Desktop report captures |
| `_Archive/` | Local historical reports, theme, raw inputs, and intermediate Desktop exports (not tracked in Git) |
