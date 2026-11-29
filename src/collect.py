"""Collect a snapshot of vessel positions on the Elbe from aisstream.io.

Listens to the live AIS stream for a few minutes, keeps the latest position of every
vessel, and appends one row per vessel to data/snapshots/<date>.csv.

Usage:
    AISSTREAM_API_KEY=... python -m src.collect --seconds 240
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import websockets

from src.ais import bound_for_hamburg, is_waiting, nav_status_name, ship_category
from src.zones import SUBSCRIPTION_BOX, zone_of

STREAM_URL = "wss://stream.aisstream.io/v0/stream"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "snapshots"
FIELDS = [
    "snapshot_utc", "mmsi", "name", "lat", "lon", "speed_kn", "course",
    "nav_status", "zone", "waiting", "ship_type", "category", "length_m",
    "destination", "bound_for_hamburg", "last_seen_utc",
]


def subscription(api_key: str) -> dict:
    south, west, north, east = SUBSCRIPTION_BOX
    return {
        "APIKey": api_key,
        "BoundingBoxes": [[[south, west], [north, east]]],
        "FilterMessageTypes": ["PositionReport", "ShipStaticData"],
    }


def handle(message: dict, positions: dict, statics: dict) -> None:
    """Update the in-memory state with one AIS message."""
    meta = message.get("MetaData", {})
    mmsi = meta.get("MMSI")
    if mmsi is None:
        return
    kind = message.get("MessageType")
    body = message.get("Message", {}).get(kind, {})

    if kind == "PositionReport":
        positions[mmsi] = {
            "name": (meta.get("ShipName") or "").strip(),
            "lat": body.get("Latitude"),
            "lon": body.get("Longitude"),
            "speed_kn": body.get("Sog"),
            "course": body.get("Cog"),
            "nav_status_code": body.get("NavigationalStatus"),
            "last_seen_utc": meta.get("time_utc", ""),
        }
    elif kind == "ShipStaticData":
        dim = body.get("Dimension") or {}
        statics[mmsi] = {
            "ship_type": body.get("Type"),
            "length_m": (dim.get("A") or 0) + (dim.get("B") or 0) or None,
            "destination": (body.get("Destination") or "").strip(),
            "name": (body.get("Name") or "").strip(),
        }


def to_rows(snapshot_utc: str, positions: dict, statics: dict) -> list[dict]:
    rows = []
    for mmsi, p in positions.items():
        if p["lat"] is None or p["lon"] is None:
            continue
        s = statics.get(mmsi, {})
        zone = zone_of(p["lat"], p["lon"])
        rows.append({
            "snapshot_utc": snapshot_utc,
            "mmsi": mmsi,
            "name": p["name"] or s.get("name", ""),
            "lat": round(p["lat"], 5),
            "lon": round(p["lon"], 5),
            "speed_kn": p["speed_kn"],
            "course": p["course"],
            "nav_status": nav_status_name(p["nav_status_code"]),
            "zone": zone,
            "waiting": is_waiting(p["nav_status_code"], p["speed_kn"], zone),
            "ship_type": s.get("ship_type", ""),
            "category": ship_category(s.get("ship_type")),
            "length_m": s.get("length_m", ""),
            "destination": s.get("destination", ""),
            "bound_for_hamburg": bound_for_hamburg(s.get("destination", "")),
            "last_seen_utc": p["last_seen_utc"],
        })
    return rows


async def listen(api_key: str, seconds: int, attempts: int = 3) -> tuple[dict, dict]:
    """Connect (retrying if aisstream.io is slow to answer) and listen for `seconds`."""
    for attempt in range(1, attempts + 1):
        try:
            return await _listen_once(api_key, seconds)
        except (TimeoutError, OSError, websockets.exceptions.WebSocketException) as exc:
            if attempt == attempts:
                raise SystemExit(
                    f"Could not connect to aisstream.io after {attempts} attempts ({exc!r}). "
                    "The service may be down; try again later."
                ) from exc
            wait = 10 * attempt
            print(f"Connection attempt {attempt} failed ({exc!r}), retrying in {wait} s...")
            await asyncio.sleep(wait)


async def _listen_once(api_key: str, seconds: int) -> tuple[dict, dict]:
    positions, statics = {}, {}
    deadline = time.monotonic() + seconds
    async with websockets.connect(STREAM_URL, open_timeout=30, ping_interval=None) as ws:
        await ws.send(json.dumps(subscription(api_key)))  # must arrive within 3 s of connecting
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=remaining)
            except asyncio.TimeoutError:
                break
            message = json.loads(raw)
            if "error" in message:
                raise RuntimeError(f"aisstream.io error: {message['error']}")
            handle(message, positions, statics)
    return positions, statics


def save(rows: list[dict], snapshot_time: datetime) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{snapshot_time:%Y-%m-%d}.csv"
    new_file = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=240, help="how long to listen")
    args = parser.parse_args()

    api_key = os.environ.get("AISSTREAM_API_KEY")
    if not api_key:
        raise SystemExit("Set the AISSTREAM_API_KEY environment variable first.")

    snapshot_time = datetime.now(timezone.utc)
    positions, statics = asyncio.run(listen(api_key, args.seconds))
    rows = to_rows(snapshot_time.strftime("%Y-%m-%dT%H:%M:%SZ"), positions, statics)
    path = save(rows, snapshot_time)
    waiting = sum(r["waiting"] for r in rows)
    print(f"{len(rows)} vessels ({waiting} waiting) → {path.relative_to(OUT_DIR.parents[1])}")


if __name__ == "__main__":
    main()
