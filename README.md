# ⚓ Hamburg Port Watch

**Who is waiting to get into the Port of Hamburg?**

Ships bound for Hamburg sometimes wait at anchor in the German Bight or on the Elbe until a berth or the tide lets them in. Waiting costs time, fuel and emissions, but it's invisible to most people. This project tracks live ship positions from the North Sea approach to the port and makes the waiting visible: who is waiting, where, for how long, and how that changes over the day.

> 🚧 Work in progress: the data collection is running and the history grows every 30 minutes.

## How it works
```
aisstream.io (live AIS feed)
      │  WebSocket, 4 minutes every 30 minutes
      ▼
GitHub Actions ──► src/collect.py ──► data/snapshots/<date>.csv (committed to this repo)
                                              │
                                              ▼
                                   Streamlit dashboard (app.py)
```
- **Collector** (`src/collect.py`): subscribes to AIS messages inside a box from the German Bight to Hamburg, keeps the latest position and static data (type, size, destination) of every vessel, and appends one row per vessel to a daily CSV.
- **Scheduler** (`.github/workflows/collect.yml`): runs the collector every 30 minutes on GitHub Actions and commits the new snapshot, so no server is needed.
- **Dashboard** (`app.py`): live map, current waiting list with waiting duration, and the waiting count over time.

## Definitions
| Term | Meaning |
|---|---|
| Waiting | The vessel reports *at anchor*, or is stationary (< 0.5 kn) outside the port and not moored |
| Bound for Hamburg | The crew-entered AIS destination mentions Hamburg (`DEHAM`, `HAMBURG`, ...). Free text and often empty, so a lower bound |
| Waiting for at least | Length of the vessel's unbroken waiting streak across consecutive snapshots |

Zones (`src/zones.py`) are approximate boxes: Port of Hamburg, Lower Elbe, and the German Bight approach. The German Bight anchorages also serve Bremerhaven and Wilhelmshaven, which is why the destination split matters.

## Limitations
- aisstream.io relies on community receivers, so coverage can have gaps.
- A 4-minute listening window can miss vessels that transmit rarely (moored or anchored ships report less often).
- Scheduled GitHub Actions runs can be delayed at busy times.

## Run it yourself
```bash
git clone https://github.com/ahmedrezaDe/hamburg-port-watch.git
cd hamburg-port-watch
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export AISSTREAM_API_KEY=your_key      # free key from aisstream.io
python -m src.collect --seconds 120    # collect one snapshot
streamlit run app.py
```

## Project structure
```
hamburg-port-watch/
├── .github/workflows/collect.yml   # scheduled data collection
├── app.py                          # Streamlit dashboard
├── data/snapshots/                 # collected snapshots, one CSV per day
├── src/
│   ├── collect.py                  # AIS stream → snapshot CSV
│   ├── ais.py                      # decoding AIS status and ship-type codes
│   └── zones.py                    # geographic zones along the Elbe
└── requirements.txt
```

## Author
Ahmed Reza, Engineering Science student at TU Hamburg · Data: [aisstream.io](https://aisstream.io)
