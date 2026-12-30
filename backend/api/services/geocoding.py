"""Place search through Photon, with Open-Meteo's city search as a backup.

Photon knows street addresses, so it always comes first. Open-Meteo knows only
towns, landmarks and postcodes, but it keeps the app usable while Photon is down.
"""

from django.conf import settings
from django.core.cache import cache

from .http import ProviderError, fetch_json

CACHE_SECONDS = 24 * 3600
# While Photon is down, use the backup at once instead of waiting on every search.
OUTAGE_SECONDS = 60
OUTAGE_KEY = "photon-outage"
TIMEOUT_SECONDS = 4  # someone is waiting at the keyboard

# Contiguous North America, where a truck can actually drive.
WEST, SOUTH, EAST, NORTH = -170, 14, -50, 72


def search_places(query: str, limit: int = 5) -> list[dict]:
    query = " ".join(query.split()).lower()
    key = f"places:{query.encode().hex()}"[:240]
    places = cache.get(key)
    if places is None:
        places, seconds = _search(query, limit)
        cache.set(key, places, seconds)
    return places


def _search(query: str, limit: int) -> tuple[list[dict], int]:
    """The places found, and how long they may be cached."""
    outage = cache.get(OUTAGE_KEY)
    if outage is None:
        try:
            return _search_photon(query, limit), CACHE_SECONDS
        except ProviderError as error:
            outage = error.detail
            cache.set(OUTAGE_KEY, outage, OUTAGE_SECONDS)
    places = _search_open_meteo(query, limit)
    if not places:
        # The backup has no street addresses, so this does not mean "no such place".
        raise ProviderError("Photon", outage)
    return places, OUTAGE_SECONDS


def _search_photon(query: str, limit: int) -> list[dict]:
    data = fetch_json(
        "Photon",
        "GET",
        f"{settings.PHOTON_URL}/api/",
        params={
            "q": query,
            "limit": limit * 2,
            "bbox": f"{WEST},{SOUTH},{EAST},{NORTH}",
            "lang": "en",
        },
        timeout=TIMEOUT_SECONDS,
        retry=False,
    )
    # Photon ranks "Dallas Texas Temple" above Dallas for "dallas texas".
    features = sorted(data.get("features", []), key=lambda f: f["properties"].get("type") != "city")
    places = []
    for feature in features:
        lon, lat = feature["geometry"]["coordinates"]
        places.append({"label": _label(feature["properties"]), "lat": lat, "lon": lon})
    return _distinct(places, limit)


def _search_open_meteo(query: str, limit: int) -> list[dict]:
    for spelling in _spellings(query):
        data = fetch_json(
            "Open-Meteo",
            "GET",
            f"{settings.OPEN_METEO_GEOCODING_URL}/v1/search",
            params={"name": spelling, "count": 20, "language": "en"},
            timeout=TIMEOUT_SECONDS,
            retry=False,
        )
        nearby = [
            result
            for result in data.get("results", [])
            if SOUTH <= result["latitude"] <= NORTH and WEST <= result["longitude"] <= EAST
        ]
        # Feature codes that start with PPL are populated places.
        nearby.sort(key=lambda result: not result.get("feature_code", "").startswith("PPL"))
        if nearby:
            return _distinct(
                [
                    {
                        "label": _join(r["name"], r.get("admin1"), r.get("country_code")),
                        "lat": r["latitude"],
                        "lon": r["longitude"],
                    }
                    for r in nearby
                ],
                limit,
            )
    return []


def _spellings(query: str) -> list[str]:
    """Open-Meteo needs a comma before the state: "dallas texas" finds nothing."""
    words = query.split()
    if "," in query:
        return [query]
    splits = [f"{' '.join(words[:-n])}, {' '.join(words[-n:])}" for n in (1, 2) if len(words) > n]
    return [query, *splits]


def _label(properties: dict) -> str:
    street = " ".join(filter(None, (properties.get("housenumber"), properties.get("street"))))
    return _join(
        properties.get("name") or street,
        street if properties.get("name") else None,
        properties.get("city"),
        properties.get("state"),
        properties.get("countrycode"),
    )


def _join(*parts: str | None) -> str:
    return ", ".join(dict.fromkeys(part for part in parts if part))


def _distinct(places: list[dict], limit: int) -> list[dict]:
    """The same city often appears as both a point and a boundary."""
    found = {}
    for place in places:
        found.setdefault(place["label"], place)
    return list(found.values())[:limit]
