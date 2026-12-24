import json
from datetime import timezone
from pathlib import Path

import pytest

from app.live import parse_feed
from scripts.ingest_snapshot import INSERT_SQL, main, to_rows

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "gbfs_sample.json").read_text()
)


def test_to_rows_maps_stations_to_column_tuples():
    rows = to_rows(parse_feed(FIXTURE["information"], FIXTURE["status"]))
    assert len(rows) == 2
    station_id, name, ts, bikes, stands = rows[0]
    assert (station_id, name, bikes, stands) == (56, "MOUNT STREET LOWER", 3, 37)
    assert ts.tzinfo == timezone.utc
    # Tuple arity matches the INSERT placeholders
    assert INSERT_SQL.count("%s") == len(rows[0])


def test_insert_sql_skips_duplicates():
    assert "ON CONFLICT DO NOTHING" in INSERT_SQL


def test_non_200_feed_exits_nonzero(monkeypatch):
    class FakeResponse:
        status_code = 503

    monkeypatch.setattr("app.live.requests.get", lambda *a, **k: FakeResponse())
    with pytest.raises(SystemExit) as exc:
        main()
    assert "503" in str(exc.value)
