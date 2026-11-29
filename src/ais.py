"""Helpers for decoding AIS fields into readable values."""

# ITU-R M.1371 navigational status codes (the ones that matter here)
NAV_STATUS = {
    0: "Under way (engine)",
    1: "At anchor",
    2: "Not under command",
    3: "Restricted manoeuvrability",
    5: "Moored",
    7: "Engaged in fishing",
    8: "Under way (sailing)",
    15: "Not defined",
}


def nav_status_name(code) -> str:
    try:
        return NAV_STATUS.get(int(code), "Other")
    except (TypeError, ValueError):
        return "Unknown"


def ship_category(type_code) -> str:
    """Group the AIS ship-type code (0-99) into broad categories."""
    try:
        t = int(type_code)
    except (TypeError, ValueError):
        return "Unknown"
    if 70 <= t <= 79:
        return "Cargo"
    if 80 <= t <= 89:
        return "Tanker"
    if 60 <= t <= 69:
        return "Passenger"
    if t in (31, 32, 52):
        return "Tug"
    if t in (50, 51, 53, 54, 55, 58):
        return "Service (pilot, SAR, port tender...)"
    if t == 30:
        return "Fishing"
    if t in (36, 37):
        return "Sailing / pleasure"
    if t == 0:
        return "Unknown"
    return "Other"


def is_waiting(nav_status, speed_knots, zone: str) -> bool:
    """A ship counts as waiting if it reports being at anchor, or sits still outside the port.

    Moored ships are at a berth, not waiting. Inside the port, stationary ships are
    usually berthed even if their crew never updated the AIS status, so only
    'At anchor' counts there.
    """
    status = nav_status_name(nav_status)
    if status == "At anchor":
        return True
    if status == "Moored" or zone in ("Port of Hamburg", "Other"):
        return False
    return speed_knots is not None and speed_knots < 0.5


def bound_for_hamburg(destination: str) -> bool:
    """Crew-entered AIS destinations are free text, e.g. 'DEHAM', 'HAMBURG', 'DE HAM'."""
    d = (destination or "").upper().replace(" ", "")
    return "HAMBURG" in d or "DEHAM" in d or d == "HAM"
