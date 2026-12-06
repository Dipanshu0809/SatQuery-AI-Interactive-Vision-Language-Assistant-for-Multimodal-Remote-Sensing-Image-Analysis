"""Live public event feeds: USGS earthquakes and NASA EONET natural events."""
from datetime import datetime, timezone
import httpx
from app.services.cache import cache

USGS_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events/geojson"


async def _fetch_earthquakes() -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(USGS_URL)
        r.raise_for_status()
        data = r.json()
    events = []
    for f in data.get("features", []):
        p = f.get("properties", {})
        g = f.get("geometry", {})
        c = g.get("coordinates") or [None, None, None]
        if c[0] is None or c[1] is None:
            continue
        events.append({
            "id": f.get("id"),
            "type": "earthquake",
            "title": p.get("title"),
            "magnitude": p.get("mag"),
            "time": datetime.fromtimestamp(p["time"] / 1000, tz=timezone.utc).isoformat() if p.get("time") else None,
            "latitude": c[1],
            "longitude": c[0],
            "depth_km": c[2],
            "url": p.get("url"),
        })
    return {"events": events, "source": "USGS Earthquake Hazards Program", "fetched_at": datetime.now(timezone.utc).isoformat()}


async def get_earthquakes() -> dict:
    val, _, _ = await cache.get_or_fetch("usgs:earthquakes", 300, _fetch_earthquakes)
    return val


async def _fetch_natural_events(limit: int = 100) -> dict:
    params = {"status": "open", "limit": limit}
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(EONET_URL, params=params)
        r.raise_for_status()
        data = r.json()
    events = []
    for f in data.get("features", []):
        props = f.get("properties") or f
        geom = f.get("geometry") or {}
        g = geom[-1] if isinstance(geom, list) and geom else (geom if isinstance(geom, dict) else {})
        coords = g.get("coordinates")
        lat = lon = None
        if isinstance(coords, list) and len(coords) >= 2:
            if isinstance(coords[0], (int, float)):
                lon, lat = coords[0], coords[1]
            elif isinstance(coords[0], list) and coords[0] and isinstance(coords[0][0], (int, float)):
                lon, lat = coords[0][0], coords[0][1]
            elif isinstance(coords[0], list) and coords[0] and isinstance(coords[0][0], list) and len(coords[0][0]) >= 2:
                lon, lat = coords[0][0][0], coords[0][0][1]
        categories = props.get("categories") or []
        sources = props.get("sources") or []
        events.append({
            "id": props.get("id") or f.get("id"),
            "type": "natural_event",
            "title": props.get("title"),
            "category": categories[0].get("title") if categories else None,
            "latitude": lat,
            "longitude": lon,
            "time": props.get("date") or g.get("date"),
            "source": sources[0].get("url") if sources else None,
        })
    return {"events": events, "source": "NASA EONET", "fetched_at": datetime.now(timezone.utc).isoformat()}


async def get_natural_events(limit: int = 100) -> dict:
    val, _, _ = await cache.get_or_fetch(f"eonet:natural:{limit}", 300, lambda: _fetch_natural_events(limit))
    return val
