import hashlib
import math
import sqlite3
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parents[1]
source = ROOT / "data/day.csv"
if (
    hashlib.sha256(source.read_bytes()).hexdigest()
    != "a6bcf826782d3c0fbfdcbeead17cd0884185a0dafe8ff10cd48a874ee7ba18be"
):
    raise RuntimeError("Unexpected dataset checksum")
raw = pd.read_csv(source)
dates = pd.to_datetime(raw.dteday)
frame = pd.DataFrame(
    dict(
        day=raw.dteday,
        month=raw.dteday.str[:7],
        year=dates.dt.year,
        quarter=dates.dt.year.astype(str) + " Q" + dates.dt.quarter.astype(str),
        weekday=dates.dt.day_of_week.astype(str) + " " + dates.dt.day_name(),
        weather=raw.weathersit.map(
            {1: "Clear", 2: "Mist", 3: "Light precipitation", 4: "Heavy precipitation"}
        ),
        workday=raw.workingday.map({1: "Working", 0: "Non-working"}),
        holiday=raw.holiday,
        rides=raw.cnt,
        registered=raw.registered,
        casual=raw.casual,
    )
)
docs = (ROOT / "data/glossary.txt").read_text(encoding="utf8").splitlines()
vector = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
index = vector.fit_transform(docs)


def retrieve(question):
    scores = (index @ vector.transform([question]).T).toarray().ravel()
    return [docs[i] for i in (-scores).argsort()[:3] if scores[i] > 0] or [docs[0]]


def inspect_data():
    if (
        frame.isna().any().any()
        or not (frame.rides == frame.casual + frame.registered).all()
        or not dates.equals(
            pd.Series(pd.date_range("2011-01-01", "2012-12-31")).astype(dates.dtype)
        )
    ):
        raise RuntimeError("Failed source integrity check")
    return dict(
        columns=frame.dtypes.astype(str).to_dict(),
        days=len(frame),
        start=frame.day.min(),
        end=frame.day.max(),
    )


def compile_sql(p):
    # Revalidate before interpolating identifiers, even for programmatic callers.
    from .planning import Plan, validate

    p = validate(Plan.model_validate(p.model_dump()))
    key = "'All days'" if p.group == "all" else '"' + p.group + '"'
    expr = {
        "total": f"SUM({p.segment})",
        "average": f"AVG({p.segment})",
        "share": f"100.0 * SUM({p.segment}) / SUM(rides)",
    }[p.measure]
    terms = []
    args = []
    if p.year:
        terms.append("year = ?")
        args.append(p.year)
    if p.month:
        terms.append("substr(month,6,2) = ?")
        args.append(f"{p.month:02}")
    if p.subset:
        terms.append(
            {
                "weekend": "weekday >= '5'",
                "weekday": "weekday < '5'",
                "working": "workday = 'Working'",
                "holiday": "holiday = 1",
            }[p.subset]
        )
    where = " WHERE " + " AND ".join(terms) if terms else ""
    order = {
        "highest": "value DESC, label LIMIT 1",
        "lowest": "value ASC, label LIMIT 1",
        None: "label",
    }[p.rank]
    return (
        f"SELECT {key} AS label, {expr} AS value, COUNT(*) AS days FROM rentals{where} GROUP BY 1 ORDER BY {order}",
        args,
    )


def execute(sql, args):
    def authorize(op, a, b, *_):
        allowed = (
            op == sqlite3.SQLITE_SELECT
            or (op == sqlite3.SQLITE_READ and a == "rentals")
            or (
                op == sqlite3.SQLITE_FUNCTION and b in ("sum", "avg", "count", "substr")
            )
        )
        return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

    db = sqlite3.connect(":memory:")
    try:
        frame.to_sql("rentals", db, index=False)
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(authorize)
        budget = iter(range(500))
        db.set_progress_handler(lambda: next(budget, None) is None, 1000)
        rows = db.execute(sql, args).fetchmany(732)
        if not rows or len(rows) > 731:
            raise ValueError("Invalid row count")
        return [dict(label=str(k), value=v, days=n) for k, v, n in rows]
    finally:
        db.close()


def verify(plan, rows):
    p = plan
    mask = dates.notna()
    if p.year:
        mask &= dates.dt.year == p.year
    if p.month:
        mask &= dates.dt.month == p.month
    if p.subset:
        mask &= {
            "weekend": dates.dt.day_of_week >= 5,
            "weekday": dates.dt.day_of_week < 5,
            "working": raw.workingday == 1,
            "holiday": raw.holiday == 1,
        }[p.subset]
    data = frame.loc[mask].assign(all="All days")
    grouped = data.groupby(p.group)
    values = grouped[p.segment].sum()
    if p.measure == "average":
        values = grouped[p.segment].mean()
    if p.measure == "share":
        values = values * 100 / grouped.rides.sum()
    expected = list(zip(values.index.astype(str), values, grouped.size(), strict=False))
    if p.rank:
        expected = sorted(
            expected, key=lambda x: (-x[1] if p.rank == "highest" else x[1], x[0])
        )[:1]
    if (
        not expected
        or len(rows) != len(expected)
        or not all(
            r["label"] == k
            and math.isclose(r["value"], v, rel_tol=1e-9)
            and r["days"] == n
            for r, (k, v, n) in zip(rows, expected, strict=False)
        )
    ):
        raise ValueError("Independent aggregate mismatch")


def statistics(rows, screen):
    values = pd.Series([r["value"] for r in rows], dtype=float)
    flags = []
    if screen:
        if len(values) < 15:
            raise ValueError("Insufficient history")
        for i, v in enumerate(values):
            window = values.iloc[max(0, i - 14) : i + 15]
            median = window.median()
            mad = (window - median).abs().median()
            if mad and abs(v - median) > 3.5 * 1.4826 * mad:
                flags.append(rows[i]["label"])
    return dict(
        mean=float(values.mean()),
        median=float(values.median()),
        std=float(values.std(ddof=0)),
        flags=flags,
    )


def report(p, rows, stats):
    peak = max(rows, key=lambda r: r["value"])
    low = min(rows, key=lambda r: r["value"])
    unit = (
        "%"
        if p.measure == "share"
        else " rides/day"
        if p.measure == "average"
        else " rides"
    )

    def fmt(row):
        return f"{row['value']:,.2f}".removesuffix(".00") + unit

    headline = fmt(peak) if len(rows) == 1 else f"{peak['label']} led with {fmt(peak)}"
    if p.rank:
        headline = f"{peak['label']} · {fmt(peak)}"

    def span(row):
        return "one day" if row["days"] == 1 else f"{row['days']} days"

    detail = f"{peak['label']} covers {span(peak)}."
    if len(rows) > 1:
        detail += f" Lowest was {low['label']} at {fmt(low)} across {span(low)}."
    advice = "Check daily averages and capacity logs before reallocating bikes. Group totals depend on the number of days."
    if p.measure == "average":
        advice = "Review bike availability during high-demand periods before scheduling additional rebalancing shifts."
    if p.measure == "share":
        advice = "Compare segment volumes alongside share before targeting a membership campaign."
    if p.anomalies:
        headline = f"{len(stats['flags'])} unusual days flagged"
        flagged = [r for r in rows if r["label"] in stats["flags"]]
        if flagged:
            extreme = max(flagged, key=lambda r: abs(r["value"] - stats["median"]))
            detail = f"Among flagged dates, {extreme['label']} was furthest from the overall median at {fmt(extreme)}. The period median was {fmt({'value': stats['median']})}."
        advice = (
            "Cross-check flagged dates against weather and service logs before adjusting the demand forecast."
            if stats["flags"]
            else "Continue monitoring daily demand. No observation crossed the screening threshold."
        )
    return dict(headline=headline, detail=detail, recommendation=advice)
