# Portfolio Risk Analytics

A personal portfolio monitoring and hypothetical hedge analysis project.

The [brief](brief.md) states the current objective and open questions. The
[roadmap](docs/roadmap.md) defines small implementation checkpoints; the
[decisions log](docs/decisions.md) records choices as they are settled.

**CP1 is implemented:** an offline, reproducible portfolio snapshot with local
storage. Live IBKR collection, cloud storage, risk calculations, a dashboard,
Telegram reporting, and AI orchestration are later checkpoints.

## CP1 quick start

Requires Python 3.12+; the implementation uses only the standard library.
From the repository root, set `PYTHONPATH=src` for the commands below.

```text
python -m portfolio_risk.data validate tests/fixtures/valid
python -m portfolio_risk.data publish tests/fixtures/valid --store local_data
python -m portfolio_risk.data list --store local_data
python -m portfolio_risk.data show demo-2026-12-04 --store local_data --positions-only
python -m unittest discover -s tests -v
```

For Windows PowerShell, first run `$env:PYTHONPATH = 'src'`. `local_data/` is
ignored by Git. The tracked example is synthetic and must never be replaced
with an account export. Publication creates `local_data/snapshots/<snapshot_id>`
and refuses to overwrite an existing ID. Validation outputs `complete`,
`degraded`, or `failed`. Publishing a failed source exits with code 2.

Read the [data contract](docs/data-contract.md) and [Data Agent contract](agents/data-agent.md)
before writing a broker or cloud adapter. They are plain documentation and Python
interfaces, independent of an AI model provider.
