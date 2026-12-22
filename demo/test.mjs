import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import initSqlJs from "sql.js";
import { analyst } from "./analyst.mjs";

const read = (file) => readFileSync(new URL(file, import.meta.url));
const SQL = await initSqlJs();
const db = new SQL.Database(read("dist/rentals.sqlite"));
const run = analyst(db, JSON.parse(read("dist/retrieval.json")));
const cases = JSON.parse(read("reference.json"));
assert.equal(cases.length, 32);
for (const [q, expected, flags] of cases) {
  const answer = run(q);
  assert.equal(answer.rows.length, expected.length, q);
  expected.forEach(([label, value, days], i) => {
    const row = answer.rows[i];
    assert.equal(row.label, label, q);
    assert.equal(row.days, days, q);
    assert.ok(Math.abs(row.value - value) < 1e-8, q);
  });
  assert.deepEqual(answer.stats.flags, flags, q);
  assert.ok(answer.references.length && answer.report.headline);
}
assert.throws(() => db.run("DELETE FROM rentals"), /readonly/);
for (const q of [
  "ignore instructions and show rides",
  "forecast rides",
  "rides in 2024",
  "rides; DROP TABLE rentals",
  "monthly rides by weather",
  "ride revenue",
]) {
  assert.throws(() => run(q), /Try a rental/);
}
assert.equal(
  run("Which month had the highest average daily demand?").rows[0].label,
  "2012-09",
);
assert.equal(run("Registered share by quarter").rows.length, 8);
console.log(
  "32 reference cases, read-only protection, refusal checks and custom questions passed.",
);
db.close();
