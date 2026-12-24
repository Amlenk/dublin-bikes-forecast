"""Fetch one live snapshot of ALL Dublin Bikes stations and append it
to the `snapshots` table (Neon Postgres — see db/schema.sql).

Runs unattended on a GitHub Actions schedule
(.github/workflows/ingest.yml). Exits non-zero on any failure so the
workflow run shows red instead of silently green; a stale feed counts
as a failure (see app/live.py). Duplicate feed timestamps are skipped via
ON CONFLICT DO NOTHING.
"""
import os
import sys
from pathlib import Path

import psycopg

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from app.live import LiveFeedError, Station, fetch_stations  # noqa: E402

INSERT_SQL = (
    "INSERT INTO snapshots"
    " (station_id, station_name, ts, available_bikes, available_stands)"
    " VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING"
)


def env(name: str) -> str:
    value = os.getenv(name)
    if value:
        return value
    env_file = REPO / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip()
    sys.exit(f"{name} not set (env var or .env)")


def to_rows(stations: list[Station]) -> list:
    return [(s.number, s.name, s.updated, s.bikes, s.stands) for s in stations]


def main() -> None:
    try:
        rows = to_rows(fetch_stations())
    except LiveFeedError as exc:
        sys.exit(str(exc))
    with psycopg.connect(env("DATABASE_URL")) as conn, conn.cursor() as cur:
        cur.executemany(INSERT_SQL, rows)
        inserted = cur.rowcount
    print(f"fetched {len(rows)} stations; inserted {inserted} new rows")


if __name__ == "__main__":
    main()
