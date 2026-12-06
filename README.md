# Portfolio Risk Analytics

A personal portfolio monitoring and hypothetical hedge analysis project.

The [brief](brief.md) states the current objective and open questions. The
[roadmap](docs/roadmap.md) defines small implementation checkpoints; the
[decisions log](docs/decisions.md) records choices as they are settled.

**CP1 is implemented:** an offline, reproducible portfolio snapshot with local
storage. **CP2 has one live Lite-account trial:** a read-only collector archived
the 2026-12-04 one-day report and mapped it into a separate, internally
reconciled date-level view. Independent account comparison, repeated daily
availability and a live scheduled Flex retrieval remain outstanding. Cloud storage,
risk calculations, a dashboard, Telegram reporting and AI orchestration are
later checkpoints.
The installed Windows task is a best-effort pilot because this PC is expected
to be off at its scheduled time; always-on hosting is deferred.

## CP1 quick start

Install `uv` if it is not already available. The project pins Python 3.12.12
in `.python-version` and has no third-party packages yet. From the repository
root in Windows PowerShell, create the local interpreter and environment:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD '.uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PWD '.uv-python'
uv python install 3.12.12
uv venv --python 3.12.12 .venv
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m portfolio_risk.data validate tests/fixtures/valid
.\.venv\Scripts\python.exe -m portfolio_risk.data publish tests/fixtures/valid --store local_data
.\.venv\Scripts\python.exe -m portfolio_risk.data list --store local_data
.\.venv\Scripts\python.exe -m portfolio_risk.data show demo-2026-12-04 --store local_data --positions-only
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The interpreter, environment, cache, and `local_data/` are ignored by Git.
The tracked example is synthetic and must never be replaced
with an account export. Publication creates `local_data/snapshots/<snapshot_id>`
and refuses to overwrite an existing ID. Validation outputs `complete`,
`degraded`, or `failed`. Publishing a failed source exits with code 2.

Read the [data contract](docs/data-contract.md) and [Data Agent contract](agents/data-agent.md)
before writing a broker or cloud adapter. They are plain documentation and Python
interfaces, independent of an AI model provider.

## CP2 Flex daily collection

IBKR Lite does not support the TWS trading API. Flex Web Service works on this
account in one live trial. See the [source assessment](docs/ibkr-access-options.md)
and [CP2 runbook](docs/cp2-flex-runbook.md).

After configuring a daily Activity Flex XML query and token in Client Portal,
place these values in a local `.env` file (ignored by Git):

```text
IBKR_FLEX_TOKEN=<token>
IBKR_FLEX_QUERY_ID=<query ID>
IBKR_ACCOUNT_ID=<account ID>
```

Then, from PowerShell with `$env:PYTHONPATH = 'src'` (set the actual US report date):

```powershell
.\.venv\Scripts\python.exe -m portfolio_risk.data.flex_cli --expected-date 2026-12-04
.\.venv\Scripts\python.exe -m portfolio_risk.data.flex_cli --expected-date 2026-12-04 --shape
.\.venv\Scripts\python.exe -m portfolio_risk.data.flex_daily_cli --expected-date 2026-12-04
```

The first command archives exact XML bytes under ignored `local_data/flex_reports/`
only when the one-day statement date and account match. The second prints XML
section and field *names*, without values, for mapping review. After editing
the saved query, use `--refresh` on the first command to preserve and refetch
the new raw version. The third command creates a versioned, internally
reconciled date-level portfolio in ignored `local_data/daily_reports/`. See
the [daily contract](docs/flex-daily-contract.md) for its limits: it is not a
CP1 timestamped snapshot. The unattended runner is
`scripts/collect_flex_once.ps1`. The local Task Scheduler task is registered.

For the required **after-sign-out** run on this passwordless Windows account,
run `scripts/configure_localservice_acl.ps1` once from an elevated PowerShell
window, then run `scripts/generate_flex_task.ps1` and import the generated
XML from `local_data/scheduler/` in Task Scheduler. The installed task runs as
LocalService without a Windows password. A Sunday manual run returned `0x0`
and logged the service SID; the first scheduled trading-day pull is pending.
See the [runbook](docs/cp2-flex-runbook.md).
