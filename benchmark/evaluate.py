import argparse
import csv
import json
import math
import os
import platform
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from insightops.agent import run
from insightops.planning import Compatible, Offline
from insightops.tools import ROOT

HERE = Path(__file__).parent
with (ROOT / "data/day.csv").open(newline="") as stream:
    SOURCE = list(csv.DictReader(stream))


def cases():
    for line in (HERE / "questions.txt").read_text().splitlines():
        level, q, spec = line.split("|")
        yield level, q, dict(token.split(":") for token in spec.split() if token != "*")


def oracle(p):
    """Reference implementation using only raw CSV fields and Python arithmetic."""
    bins = defaultdict(list)
    for r in SOURCE:
        date = r["dteday"]
        year = date[:4]
        m = int(r["mnth"])
        day = (int(r["weekday"]) + 6) % 7
        allowed = {
            "weekend": day >= 5,
            "weekday": day < 5,
            "working": r["workingday"] == "1",
            "holiday": r["holiday"] == "1",
        }
        if (
            year != p.get("year", year)
            or m != int(p.get("month", m))
            or not allowed.get(p.get("subset"), True)
        ):
            continue
        label = {
            "day": date,
            "month": date[:7],
            "year": year,
            "quarter": year + " Q" + str((m + 2) // 3),
            "weekday": str(day)
            + " "
            + "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()[day],
            "workday": ["Non-working", "Working"][int(r["workingday"])],
            "weather": [
                "",
                "Clear",
                "Mist",
                "Light precipitation",
                "Heavy precipitation",
            ][int(r["weathersit"])],
        }.get(p.get("group"), "All days")
        bins[label].append(r)
    result = []
    for k, records in sorted(bins.items()):
        field = p.get("segment", "rides")
        total = sum(int(r["cnt" if field == "rides" else field]) for r in records)
        if p.get("measure") == "average":
            total /= len(records)
        if p.get("measure") == "share":
            total = 100 * total / sum(int(r["cnt"]) for r in records)
        result.append((k, total, len(records)))
    if "rank" in p:
        result = [
            (max if p["rank"] == "highest" else min)(result, key=lambda row: row[1])
        ]
    flags = []
    if "anomalies" in p:
        for i, (label, v, _) in enumerate(result):
            neighbors = [x[1] for j, x in enumerate(result) if abs(i - j) <= 14]
            center = median(neighbors)
            scale = median(abs(x - center) for x in neighbors)
            if scale and abs(v - center) / scale > 5.1891:
                flags.append(label)
    return result, flags


def matches(d, p):
    expected, flags = oracle(p)
    return (
        len(expected) == len(d["rows"])
        and flags == d["stats"]["flags"]
        and all(
            k == r["label"]
            and n == r["days"]
            and math.isclose(v, r["value"], rel_tol=1e-8)
            for (k, v, n), r in zip(expected, d["rows"], strict=False)
        )
    )


def grounded(d, actual):
    """Audit the numerical claims in the report as well as the evidence rows."""
    if not matches(d, actual):
        return False
    expected, flags = oracle(actual)

    def numbers(text):
        return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))

    allowed = {str(len(flags))}
    for label, v, n in expected:
        allowed.update(numbers(label))
        allowed.add(str(n))
        allowed.add(f"{v:.2f}".removesuffix(".00"))
    allowed.add(f"{median(r[1] for r in expected):.2f}".removesuffix(".00"))
    return (
        numbers(
            " ".join(
                d["report"][key] for key in ["headline", "detail", "recommendation"]
            )
        )
        <= allowed
    )


def evaluate(planner, baseline=False):
    results = []
    for level, q, gold in cases():
        d = run(q, planner, baseline)
        done = "report" in d
        actual = {
            k: str(v)
            for k, v in d.get("plan", {}).items()
            if v is not None and v is not False
        }
        expected_plan = {"measure": "total", "segment": "rides", "group": "all", **gold}
        results.append(
            dict(
                question=q,
                level=level,
                correct=done and matches(d, gold) and actual == expected_plan,
                completed=done,
                unsupported=done and not grounded(d, actual),
                plan=actual,
                error=d.get("error"),
                **{
                    k: d[k]
                    for k in [
                        "latency_ms",
                        "executions",
                        "succeeded",
                        "attempts",
                        "usage",
                    ]
                },
            )
        )

    def total(k):
        return sum(r[k] for r in results)

    def usage(k):
        return (
            None
            if any(r["usage"].get("missing") or r["usage"][k] is None for r in results)
            else sum(r["usage"][k] for r in results)
        )

    n = len(results)
    return dict(
        n=n,
        correct=total("correct"),
        accuracy=total("correct") / n,
        completion=total("completed") / n,
        sql_success=total("succeeded") / total("executions")
        if total("executions")
        else None,
        hallucination_proxy=total("unsupported") / total("completed")
        if total("completed")
        else None,
        mean_ms=round(mean(r["latency_ms"] for r in results), 3),
        median_ms=median(r["latency_ms"] for r in results),
        prompt_tokens=usage("prompt_tokens"),
        completion_tokens=usage("completion_tokens"),
        cost_usd=usage("cost_usd"),
        results=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    live = parser.parse_args().live
    if live and not all(
        os.getenv(k) for k in ["LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY"]
    ):
        parser.error("Set LLM_MODEL, LLM_BASE_URL and LLM_API_KEY")
    runs = {
        "python": platform.python_version(),
        "os": platform.system(),
        "model": os.getenv("LLM_MODEL") if live else "offline",
    }
    for mode in ["agent", "baseline"] if live else ["agent"]:
        runs[mode] = evaluate(Compatible() if live else Offline(), mode == "baseline")
        print(mode, {k: v for k, v in runs[mode].items() if k != "results"})
        print([r["question"] for r in runs[mode]["results"] if not r["correct"]])
    output = ROOT / ".live/results.json" if live else HERE / "offline.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(runs, indent=2) + "\n")
