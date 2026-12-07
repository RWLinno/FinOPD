# Private factor provider contract

The public default is `finopd_studio/assets/basic_us.jsonl`: six familiar technical
expressions with equal weights. The legacy field `Information_Ratio_with_cost`
is used as a routing weight. A value of 1 in this public file is **not an estimated
information ratio**. No performance advantage is claimed for this basic library.

Set `FINOPD_FACTOR_MANIFEST` to a private JSONL file outside this repository. Each
line has `name`, `expr`, and a finite numeric `Information_Ratio_with_cost` weight.
Use only the documented, bounded DSL operations implemented in
`vendor/finvl/factors/dsl_engine.py`. No Python object access is permitted.

The runtime loads the file once, preserves duplicate-name records by their line
index, fingerprints the bytes and freezes this snapshot until restart. Reports
expose aggregate evidence and opaque IDs, never the private expression or name.
Do not place private files under `web/`, `data/sample/`, container images, Git LFS,
build output, model cards, checkpoints, or generated source archives.

Maintain private model/factor versioning on the owner-controlled server. An external
factor service can implement the same value/score contract with HTTPS and scoped
credentials. Authentication credentials belong in server environment variables;
the browser should only talk to the research API. Public code cannot reproduce a
private library's results without authorized access; describe that boundary plainly.
