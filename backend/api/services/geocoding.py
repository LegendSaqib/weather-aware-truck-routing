"""Place search through Photon (OpenStreetMap data)."""

from django.conf import settings
from django.core.cache import cache

from .http import fetch_json

CACHE_SECONDS = 24 * 3600
# Contiguous North America, where a truck can actually drive.
SEARCH_BOX = "-170,14,-50,72"


def _label(properties: dict) -> str:
    street = " ".join(filter(None, (properties.get("housenumber"), properties.get("street"))))
    parts = [
        properties.get("name") or street,
        street if properties.get("name") else None,
        properties.get("city"),
        properties.get("state"),
        properties.get("countrycode"),
    ]
    return ", ".join(dict.fromkeys(part for part in parts if part))


def search_places(query: str, limit: int = 5) -> list[dict]:
    query = " ".join(query.split()).lower()
    key = f"places:{query.encode().hex()}"[:240]
    places = cache.get(key)
    if places is None:
        data = fetch_json(
            "Photon",
            "GET",
            f"{settings.PHOTON_URL}/api/",
            params={"q": query, "limit": limit * 2, "bbox": SEARCH_BOX, "lang": "en"},
            timeout=8,
        )
        # Photon ranks "Dallas Texas Temple" above Dallas for "dallas texas".
        features = sorted(
            data.get("features", []), key=lambda f: f["properties"].get("type") != "city"
        )
        found = {}
        for feature in features:
            lon, lat = feature["geometry"]["coordinates"]
            label = _label(feature["properties"])
            # The same city often appears as both a point and a boundary.
            found.setdefault(label, {"label": label, "lat": lat, "lon": lon})
        places = list(found.values())[:limit]
        cache.set(key, places, CACHE_SECONDS)
    return places
