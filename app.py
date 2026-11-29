"""Hamburg Port Watch: who is waiting to get into the Port of Hamburg?"""

import os
from datetime import timedelta
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

from src.zones import ZONES

DATA_DIR = Path(os.environ.get("PORT_WATCH_DATA", Path(__file__).parent / "data" / "snapshots"))
REPO_URL = "https://github.com/ahmedrezaDe/hamburg-port-watch"
DAYS_SHOWN = 7
MAX_GAP = timedelta(minutes=90)  # snapshots further apart than this break a waiting streak

STATE_COLOURS = {
    "Waiting": [220, 60, 60],
    "Under way": [40, 120, 220],
    "At berth / in port": [140, 140, 140],
}

st.set_page_config(page_title="Hamburg Port Watch", page_icon="⚓", layout="wide")


@st.cache_data(ttl=600)
def load_snapshots() -> pd.DataFrame:
    files = sorted(DATA_DIR.glob("*.csv"))[-DAYS_SHOWN:]
    if not files:
        return pd.DataFrame()
    df = pd.concat((pd.read_csv(f) for f in files), ignore_index=True)
    df["snapshot_utc"] = pd.to_datetime(df["snapshot_utc"], utc=True)
    df["waiting"] = df["waiting"].astype(str).str.lower().eq("true")
    df["bound_for_hamburg"] = df["bound_for_hamburg"].astype(str).str.lower().eq("true")
    return df


def state(row) -> str:
    if row["waiting"]:
        return "Waiting"
    if row["zone"] == "Port of Hamburg" and (row["speed_kn"] or 0) < 0.5:
        return "At berth / in port"
    return "Under way"


def waiting_since(history: pd.DataFrame, mmsi: int, latest: pd.Timestamp) -> pd.Timestamp:
    """Start of the vessel's current, unbroken waiting streak (a lower bound)."""
    rows = history[history["mmsi"] == mmsi].sort_values("snapshot_utc", ascending=False)
    start, previous = latest, latest
    for _, r in rows.iterrows():
        if not r["waiting"] or previous - r["snapshot_utc"] > MAX_GAP:
            break
        start = previous = r["snapshot_utc"]
    return start


def fmt_hours(td: pd.Timedelta) -> str:
    hours = td.total_seconds() / 3600
    return "< 0.5 h" if hours < 0.5 else f"{hours:.1f} h"


data = load_snapshots()

st.title("⚓ Hamburg Port Watch")
st.markdown(
    "Who is waiting to get into the Port of Hamburg? Live AIS ship positions from the German Bight "
    f"to the port, collected every 30 minutes. [Code on GitHub]({REPO_URL})"
)

if data.empty:
    st.info("No snapshots collected yet. The first data arrives after the collector has run.")
    st.stop()

latest_time = data["snapshot_utc"].max()
now = data[data["snapshot_utc"] == latest_time].copy()
now["state"] = now.apply(state, axis=1)
st.caption(f"Latest snapshot: {latest_time:%d %b %Y, %H:%M} UTC · "
           f"{data['snapshot_utc'].nunique()} snapshots over the last {DAYS_SHOWN} days")

waiting_now = now[now["state"] == "Waiting"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Vessels tracked", len(now))
c2.metric("Waiting", len(waiting_now))
c3.metric("Waiting, bound for Hamburg", int(waiting_now["bound_for_hamburg"].sum()))
c4.metric("Under way on the Elbe", int(((now["state"] == "Under way") & (now["zone"] == "Lower Elbe")).sum()))

map_tab, trend_tab, about_tab = st.tabs(["Live map", "Waiting over time", "About"])

with map_tab:
    now["colour"] = now["state"].map(STATE_COLOURS)
    now["label"] = now["name"].fillna("").replace("", "unknown name")
    zones = pd.DataFrame([
        {"zone": name, "polygon": [[w, s], [e, s], [e, n], [w, n]]}
        for name, (s, w, n, e) in ZONES.items()
    ])
    layers = [
        pdk.Layer("PolygonLayer", zones, get_polygon="polygon", get_fill_color=[0, 0, 0, 12],
                  get_line_color=[90, 90, 90, 120], line_width_min_pixels=1, pickable=False),
        pdk.Layer("ScatterplotLayer", now, get_position=["lon", "lat"], get_fill_color="colour",
                  get_radius=250, radius_min_pixels=3, radius_max_pixels=12, pickable=True),
    ]
    tooltip = {"text": "{label}\n{category} · {state}\n{speed_kn} kn · {nav_status}\nDestination: {destination}"}
    view = pdk.ViewState(latitude=53.75, longitude=9.0, zoom=8)
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, tooltip=tooltip, map_style=None))
    st.caption("🔴 waiting · 🔵 under way · ⚪ at berth or stationary in port. Grey boxes are the zones used for "
               "the statistics. Hover over a ship for details.")

    st.subheader("Waiting right now")
    if waiting_now.empty:
        st.write("No vessels waiting in this snapshot.")
    else:
        table = waiting_now.copy()
        table["destination"] = table["destination"].fillna("")
        durations = [latest_time - waiting_since(data, m, latest_time) for m in table["mmsi"]]
        table["_hours"] = [d.total_seconds() for d in durations]
        table["Waiting for at least"] = [fmt_hours(d) for d in durations]
        table = table.sort_values("_hours", ascending=False)
        table = table.rename(columns={"name": "Vessel", "category": "Type", "zone": "Zone",
                                      "destination": "Destination", "length_m": "Length (m)",
                                      "bound_for_hamburg": "Bound for Hamburg"})
        st.dataframe(table[["Vessel", "Type", "Length (m)", "Zone", "Destination", "Bound for Hamburg",
                            "Waiting for at least"]],
                     hide_index=True, width="stretch")

with trend_tab:
    trend = (data.assign(hamburg=data["waiting"] & data["bound_for_hamburg"])
             .groupby("snapshot_utc")
             .agg(**{"All waiting vessels": ("waiting", "sum"), "Bound for Hamburg": ("hamburg", "sum")}))
    st.subheader("Vessels waiting per snapshot")
    st.line_chart(trend, height=320)
    st.subheader("Who waits? Waiting vessels by type (latest snapshot)")
    if not waiting_now.empty:
        st.bar_chart(waiting_now["category"].value_counts(), horizontal=True)

with about_tab:
    st.markdown(f"""
**Why.** Ships bound for Hamburg sometimes wait at anchor in the German Bight or on the Elbe before a berth
or the tide allows them in. Waiting costs time, fuel and emissions. This project makes that waiting visible.

**Data.** Live AIS (Automatic Identification System) messages from [aisstream.io](https://aisstream.io), which
relays positions received by a community network of AIS stations. A GitHub Actions job listens for 4 minutes
every 30 minutes and stores the latest position of every vessel in the area.

**Definitions.**
- *Waiting*: the ship reports "at anchor", or is stationary (under 0.5 knots) outside the port and not moored.
- *Bound for Hamburg*: the crew-entered AIS destination mentions Hamburg (e.g. `DEHAM`). This field is free text
  and often missing, so the number is a lower bound.
- *Waiting for at least*: how long the ship has been waiting in consecutive snapshots. It may have waited longer
  before the data starts.

**Limitations.** Coverage depends on community receivers, so some ships may be missing. Zone boxes are
approximations, and the German Bight anchorages also serve Bremerhaven and Wilhelmshaven, which is why the
destination split matters.

Built by Ahmed Reza, Engineering Science student at TU Hamburg. [Code on GitHub]({REPO_URL})
""")
