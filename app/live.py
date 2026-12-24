"""Fetch the live Dublin Bikes snapshot for the project station.

Feed: the scheme operator's public GBFS v2 feed (no API key). It
replaced the JCDecaux v1 API, whose dublin contract changed on
2026-12-16: different station names, and almost no further updates (see
docs/01-decisions.md D1). Reports the combined mechanical+electric total.
"""
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

DUBLIN_TZ = ZoneInfo("Europe/Dublin")

GBFS_URL = "https://api.cyclocity.fr/contracts/dublin/gbfs/v2"
STATION_NAME = os.getenv("STATION_NAME", "MOUNT STREET LOWER")
MAX_FEED_AGE = timedelta(minutes=60)


class LiveFeedError(Exception):
    """Raised when the live feed is unreachable, malformed or stale."""


@dataclass
class Station:
    number: int
    name: str
    bikes: int
    stands: int
    capacity: int
    updated: datetime  # UTC


@dataclass
class Snapshot:
    station: str
    bikes: int
    stands: int
    capacity: int
    updated: datetime


def parse_feed(information: dict, status: dict) -> list[Station]:
    """Join the two GBFS documents into one row per installed station.

    `updated` is the feed's own timestamp, not the station's
    last_reported: that one only moves when a bike is taken or returned,
    so it can be hours old while the count is still current.
    """
    try:
        updated = datetime.fromtimestamp(int(status["last_updated"]), tz=timezone.utc)
        info = {s["station_id"]: s for s in information["data"]["stations"]}
        return [
            Station(
                number=int(s["station_id"]),
                name=info[s["station_id"]]["name"],
                bikes=int(s["num_bikes_available"]),
                stands=int(s["num_docks_available"]),
                capacity=int(info[s["station_id"]]["capacity"]),
                updated=updated,
            )
            for s in status["data"]["stations"]
            if s["is_installed"] and s["station_id"] in info
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise LiveFeedError(f"live feed is malformed: {exc!r}") from exc


def _get(document: str) -> dict:
    try:
        resp = requests.get(f"{GBFS_URL}/{document}.json", timeout=10)
        if resp.status_code != 200:
            raise LiveFeedError(f"live feed returned HTTP {resp.status_code}")
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise LiveFeedError(f"live feed request failed: {exc}") from exc


def fetch_stations() -> list[Station]:
    stations = parse_feed(_get("station_information"), _get("station_status"))
    if not stations:
        raise LiveFeedError("live feed returned zero stations")
    updated = stations[0].updated
    if datetime.now(timezone.utc) - updated > MAX_FEED_AGE:
        raise LiveFeedError(f"live feed is stale: last updated {updated:%Y-%m-%d %H:%M} UTC")
    return stations


def find_station(stations: list[Station], station_name: str = STATION_NAME) -> Snapshot:
    for s in stations:
        if s.name == station_name:
            return Snapshot(
                station=s.name,
                bikes=s.bikes,
                stands=s.stands,
                capacity=s.capacity,
                updated=s.updated.astimezone(DUBLIN_TZ),
            )
    raise LiveFeedError(f"station {station_name!r} not in feed")


def get_snapshot() -> Snapshot:
    return find_station(fetch_stations())
