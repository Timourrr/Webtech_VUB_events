"""Weather forecasts for events, from the Open-Meteo REST API (free, no API key).

https://open-meteo.com/en/docs
Forecasts are cached per location so we don't call the API on every page view.
"""
import json
import logging
import ssl
import sys
from datetime import timedelta
from functools import cache as cached_once
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)

API_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 16
HOURLY = "temperature_2m,precipitation_probability,weather_code"
RAIN_WARNING_PERCENT = 50

# WMO weather codes → (emoji, label). https://open-meteo.com/en/docs#weathervariables
WEATHER_CODES = {
    0: ("☀️", "Clear sky"), 1: ("🌤️", "Mainly clear"), 2: ("⛅", "Partly cloudy"), 3: ("☁️", "Overcast"),
    45: ("🌫️", "Fog"), 48: ("🌫️", "Freezing fog"),
    51: ("🌦️", "Light drizzle"), 53: ("🌦️", "Drizzle"), 55: ("🌧️", "Heavy drizzle"),
    56: ("🌧️", "Freezing drizzle"), 57: ("🌧️", "Freezing drizzle"),
    61: ("🌦️", "Light rain"), 63: ("🌧️", "Rain"), 65: ("🌧️", "Heavy rain"),
    66: ("🌧️", "Freezing rain"), 67: ("🌧️", "Freezing rain"),
    71: ("🌨️", "Light snow"), 73: ("🌨️", "Snow"), 75: ("❄️", "Heavy snow"), 77: ("🌨️", "Snow grains"),
    80: ("🌦️", "Rain showers"), 81: ("🌧️", "Rain showers"), 82: ("⛈️", "Violent showers"),
    85: ("🌨️", "Snow showers"), 86: ("🌨️", "Snow showers"),
    95: ("⛈️", "Thunderstorm"), 96: ("⛈️", "Thunderstorm with hail"), 99: ("⛈️", "Thunderstorm with hail"),
}


def _point(event):
    """Round to ~1 km so nearby events share one cached forecast."""
    return round(float(event.latitude), 2), round(float(event.longitude), 2)


def _cache_key(point):
    return f"weather:{point[0]}:{point[1]}"


@cached_once
def _ssl_context():
    """TLS settings for the API call.

    On Windows, Python also trusts the "Intermediate Certification Authorities" store.
    Some PCs still keep an old, expired copy of "ISRG Root X2" there, and Python then
    rejects Open-Meteo's (valid) Let's Encrypt certificate as expired. So on Windows we
    trust only the real root certificates; the server sends the intermediates itself.
    Certificates are still fully checked (expiry, hostname, chain).
    """
    if sys.platform != "win32":
        return ssl.create_default_context()
    server_auth = ssl.Purpose.SERVER_AUTH.oid
    roots = [
        ssl.DER_cert_to_PEM_cert(der)
        for der, encoding, trust in ssl.enum_certificates("ROOT")
        if encoding == "x509_asn" and (trust is True or server_auth in trust)
    ]
    return ssl.create_default_context(cadata="".join(roots))


def _fetch(points):
    """One API call for several locations. Returns {point: hourly-dict}."""
    params = urlencode({
        "latitude": ",".join(str(p[0]) for p in points),
        "longitude": ",".join(str(p[1]) for p in points),
        "hourly": HOURLY,
        "timezone": settings.TIME_ZONE,
        "forecast_days": FORECAST_DAYS,
    })
    request = Request(f"{API_URL}?{params}", headers={"User-Agent": "VUB-Events student project"})
    with urlopen(request, timeout=6, context=_ssl_context()) as response:
        data = json.load(response)
    if isinstance(data, dict):  # a single location is returned as an object, several as a list
        data = [data]
    return {point: item["hourly"] for point, item in zip(points, data)}


def _hourly_for(points):
    found, missing = {}, []
    for point in set(points):
        cached = cache.get(_cache_key(point))
        if cached is None:
            missing.append(point)
        else:
            found[point] = cached
    if missing:
        try:
            fetched = _fetch(missing)
        except (URLError, TimeoutError, ValueError, KeyError) as exc:
            logger.warning("Open-Meteo request failed: %s", exc)
            fetched = {}
        for point, hourly in fetched.items():
            cache.set(_cache_key(point), hourly, settings.WEATHER_CACHE_SECONDS)
        found.update(fetched)
    return found


def forecasts(events):
    """Return {event_id: forecast-dict} for the given events."""
    now = timezone.now()
    horizon = now + timedelta(days=FORECAST_DAYS - 1)
    result, needed = {}, []

    for event in events:
        if (event.ends_at or event.starts_at) < now:
            result[event.pk] = {"status": "past"}
        elif event.starts_at > horizon:
            available = timezone.localdate(event.starts_at) - timedelta(days=FORECAST_DAYS - 1)
            result[event.pk] = {"status": "too_far", "available_from": available.isoformat()}
        else:
            needed.append(event)

    hourly_by_point = _hourly_for([_point(e) for e in needed]) if needed else {}

    for event in needed:
        hourly = hourly_by_point.get(_point(event))
        if not hourly:
            result[event.pk] = {"status": "unavailable"}
            continue
        start = max(event.starts_at, now)
        slot = timezone.localtime(start).strftime("%Y-%m-%dT%H:00")
        try:
            i = hourly["time"].index(slot)
        except ValueError:
            result[event.pk] = {"status": "unavailable"}
            continue

        code = hourly["weather_code"][i]
        rain = hourly["precipitation_probability"][i] or 0
        temp = hourly["temperature_2m"][i]
        icon, label = WEATHER_CODES.get(code, ("🌡️", "Unknown"))
        good = rain < 30 and code is not None and code < 50
        result[event.pk] = {
            "status": "ok",
            "time": slot,
            "temperature": round(temp) if temp is not None else None,
            "rain_probability": rain,
            "code": code,
            "icon": icon,
            "label": label,
            "good": good,
            "warning": event.is_outdoor and rain >= RAIN_WARNING_PERCENT,
        }
    return result
