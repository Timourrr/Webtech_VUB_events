"""Routes to an event inside our own map, with free OpenStreetMap services (no API key):

- OSRM on routing.openstreetmap.de (FOSSGIS), the router openstreetmap.org itself uses:
  walking, cycling and driving routes with turn-by-turn steps.
  https://github.com/Project-OSRM/osrm-backend/blob/master/docs/http.md
- Nominatim: turns a typed address into coordinates. https://nominatim.org/release-docs/develop/api/Search/

Both are fair-use services: we cache results, send a User-Agent (events/http.py), and only
search addresses when the form is sent (Nominatim forbids search-as-you-type), max 1 per second.
"""
import hashlib
import logging
import math
import time
from urllib.error import HTTPError

from django.core.cache import cache

from .http import get_json

logger = logging.getLogger(__name__)

OSRM_URL = "https://routing.openstreetmap.de/{profile}/route/v1/driving/{start};{end}"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

MODES = {"foot": "routed-foot", "bike": "routed-bike", "car": "routed-car"}
MAX_DISTANCE_KM = 150          # a route to a VUB event starts in or around Brussels
ROUTE_CACHE_SECONDS = 60 * 60
GEOCODE_CACHE_SECONDS = 24 * 60 * 60
BRUSSELS_VIEWBOX = "4.24,50.92,4.50,50.76"  # prefer results in Brussels (not limited to it)

# Things that can go wrong when calling a service: no connection, timeout, HTTP error, bad JSON
FAILURES = (OSError, ValueError, KeyError, IndexError, TypeError)


# ---------- helpers ----------

def parse_point(text):
    """"50.8225,4.3955" → (50.8225, 4.3955), or None if it isn't a valid position."""
    try:
        lat, lng = (float(part) for part in str(text).split(","))
    except ValueError:
        return None
    if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


def distance_km(a, b):
    """Straight-line distance between two (lat, lng) points (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def _cache_key(prefix, *parts):
    return f"{prefix}:" + hashlib.md5(repr(parts).encode()).hexdigest()


# ---------- turn-by-turn instructions ----------

COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]
TURNS = {
    "left": "Turn left", "right": "Turn right",
    "sharp left": "Turn sharp left", "sharp right": "Turn sharp right",
    "slight left": "Bear left", "slight right": "Bear right",
    "straight": "Go straight", "uturn": "Make a U-turn",
}


def _side(modifier):
    return "left" if "left" in modifier else "right" if "right" in modifier else "straight"


def _road(step):
    """Street name of a step. Brussels streets are bilingual ("Boulevard de la Plaine - Pleinlaan"):
    keep the Dutch part, like the addresses on the site. Walking steps often have no name, because
    sidewalks are separate, unnamed paths in OpenStreetMap."""
    name = step.get("name") or ""
    parts = name.split(" - ")
    if len(parts) == 2:
        name = parts[1]
    return name or step.get("ref") or ""


def instruction(step, destination):
    """OSRM step → an English sentence ("Turn left onto Pleinlaan")."""
    maneuver = step["maneuver"]
    kind, modifier = maneuver.get("type", ""), maneuver.get("modifier", "")
    road = _road(step)
    onto = f" onto {road}" if road else ""

    if kind == "depart":
        heading = COMPASS[round(maneuver.get("bearing_after", 0) / 45) % 8]
        return f"Head {heading}" + (f" on {road}" if road else "")
    if kind == "arrive":
        return f"Arrive at {destination}"
    if kind in ("roundabout", "rotary"):
        exit_number = maneuver.get("exit")
        return f"At the roundabout, take exit {exit_number}{onto}" if exit_number else f"Enter the roundabout{onto}"
    if kind in ("exit roundabout", "exit rotary"):
        return f"Leave the roundabout{onto}"
    if kind == "roundabout turn":
        return f"At the roundabout, {TURNS.get(modifier, 'Go straight').lower()}{onto}"
    if modifier == "uturn":
        return f"Make a U-turn{onto}"
    if kind in ("continue", "new name") and modifier in ("straight", ""):
        return f"Continue on {road}" if road else "Continue straight"
    if kind == "fork":
        return f"Keep {_side(modifier)} at the fork{onto}"
    if kind == "merge":
        return f"Merge {_side(modifier)}{onto}"
    if kind == "on ramp":
        return f"Take the ramp{onto}"
    if kind == "off ramp":
        return f"Take the exit{onto}"
    if kind == "end of road":
        return f"At the end of the road, {TURNS.get(modifier, 'Turn ' + _side(modifier)).lower()}{onto}"
    # "turn", and "continue" / "new name" / "notification" with a direction
    return TURNS.get(modifier, "Continue") + onto


# ---------- routes ----------

def route(start, end, mode, destination="your destination"):
    """Route from start to end, both (lat, lng). Returns a dict with "status":
    ok (+ distance_m, duration_s, path, steps), no_route, or unavailable (service down)."""
    key = _cache_key("route", mode, round(start[0], 4), round(start[1], 4), end, destination)
    cached = cache.get(key)
    if cached:
        return cached

    url = OSRM_URL.format(
        profile=MODES[mode],
        start=f"{start[1]:.6f},{start[0]:.6f}",  # OSRM wants lng,lat
        end=f"{end[1]:.6f},{end[0]:.6f}",
    )
    try:
        data = get_json(url, {"overview": "full", "geometries": "geojson", "steps": "true"})
    except HTTPError as exc:
        if exc.code == 400:  # OSRM answers 400 when there's no route (e.g. a start point in the sea)
            return {"status": "no_route"}
        logger.warning("OSRM request failed: %s", exc)
        return {"status": "unavailable"}
    except FAILURES as exc:
        logger.warning("OSRM request failed: %s", exc)
        return {"status": "unavailable"}
    if data.get("code") != "Ok" or not data.get("routes"):
        return {"status": "no_route"}

    best = data["routes"][0]
    steps = [step for leg in best["legs"] for step in leg["steps"]]
    result = {
        "status": "ok",
        "mode": mode,
        "distance_m": round(best["distance"]),
        "duration_s": round(best["duration"]),
        "path": [[round(lat, 5), round(lng, 5)] for lng, lat in best["geometry"]["coordinates"]],
        "steps": [
            {
                "instruction": instruction(step, destination),
                "distance_m": round(step.get("distance", 0)),
                "location": [round(step["maneuver"]["location"][1], 5), round(step["maneuver"]["location"][0], 5)],
            }
            for step in steps
        ],
    }
    cache.set(key, result, ROUTE_CACHE_SECONDS)
    return result


# ---------- addresses ----------

def _nominatim_turn():
    """Nominatim allows max 1 request per second (for the whole site). Wait up to 2 s for a turn."""
    for _ in range(10):
        if cache.add("nominatim:busy", True, timeout=1):
            return True
        time.sleep(0.2)
    return False


def geocode(query):
    """A typed address → up to 5 places [{label, lat, lng}], or None if the service is down."""
    key = _cache_key("geocode", query.lower())
    cached = cache.get(key)
    if cached is not None:
        return cached
    if not _nominatim_turn():
        return None
    try:
        data = get_json(NOMINATIM_URL, {
            "q": query, "format": "jsonv2", "limit": 5, "countrycodes": "be",
            "viewbox": BRUSSELS_VIEWBOX, "accept-language": "nl,fr,en",
        })
        places = {}
        for item in data:
            # "Flageyplein, Flagey, Elsene, Brussel-Hoofdstad, …" → the first 3 parts are enough
            label = ", ".join(part.strip() for part in item["display_name"].split(",")[:3])
            places.setdefault(label, {"label": label, "lat": round(float(item["lat"]), 6), "lng": round(float(item["lon"]), 6)})
        places = list(places.values())  # same label twice (a square and a bus stop on it) → keep the first
    except FAILURES as exc:
        logger.warning("Nominatim request failed: %s", exc)
        return None
    cache.set(key, places, GEOCODE_CACHE_SECONDS)
    return places
