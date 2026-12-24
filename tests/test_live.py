import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import app.live
from app.live import LiveFeedError, fetch_stations, find_station, parse_feed

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "gbfs_sample.json").read_text()
)


def stations():
    return parse_feed(FIXTURE["information"], FIXTURE["status"])


def serve(monkeypatch, last_updated):
    status = {**FIXTURE["status"], "last_updated": int(last_updated)}
    docs = {"station_information": FIXTURE["information"], "station_status": status}
    monkeypatch.setattr(app.live, "_get", docs.__getitem__)


def test_find_station_extracts_fields():
    snap = find_station(stations(), "MOUNT STREET LOWER")
    assert (snap.bikes, snap.stands, snap.capacity) == (3, 37, 40)
    assert snap.updated.tzinfo is not None  # Dublin-aware, not naive


def test_updated_is_feed_time_not_station_last_reported():
    # The station last changed 5 h before the feed was generated.
    assert find_station(stations()).updated.timestamp() == 1798100270


def test_uninstalled_station_is_skipped():
    assert [s.number for s in stations()] == [56, 28]


def test_missing_station_raises():
    with pytest.raises(LiveFeedError):
        find_station(stations(), "NO SUCH STATION")


def test_malformed_feed_raises():
    with pytest.raises(LiveFeedError, match="malformed"):
        parse_feed({}, {})


def test_fresh_feed_is_accepted(monkeypatch):
    serve(monkeypatch, datetime.now(timezone.utc).timestamp())
    assert len(fetch_stations()) == 2


def test_stale_feed_raises(monkeypatch):
    serve(monkeypatch, datetime.now(timezone.utc).timestamp() - 2 * 3600)
    with pytest.raises(LiveFeedError, match="stale"):
        fetch_stations()
