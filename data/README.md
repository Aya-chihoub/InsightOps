# Rental dataset

H. Fanaee-T (2013), [Bike Sharing](https://doi.org/10.24432/C5W894), UCI Machine Learning Repository. Distributed under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). The original daily CSV is included unchanged. The glossary and derived analysis fields are project additions. No endorsement is implied.

[Download the archive](https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip) and extract only day.csv to reproduce the input. Verify with `Get-FileHash data/day.csv` in PowerShell. The expected SHA-256 is `A6BCF826782D3C0FBFDCBEEAD17CD0884185A0DAFE8FF10CD48A874EE7BA18BE`. Git preserves the original line endings.

Each of the 731 rows represents one calendar day of Capital Bikeshare activity from 2011-01-01 to 2012-12-31. The app checks date continuity, nulls and segment reconciliation on the analytical projection.

| CSV | Analytical meaning |
|---|---|
| dteday | ISO day. Derive calendar month, quarter, year and Monday-first weekday from the date. |
| cnt | All rides, equal to casual plus registered. A person may check out multiple bikes. |
| casual, registered | Rental counts by rider status. |
| holiday, workingday | Source flags. Working days exclude weekends and holidays. A weekday may be a holiday. |
| weathersit | 1 clear or partly cloudy, 2 mist or cloud, 3 light precipitation, 4 heavy precipitation. Only observed groups appear. |
| instant, season, yr, mnth, weekday, temp, atemp, hum, windspeed | Retained for reproducibility. Excluded from the serving table in favor of derived calendar fields and a limited metric set. |

The companion hourly file is excluded. Daily totals cannot answer questions about station stockouts, unique riders, revenue or causal effects. No user identifiers are required.
