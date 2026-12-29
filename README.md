# EKOS in Apache Superset

**Ask (AI)**, text-to-SQL and text-to-dashboard grounded and checked by EKOS, as a Python package for an
**unmodified** Apache Superset (EKOS RFC 0319). This repository was a fork of Superset up to 4.1.1 (tag
`ekos-4.1.1-fork`); since Superset 6.1.0 it holds only the package, its tests and the image definition, and the
image changes none of Superset's own files (`scripts/check-no-patches.sh`, `PATCHES.md`).

```python
# superset_config.py
EKOS_AI_ENABLED = True
from ekos_superset.register import register as FLASK_APP_MUTATOR
```

`register` adds the Ask API (`/api/v1/ekos_ai/…`) and the "Ask (AI)" page (`/ekos-ai/`), which the fork's one
patched upstream file used to do. If `superset_config.py` already has a `FLASK_APP_MUTATOR`, call `register(app)`
from it.

## Answers come from EKOS

Every question is answered from the knowledge EKOS compiled, read over MCP (`ekos_mcp.py`,
`knowledge.py`). Superset never reads the database's own catalog for this, and there is no
fallback: when EKOS cannot be reached, or has compiled no tables, nothing is answered.

For each question:

1. **Schema from EKOS.** `ekos_ossie_export` gives the compiled tables with their descriptions,
   synonyms, columns, primary keys and foreign-key joins, each with its ledger id and evidence
   (cached 5 minutes). `EKOS_AI_TABLES` narrows it; a table EKOS has not compiled cannot be queried.
2. **Relevant tables.** `ekos_search` ranks the question's words, combined with matches on names,
   synonyms and descriptions; tables joined by a foreign key to the best ones come along.
3. **Engine rules.** `ekos_sql_check` with only `dialect` returns the engine's rules (row limits,
   integer division, quoting, dates). They go into the prompt.
4. **SQL is written by EKOS** when the endpoint offers `ekos_sql_generate` (EKOS RFC 0250): EKOS's
   own text-to-SQL agent, measured on BIRD, writes the query from the compiled schema and probes the
   live database read-only; Superset only applies its guard and runs it. Otherwise (and for
   dashboard charts) **the model proposes** SQL or chart specs from that schema only, as JSON. It
   sees names and meanings, **never row values**.
5. **Checks.** `guard.check_sql` (one read-only SELECT over EKOS's tables, no system schema, no
   file/sleep/dblink functions, a row limit), then `ekos_sql_check` against the compiled schema
   (unknown columns with the nearest real names, joins off the foreign keys, dialect mistakes).
   An error goes back to the model once; if it is still there, the question is refused with EKOS's
   findings and nothing runs. For a dashboard, every chart's SQL goes through the same checks.
6. **The answer** carries an `ekos` block: the tables used (ledger id, description, evidence), the
   foreign-key joins between them, the check's warnings and its note. The page shows it under
   "From EKOS".

The query then runs with a deadline (`EKOS_AI_QUERY_TIMEOUT`, 15 s): PostgreSQL's `statement_timeout`, or
for DuckDB, which has none, `interrupt()` from a timer (`deadline.py`). Dashboards are built with Superset's own
commands, owned by the caller, after `planner.form_data` checks each spec against its result's
columns. The person's text is delimited data (`<question>`, angle brackets removed, 600 characters).

## Configuration (`superset_config.py`)

| Key | Meaning |
|---|---|
| `EKOS_AI_ENABLED` | off by default; nothing is registered when false |
| `EKOS_MCP_URL` | the EKOS MCP endpoint: `ekos mcp serve --http <addr>` (`http://host:port/mcp`) or a console project's gateway (`https://<console>/mcp/<tenant>/<project>`) |
| `EKOS_MCP_TOKEN_ENV` | name of the environment variable holding the bearer token (default `EKOS_MCP_TOKEN`); for the console, an API token with the **read** role |
| `EKOS_MCP_DATABASE` | only tables of this `[[databases]]` name (optional) |
| `EKOS_MCP_STATUS` | which business meanings to show the model: `confirmed` (default), `hypothesis` or `all` |
| `EKOS_AI_DASHBOARD_MODE` | how a dashboard is built: `auto` (default) uses `terms` when EKOS offers `ekos_dashboard_compile`, it lists a gold mart and `EKOS_AI_DIALECT` is `trino` (EKOS compiles terms for the plan's Trino catalog and reconciles with silver there; gold marts on DuckDB stay on `sql`), else `sql`; `terms`: the model names terms only, EKOS compiles each chart's SQL and every chart is reconciled with silver before anything is created (EKOS RFC 0248); `sql`: the model writes each chart's SQL and EKOS checks it |
| `EKOS_MCP_TIMEOUT` | seconds per EKOS call (default 30) |
| `EKOS_AI_DIALECT` | the engine for EKOS's checks and the guard: `postgres` (default), `trino`, `oracle`, `duckdb` (EKOS 1.6.0+), … An EKOS that does not know the dialect is an error, never a passed check |
| `EKOS_AI_DATABASE` | name of the Superset database connection to query (use a **read-only role**) |
| `EKOS_AI_SCHEMA` | schema the queries run in |
| `EKOS_AI_TABLES` | comma list of tables the model may use, out of those EKOS knows (recommended) |
| `EKOS_AI_MODEL`, `EKOS_AI_BASE_URL` | Anthropic Messages API |
| `EKOS_AI_KEY_ENV` | name of the environment variable holding the model key (default `ANTHROPIC_API_KEY`) |
| `EKOS_AI_MAX_ROWS` | row limit (default 200) |
| `EKOS_AI_QUERY_TIMEOUT` | seconds a query may run (default 15) |
| `EKOS_AI_PER_USER_PER_DAY` | questions (SQL or dashboard) per Superset user per UTC day (default 5) |
| `EKOS_AI_PER_DAY` | questions per day for the whole instance (default 50) |

Permissions: the `EkosAI` resource (`can read` for SQL, `can write` for dashboards); Admin has both.

The EKOS tools used are all read-only and in the console's scoped set: `ekos_ossie_export`,
`ekos_search`, `ekos_sql_check`, and `ekos_sql_generate` when the project turns it on
(it calls a model; EKOS and the console cap it too).

## DuckDB gold marts (EKOS RFC 0259)

The image ships `duckdb` and `duckdb-engine` at the versions in `requirements/ekos-image.txt`
(DuckDB 1.5.6, the release the lakehouse writes the marts with; a reader older than the writer
cannot open the file, so bump both together). Add the connection in Superset with

- SQLAlchemy URI: `duckdb:////marts/marts.duckdb`
- Advanced → Other → Engine parameters:

  ```json
  {"connect_args": {"read_only": true,
                    "config": {"enable_external_access": false, "lock_configuration": true}}}
  ```

and set `EKOS_AI_DIALECT = "duckdb"` (or `"dialect": "duckdb"` on the source in `EKOS_AI_SOURCES`).
No Superset setting is needed for these parameters. Both settings go in `config`, which DuckDB
applies when it opens the file: with `lock_configuration` no later `SET` can undo them, and with
`enable_external_access = false` DuckDB refuses `read_csv('/etc/passwd')`, `ATTACH`, `COPY … TO`
and `INSTALL` with a permission error (checked in the image). Do not add other `config` keys:
duckdb-engine sets keys DuckDB does not know at open time with `SET` after opening, which the lock
refuses.

The guard is the second barrier. For every dialect it refuses DuckDB's file and network table
functions (`read_csv*`, `read_parquet`, `read_json*`, `read_text`, `read_blob`, `glob`,
`iceberg_scan`, `delta_scan`, `parquet_*`, `sniff_csv`, `query`, `query_table`), `getenv`, the
statements `ATTACH`, `DETACH`, `COPY`, `EXPORT`, `IMPORT`, `INSTALL`, `LOAD`, `PRAGMA`, `SET`,
`RESET`, `CALL` (by their first word, before parsing), a string used as a table (`FROM '/etc/passwd'`),
and the `system` / `temp` catalogs.

## Not done yet

The abuse/ban policy of EKOS RFC 0249 is not wired in here (the daily limits are); until it is,
keep the instance behind sign-in. The two limits are checked then counted, so two requests at the
same moment can pass one over the limit. Question text is sent to the model provider.
`ekos_sql_check` is static: it cannot see value spellings or row counts.

## Build

`Dockerfile` installs the package and the drivers in `requirements/ekos-image.txt` into the official
`apache/superset` image (`SUPERSET_VERSION`, 6.1.0). The tests run in the built image: `tests/` (a fake EKOS and a
scripted model; no network, no model calls). `scripts/check-no-patches.sh <image> apache/superset:<version>`
compares every file of Superset's own code in both images and fails on any difference.

```bash
docker build -t ekos-superset:dev .
scripts/check-no-patches.sh ekos-superset:dev apache/superset:6.1.0
docker run --rm -u 0 -v "$PWD/tests:/t/tests:ro" -w /t --entrypoint sh ekos-superset:dev -c \
  'uv pip install -q --python /app/.venv/bin/python pytest pytest-mock freezegun && /app/.venv/bin/python -m pytest -q --noconftest tests'
```

### Ask on a running stack

The tests above never start Superset. `scripts/ask-check.py` asks a question on a running instance in a real
browser (Playwright), at the site root or under `SUPERSET_APP_ROOT` (`/bi` behind the EKOS console), and fails
when a request or the "Open dashboard" link leaves the app root. Run it in both modes before an image is
published:

```bash
scripts/ask-check.py --page http://127.0.0.1:8000/bi/ekos-ai/ --signin "<the console's one-time sign-in URL>" \
  --sql "What are our total sales?" --dashboard "Total sales per month" --stub-dashboard 2
ASK_CHECK_PASSWORD=… scripts/ask-check.py --page http://127.0.0.1:8088/ekos-ai/ --login analyst --sql "…"
```

A model that builds no dashboard leaves the link unchecked (exit 3); `--stub-dashboard <id>` checks the link
against the server's answer shape for an existing dashboard, and says so.

### Upgrading from the 4.1.1 fork

- Set `FLASK_APP_MUTATOR` as above; every `EKOS_AI_*` setting keeps its name and meaning.
- Module paths: `ekos_superset.<x>` is now `ekos_superset.<x>` (the sign-in middleware and the role script
  below).
- The metadata database: `superset db upgrade` (4.1.1 → 6.1.0 keeps every dataset, metric, chart and dashboard;
  measured in EKOS's P7.3 and P7.6). Opening a dashboard in 6.1 rewrites its label colours in its
  `json_metadata` (`shared_label_colors`, `map_label_colors`) into 6.x's form; the migration itself leaves
  it unchanged. EKOS's drift check (RFC 0258) compares layouts and charts, not this field.

## Public sign-in (EKOS RFC 0251)

Behind Azure Container Apps' authentication (require sign-in), `ekos_superset.remote_user.PlatformUser`
turns `X-MS-CLIENT-PRINCIPAL-IDP` / `-NAME` into `REMOTE_USER` (`<idp>:<name>`, e.g. `github:octocat`):

```python
from flask_appbuilder.security.manager import AUTH_REMOTE_USER
from ekos_superset.remote_user import PlatformUser
AUTH_TYPE = AUTH_REMOTE_USER
AUTH_USER_REGISTRATION = True
AUTH_USER_REGISTRATION_ROLE = "EkosPublic"
ADDITIONAL_MIDDLEWARE = [PlatformUser]
```

After `superset init`, `python -m ekos_superset.public_role` creates `EkosPublic` (Gamma without SQL
Lab, plus Ask (AI) and access to `EKOS_AI_DATABASE`) and makes the `EKOS_ADMINS` sign-in names Admin.
Only behind that authentication: it strips the headers from outside requests.
