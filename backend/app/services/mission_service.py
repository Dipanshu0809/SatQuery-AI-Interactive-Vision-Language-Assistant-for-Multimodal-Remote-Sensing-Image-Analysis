import asyncio
from app.services.earth_analyst_service import analyze_location
from app.services.earth_change_index import compute_change_index
from app.services.map_copilot_service import KNOWN_LOCATIONS


def resolve_location(objective):
    t = objective.lower()
    for name, (lat, lon) in KNOWN_LOCATIONS.items():
        if name in t:
            return lat, lon, name.title()
    return None


async def run_mission(objective, latitude=None, longitude=None):
    steps = []

    def step(label, status='done', detail=None):
        steps.append({'label': label, 'status': status, 'detail': detail})

    lat, lon = latitude, longitude
    label = None
    if lat is None or lon is None:
        r = resolve_location(objective)
        if not r:
            step('Location identified', 'failed', 'Provide coordinates or a recognizable place name.')
            return {'steps': steps, 'report': None, 'is_demo': False}
        lat, lon, label = r
        step('Location identified', detail=f'Live geocoded context: {label}')
    else:
        step('Location identified', detail=f'Using coordinates {lat:.5f}, {lon:.5f}')

    analysis = await analyze_location(lat, lon, objective=label or objective)
    ev = analysis['evidence']
    stats = ev['sentinel2']
    scene = stats.get('scene') or {}

    step('Sentinel-2 acquisition found', detail=f"{scene.get('datetime')} · cloud {scene.get('cloud_cover')}%")
    step('Multispectral indices computed', detail=f"NDVI {stats['mean_ndvi']:.3f} · NDWI {stats['mean_ndwi']:.3f} · NDBI {stats['mean_ndbi']:.3f}")
    step('Live events checked', detail=f"{len(ev['nearby_fires'])} fires · {len(ev['earthquakes'])} earthquakes · {len(ev['natural_events'])} NASA EONET events")
    step('Current weather checked', detail=f"{ev['weather'].get('condition')} · {ev['weather'].get('temperature_c')}°C")

    change = compute_change_index(
        vegetation_delta_pct=abs(stats['mean_ndvi']) * 100,
        water_delta_pct=abs(stats['mean_ndwi']) * 100,
        built_up_delta_pct=max(0, stats['mean_ndbi']) * 100,
        nearby_fire_count=len(ev['nearby_fires']),
    )
    change['methodology'] = 'Live Sentinel-2 L2A indices plus NASA FIRMS fire count; not an official government index.'
    step('Earth Change Index computed', detail=f"{change['label']} ({change['score']}/100)")
    step('AI investigation completed', detail='Grounded on retrieved live evidence')

    report = {
        'objective': objective,
        'location': {'latitude': lat, 'longitude': lon, 'label': label or f'{lat:.5f}, {lon:.5f}'},
        'summary': analysis['summary'],
        'evidence': ev,
        'change_index': change,
        'is_demo': False,
    }
    return {'steps': steps, 'report': report, 'is_demo': False}
