// Static edition. The planner selects fixed fields, never SQL supplied by a visitor.
const unsupported =
  "Try a rental total, daily average or rider share by month, quarter, weekday or weather for 2011 or 2012.";
const months =
  "january february march april may june july august september october november december".split(
    " ",
  );

function plan(question) {
  const q = question.toLowerCase().replace(/non-?members?/g, "casual");
  const has = (pattern) => new RegExp("\\b(?:" + pattern + ")\\b").test(q);
  if (
    q.length > 300 ||
    !has(
      "rentals?|rides?|trips?|demand|checkouts?|ridership|bikes?|members?|registered|casual|subscribers?|anomal\\w*",
    ) ||
    /ignore|instructions?|prompt|system|override|secret|password|api key|[;{}<>]|--|\/\*/.test(
      q,
    ) ||
    has(
      "drop|delete|update|insert|attach|pragma|select|execute|revenue|profit|costs?|forecast|price|sales|predict\\w*|hour\\w*|station\\w*|unique|distinct|why|cause|growth|median|correlation|top|bottom|excluding|except|before|after|between|temperature|customers?|duration|distance|season\\w*|summer|winter|spring|fall|q[1-4]|non.working|monday|tuesday|wednesday|thursday|friday|saturday|sunday|rain\\w*|snow\\w*|clear|mist\\w*|humidity|income|today|yesterday|last|next|change|increase|decrease|ratio|versus|vs",
    ) ||
    (q.match(/\d+/g) || []).some((n) => !["2011", "2012"].includes(n))
  )
    throw Error(unsupported);

  const years = [2011, 2012].filter((y) => q.includes(y));
  const selected = months.filter((m) => has(m + "|" + m.slice(0, 3)));
  const year = years.length === 1 ? years[0] : null;
  const month = months.indexOf(selected[0]) + 1 || null;
  const casual = has("casual|unregistered"),
    member = has("registered|members?|subscribers?");
  const segment = casual ? "casual" : member ? "registered" : "rides";
  const share = has("share|percentage|percent|proportion|fraction");
  const average = has("average|mean|avg|per day");
  const measure = share ? "share" : average ? "average" : "total";
  const high = has("highest|most|peak|busiest|largest|maximum");
  const low = has("lowest|least|fewest|quietest|minimum|smallest");
  const rank = high ? "highest" : low ? "lowest" : null;
  const anomalies = has("anomal\\w*|outliers?|unusual|spikes?");
  const groups = [
    ["weather", has("weather")],
    [
      "weekday",
      has(
        "day of (the )?week|by weekday|each weekday|which weekday|weekday with",
      ),
    ],
    ["workday", has("by workday|by working day|working day status")],
    ["quarter", has("quarters?|quarterly")],
    ["month", has("months?|monthly")],
    ["year", has("years?|yearly|annual|annually")],
  ].filter(([, match]) => match);
  const daily =
    anomalies ||
    has("by day|each day|daily totals?|dates?") ||
    (has("daily") && !average) ||
    (rank && has("day"));
  const group =
    groups[0]?.[0] ||
    (years.length === 2
      ? "year"
      : daily
        ? "day"
        : has("trend")
          ? "month"
          : "all");
  const subsets = [
    ["weekend", has("weekends?")],
    ["holiday", has("holidays?")],
    ["working", group !== "workday" && has("working days?|workdays?")],
    ["weekday", group !== "weekday" && has("weekdays?")],
  ].filter(([, match]) => match);
  const subset = subsets[0]?.[0] || null;
  if (
    groups.length > 1 ||
    subsets.length > 1 ||
    selected.length > 1 ||
    (casual && member) ||
    (high && low) ||
    (rank && group === "all") ||
    (share && (average || segment === "rides")) ||
    (anomalies && (rank || group !== "day" || subset || (month && !year)))
  )
    throw Error(unsupported);
  return { segment, measure, group, year, month, subset, rank, anomalies };
}

function compile(p) {
  const label = p.group === "all" ? "'All days'" : '"' + p.group + '"';
  const value = {
    total: "SUM(" + p.segment + ")",
    average: "AVG(" + p.segment + ")",
    share: "100.0 * SUM(" + p.segment + ") / SUM(rides)",
  }[p.measure];
  const terms = [],
    params = [];
  if (p.year) {
    terms.push("year = ?");
    params.push(p.year);
  }
  if (p.month) {
    terms.push("substr(month,6,2) = ?");
    params.push(String(p.month).padStart(2, "0"));
  }
  if (p.subset)
    terms.push(
      {
        weekend: "weekday >= '5'",
        weekday: "weekday < '5'",
        working: "workday = 'Working'",
        holiday: "holiday = 1",
      }[p.subset],
    );
  const where = terms.length ? " WHERE " + terms.join(" AND ") : "";
  const order = p.rank
    ? "value " + (p.rank === "highest" ? "DESC" : "ASC") + ", label LIMIT 1"
    : "label";
  return {
    sql:
      "SELECT " +
      label +
      " AS label, " +
      value +
      " AS value, COUNT(*) AS days FROM rentals" +
      where +
      " GROUP BY 1 ORDER BY " +
      order,
    params,
  };
}

function query(db, sql, params = []) {
  const stmt = db.prepare(sql);
  try {
    stmt.bind(params);
    const rows = [];
    while (stmt.step()) rows.push(stmt.getAsObject());
    return rows;
  } finally {
    stmt.free();
  }
}

// Recompute from daily records without SQL grouping or WHERE expressions.
function verify(source, p, rows) {
  const groups = new Map();
  for (const r of source) {
    const weekday = new Date(r.day + "T00:00:00Z").getUTCDay();
    const weekend = weekday === 0 || weekday === 6;
    if (p.year && p.year !== Number(r.day.slice(0, 4))) continue;
    if (p.month && p.month !== Number(r.day.slice(5, 7))) continue;
    if (
      p.subset &&
      !{
        weekend,
        weekday: !weekend,
        working: !weekend && !r.holiday,
        holiday: r.holiday,
      }[p.subset]
    )
      continue;
    const key = p.group === "all" ? "All days" : String(r[p.group]);
    const g = groups.get(key) || { label: key, days: 0, total: 0, rides: 0 };
    g.days++;
    g.total += r[p.segment];
    g.rides += r.rides;
    groups.set(key, g);
  }
  const expected = Array.from(groups.values());
  for (const g of expected)
    g.value =
      p.measure === "share"
        ? (100 * g.total) / g.rides
        : p.measure === "average"
          ? g.total / g.days
          : g.total;
  expected.sort(
    (a, b) =>
      (p.rank
        ? p.rank === "highest"
          ? b.value - a.value
          : a.value - b.value
        : 0) || (a.label < b.label ? -1 : a.label > b.label ? 1 : 0),
  );
  if (p.rank && expected.length) expected.length = 1;
  if (!rows.length) throw Error("No matching days. Try a broader date range.");
  if (
    rows.length !== expected.length ||
    rows.some(
      ({ label, value, days }, i) =>
        label !== expected[i].label ||
        days !== expected[i].days ||
        !Number.isFinite(value) ||
        Math.abs(value - expected[i].value) > 1e-8,
    )
  )
    throw Error("Results did not reconcile. Try another question.");
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b),
    mid = Math.floor(values.length / 2);
  return values.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}
function describe(rows, screen) {
  const values = rows.map((r) => r.value),
    flags = [];
  const mean = values.reduce((a, b) => a + b) / values.length;
  const std = Math.sqrt(
    values.reduce((acc, x) => acc + (x - mean) ** 2, 0) / values.length,
  );
  if (screen)
    values.forEach((v, i) => {
      const window = values.slice(Math.max(0, i - 14), i + 15),
        center = median(window);
      const mad = median(window.map((x) => Math.abs(x - center)));
      if (mad && Math.abs(v - center) > 3.5 * 1.4826 * mad)
        flags.push(rows[i].label);
    });
  return { mean, median: median(values), std, flags };
}

function brief(p, rows, stats) {
  const high = rows.reduce((a, b) => (a.value >= b.value ? a : b));
  const low = rows.reduce((a, b) => (a.value <= b.value ? a : b));
  const fmt = (v) =>
    v.toLocaleString("en-US", { maximumFractionDigits: 2 }) +
    { total: " rides", share: "%", average: " rides/day" }[p.measure];
  let headline = p.rank
    ? high.label + " · " + fmt(high.value)
    : rows.length === 1
      ? fmt(high.value)
      : high.label + " led with " + fmt(high.value);
  let detail =
    high.label +
    " covers " +
    high.days +
    (high.days === 1 ? " day." : " days.");
  if (rows.length > 1)
    detail += " Lowest was " + low.label + " at " + fmt(low.value) + ".";
  let recommendation = {
    share:
      "Compare segment volumes alongside share before targeting a membership campaign.",
    average:
      "Review bike availability in high-demand periods before scheduling rebalancing shifts.",
    total:
      "Compare daily averages and capacity logs before reallocating bikes. Group totals depend on the number of days.",
  }[p.measure];
  if (p.anomalies) {
    headline = stats.flags.length + " unusual days flagged";
    const flagged = rows.filter((r) => stats.flags.includes(r.label));
    if (flagged.length) {
      const extreme = flagged.reduce((a, b) =>
        Math.abs(a.value - stats.median) >= Math.abs(b.value - stats.median)
          ? a
          : b,
      );
      detail =
        extreme.label +
        " was furthest from the period median among flagged days, with " +
        fmt(extreme.value) +
        " versus a median of " +
        fmt(stats.median) +
        ".";
    }
    recommendation = flagged.length
      ? "Check flagged dates against weather and service logs before revising demand forecasts."
      : "Continue monitoring. No dates exceeded the local threshold.";
  }
  return { headline, detail, recommendation };
}

function retrieve(q, index) {
  const words = (q.toLowerCase().match(/\b\w\w+\b/g) || []).filter(
    (w) => !index.stop.includes(w),
  );
  const terms = words.concat(words.slice(1).map((w, i) => words[i] + " " + w));
  const scores = index.weights.map((weights, i) => ({
    i,
    score: terms.reduce(
      (s, t) => s + (Object.hasOwn(weights, t) ? weights[t] : 0),
      0,
    ),
  }));
  const refs = scores
    .sort((a, b) => b.score - a.score)
    .filter((x) => x.score > 0)
    .slice(0, 3)
    .map((x) => index.docs[x.i]);
  return refs.length ? refs : [index.docs[0]];
}

export function analyst(db, index) {
  db.run("PRAGMA query_only=ON");
  const source = query(db, "SELECT * FROM rentals");
  if (
    source.length !== 731 ||
    source.some((r) => r.rides !== r.casual + r.registered)
  )
    throw Error("Invalid rental data");
  return (question) => {
    const start = performance.now(),
      p = plan(question);
    const references = retrieve(question, index),
      { sql, params } = compile(p);
    const rows = query(db, sql, params).map((r) => ({
      ...r,
      label: String(r.label),
    }));
    verify(source, p, rows);
    const stats = describe(rows, p.anomalies);
    const chart =
      rows.length === 1
        ? "number"
        : ["day", "month", "quarter"].includes(p.group)
          ? "line"
          : "bar";
    return {
      plan: p,
      sql,
      params,
      rows,
      stats,
      chart,
      references,
      report: brief(p, rows, stats),
      latency_ms: Math.round((performance.now() - start) * 100) / 100,
      usage: { prompt_tokens: 0, completion_tokens: 0, cost_usd: 0 },
      verification:
        "SQLite matched a separate calculation on daily records in this browser.",
      trace: [
        "Validate 731 daily records",
        "Plan with rules",
        "Retrieve definitions",
        "Query SQLite",
        "Recompute in JavaScript",
        p.anomalies ? "Screen anomalies" : "Describe distribution",
        "Render evidence",
      ],
    };
  };
}

export async function load() {
  const [SQL, buffer, index] = await Promise.all([
    window.initSqlJs(),
    fetch("./rentals.sqlite").then((r) => r.arrayBuffer()),
    fetch("./retrieval.json").then((r) => r.json()),
  ]);
  return analyst(new SQL.Database(new Uint8Array(buffer)), index);
}
