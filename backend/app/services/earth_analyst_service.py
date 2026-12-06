import asyncio, json, math
from app.services.firms_service import get_active_fires
from app.services.weather_service import get_weather
from app.services.cdse_service import raw_indices, SatelliteUnavailableError
from app.services.events_service import get_earthquakes, get_natural_events
from app.services.gemini_service import GeminiService

ANALYST_PROMPT="""You are SatQuery AI, a remote-sensing analyst. Summarize only the retrieved evidence below. Never invent measurements. Distinguish satellite acquisition time from current weather/event retrieval time. If evidence is missing, say so. Location: {location}. Evidence JSON: {evidence}. Return concise plain prose."""

def haversine_km(lat1,lon1,lat2,lon2):
    r=6371;p1,p2=math.radians(lat1),math.radians(lat2);dp=math.radians(lat2-lat1);dl=math.radians(lon2-lon1);a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2;return 2*r*math.asin(math.sqrt(a))

async def gather_evidence(lat,lon,radius_km=150):
    fires, weather, (sat_stats, sat_scene), quakes, natural = await asyncio.gather(
        get_active_fires(days=1),
        get_weather(lat, lon),
        asyncio.to_thread(raw_indices, lat, lon, days_back=30),
        get_earthquakes(),
        get_natural_events(),
    )
    nearby_fires=[f for f in fires["fires"] if haversine_km(lat,lon,f["latitude"],f["longitude"])<=radius_km]
    nearby_quakes=[e for e in quakes["events"] if e["latitude"] is not None and haversine_km(lat,lon,e["latitude"],e["longitude"])<=radius_km]
    nearby_events=[e for e in natural["events"] if e["latitude"] is not None and haversine_km(lat,lon,e["latitude"],e["longitude"])<=radius_km]
    return {"location":{"latitude":lat,"longitude":lon},"sentinel2":{**sat_stats,"scene":sat_scene},"nearby_fires":nearby_fires,"fire_source":fires["source"],"weather":weather["weather"],"weather_source":weather["source"],"earthquakes":nearby_quakes,"natural_events":nearby_events,"event_sources":[quakes["source"],natural["source"]]}

async def analyze_location(lat,lon,objective=None):
    evidence=await gather_evidence(lat,lon)
    prompt=ANALYST_PROMPT.format(location=objective or f"{lat:.4f}, {lon:.4f}",evidence=json.dumps(evidence)[:30000])
    summary=await asyncio.to_thread(GeminiService().generate_text,[prompt])
    return {"summary":summary,"evidence":evidence,"is_demo":False}
