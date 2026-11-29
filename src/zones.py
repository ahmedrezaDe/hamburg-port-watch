"""Geographic zones along the Elbe, from the North Sea approach to the Port of Hamburg.

The boxes are deliberate approximations drawn on a map, not official port boundaries.
Each is (south, west, north, east) in decimal degrees.
"""

# Everything the collector subscribes to: Hamburg down the Elbe to the German Bight
SUBSCRIPTION_BOX = (53.40, 7.60, 54.30, 10.10)

ZONES = {
    "Port of Hamburg": (53.46, 9.70, 53.58, 10.08),
    "Lower Elbe": (53.52, 8.95, 53.95, 9.70),
    "German Bight approach": (53.80, 7.60, 54.30, 8.95),
}


def zone_of(lat: float, lon: float) -> str:
    for name, (south, west, north, east) in ZONES.items():
        if south <= lat <= north and west <= lon <= east:
            return name
    return "Other"
