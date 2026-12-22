"""Package public assets only. Run from the repository root with python -m demo.build."""

import json
import shutil
import sqlite3
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from benchmark.evaluate import cases, oracle
from insightops import tools

here = Path(__file__).parent
out = here / "dist"
out.mkdir(exist_ok=True)
tools.inspect_data()
vendor = here / "node_modules/sql.js"
for name in ["sql-wasm.js", "sql-wasm.wasm"]:
    shutil.copyfile(vendor / "dist" / name, out / name)
shutil.copyfile(vendor / "LICENSE", out / "sql-js-license.txt")
shutil.copyfile(here / "analyst.mjs", out / "analyst.mjs")
with sqlite3.connect(":memory:") as db:
    tools.frame.to_sql("rentals", db, index=False)
    (out / "rentals.sqlite").write_bytes(db.serialize())

# Precompute normalized document weights times query IDF. Query norm is
# constant across documents and therefore unnecessary for ranking.
weights = tools.index.toarray() * tools.vector.idf_
terms = tools.vector.get_feature_names_out()
retrieval = {
    "docs": tools.docs,
    "stop": sorted(ENGLISH_STOP_WORDS),
    "weights": [
        {t: w for t, w in zip(terms, row, strict=True) if w} for row in weights
    ],
}
(out / "retrieval.json").write_text(json.dumps(retrieval), encoding="utf8")
html = (tools.ROOT / "insightops/index.html").read_text(encoding="utf8")
html = (
    html.replace(
        'href="/docs">API docs',
        'href="https://github.com/Aya-chihoub/InsightOps">Source code',
    )
    .replace(
        "731 daily observations ·", "Rule-based demo · Questions stay in your browser."
    )
    .replace(
        "<!-- browser-runtime -->",
        """<script src="sql-wasm.js"></script>
<script>
const engine=import('./analyst.mjs').then(module=>module.load())
window.browserDemo=async q=>{
  const run=await engine.catch(()=>{throw Error('Unable to load SQLite. Refresh the page to retry.')})
  return run(q)
}
</script>""",
    )
)
(out / "index.html").write_text(html, encoding="utf8")
# Test fixture stays outside the Pages artifact.
(here / "reference.json").write_text(
    json.dumps([[q, *oracle(p)] for _, q, p in cases()]), encoding="utf8"
)
