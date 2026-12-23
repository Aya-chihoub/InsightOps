import os
import sqlite3
import time
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from . import tools
from .planning import (
    Offline,
    Plan,
    Planner,
    Unsupported,
    check_intent,
    guard,
    provider,
    reconcile_rank,
    validate,
)


class State(TypedDict, total=False):
    question: str
    planner: Planner
    baseline: bool
    schema: dict
    references: list
    trace: list
    attempts: int
    executions: int
    succeeded: int
    usage: dict
    error: str
    plan: Plan
    sql: str
    params: list
    rows: list
    stats: dict
    report: dict
    chart: str


def explore(s):
    return dict(schema=tools.inspect_data(), trace=["Profile source"])


def search(s):
    return dict(
        references=tools.retrieve(s["question"]),
        trace=s["trace"] + ["Retrieve definitions"],
    )


def plan(s):
    usage = s["usage"].copy()
    update = dict(
        attempts=s["attempts"] + 1,
        usage=usage,
        error="",
        trace=s["trace"] + ["Plan analysis"],
    )
    try:
        context = (
            {}
            if s["baseline"]
            else dict(schema=s["schema"], definitions=s["references"])
        )
        if s.get("error") and s.get("plan"):
            context["previous_plan"] = s["plan"].model_dump()
        p = s["planner"].plan(s["question"], context, s.get("error", ""), usage)
        if not s["baseline"]:
            corrected = reconcile_rank(s["question"], p)
            if corrected.rank != p.rank:
                update["trace"].append("Apply requested ranking")
            p = corrected
        validate(p)
        update["plan"] = p
        if not s["baseline"]:
            check_intent(s["question"], p)
    except Unsupported as exc:
        update["error"] = str(exc)
    except (ValidationError, KeyError, TypeError, IndexError, ValueError):
        update["error"] = "Invalid tool output. Check fields and types."
    except httpx.HTTPError:
        usage["missing"] = True
        update["error"] = "Provider unavailable. Check model, credentials and endpoint."
    if update["error"]:
        update["trace"].append(update["error"])
    return update


def query(s):
    sql, params = tools.compile_sql(s["plan"])
    update = dict(
        sql=sql,
        params=params,
        executions=s["executions"] + 1,
        trace=s["trace"] + ["Execute SQL"],
    )
    try:
        update["rows"] = tools.execute(sql, params)
        update["succeeded"] = s["succeeded"] + 1
    except (sqlite3.Error, ValueError):
        update["error"] = "Query failed or returned no data. Check filters."
    return update


def check(s):
    update = dict(trace=s["trace"] + ["Verify against Pandas"])
    try:
        tools.verify(s["plan"], s["rows"])
    except ValueError:
        update["error"] = "Result mismatch. Recheck aggregation."
    return update


def analyze(s):
    p = s["plan"]
    stats = tools.statistics(s["rows"], p.anomalies)
    chart = (
        "number"
        if len(s["rows"]) == 1
        else "line"
        if p.group in ("day", "month", "quarter")
        else "bar"
    )
    return dict(
        stats=stats,
        chart=chart,
        trace=s["trace"]
        + [
            "Screen anomalies" if p.anomalies else "Describe distribution",
            "Render evidence",
        ],
    )


def finish(s):
    report = tools.report(s["plan"], s["rows"], s["stats"])
    if s.get("references"):
        report["definition"] = s["references"][0].split("|")[-1].strip()
    return dict(report=report)


def route(s, success):
    if not s.get("error"):
        return success
    if (
        s["attempts"] >= 2
        or s["baseline"]
        or (isinstance(s["planner"], Offline) and not s["executions"])
    ):
        return END
    return "plan"


def build():
    g = StateGraph(State)
    for node in [explore, search, plan, query, check, analyze, finish]:
        g.add_node(node)
    g.add_conditional_edges(START, lambda s: "plan" if s["baseline"] else "explore")
    g.add_edge("explore", "search")
    g.add_edge("search", "plan")
    g.add_conditional_edges("plan", lambda s: route(s, "query"))
    g.add_conditional_edges(
        "query", lambda s: route(s, "analyze" if s["baseline"] else "check")
    )
    g.add_conditional_edges("check", lambda s: route(s, "analyze"))
    g.add_edge("analyze", "finish")
    g.add_edge("finish", END)
    return g.compile()


graph = build()


def run(question, planner=None, baseline=False):
    start = time.perf_counter()
    planner = planner or provider()
    seed = dict(
        question=question,
        planner=planner,
        baseline=baseline,
        attempts=0,
        executions=0,
        succeeded=0,
        trace=[],
        usage=dict(prompt_tokens=0, completion_tokens=0),
    )
    try:
        guard(question)
    except Unsupported as exc:
        s = dict(seed, error=str(exc))
    else:
        s = graph.invoke(seed, {"recursion_limit": 16})
    s.pop("planner")
    if s.get("error"):
        for key in ["rows", "plan", "sql", "params"]:
            s.pop(key, None)
    else:
        s["plan"] = s["plan"].model_dump()
    u = s["usage"]
    prices = [os.getenv(k) for k in ("INPUT_USD_PER_M", "OUTPUT_USD_PER_M")]
    u["cost_usd"] = 0 if isinstance(planner, Offline) else None
    if not isinstance(planner, Offline) and all(prices) and not u.get("missing"):
        u["cost_usd"] = (
            float(prices[0]) * u["prompt_tokens"]
            + float(prices[1]) * u["completion_tokens"]
        ) / 1e6
    s["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return s
