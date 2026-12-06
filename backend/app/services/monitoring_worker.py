import asyncio, logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.database.db import SessionLocal
from app.models.records import MonitoringTarget
from app.services.firms_service import get_active_fires
from app.services.cdse_service import raw_indices
from app.services.earth_analyst_service import haversine_km

logger=logging.getLogger('satquery.monitoring')

async def _refresh_target(t: MonitoringTarget):
    details = []
    alert = False
    if t.watch_fire:
        try:
            fires = await get_active_fires(1)
            nearby = [
                f for f in fires['fires']
                if haversine_km(t.latitude, t.longitude, f['latitude'], f['longitude']) <= t.radius_km
            ]
            if nearby:
                alert = True
                details.append({'type': 'fire', 'count': len(nearby), 'source': fires['source'], 'detections': nearby[:20]})
            else:
                details.append({'type': 'fire', 'count': 0, 'source': fires['source']})
        except Exception as exc:
            logger.warning('Fire check failed for target %s: %s', t.id, exc)
            details.append({'type': 'fire', 'error': str(exc)})

    if t.watch_vegetation_change or t.watch_water_change or t.watch_urban_expansion:
        try:
            stats, scene = await asyncio.to_thread(raw_indices, t.latitude, t.longitude, days_back=30)
            details.append({'type': 'sentinel2', 'scene': scene, 'indices': stats})
            if t.watch_vegetation_change and stats['mean_ndvi'] < 0.2:
                alert = True
            if t.watch_water_change and stats['mean_ndwi'] > 0.2:
                alert = True
            if t.watch_urban_expansion and stats['mean_ndbi'] > 0.1:
                alert = True
        except Exception as exc:
            logger.warning('Sentinel-2 check failed for target %s: %s', t.id, exc)
            details.append({'type': 'sentinel2', 'error': str(exc)})

    t.last_checked_at = datetime.now(timezone.utc)
    t.last_status = 'alert' if alert else 'clear'
    t.last_detail = details


async def refresh_all_targets(target_id: str | None = None):
    db = SessionLocal()
    try:
        query = db.query(MonitoringTarget)
        if target_id is not None:
            query = query.filter(MonitoringTarget.id == target_id)
        targets = query.all()
        for t in targets:
            await _refresh_target(t)
        db.commit()
    except Exception:
        logger.exception('Live monitoring refresh failed')
        db.rollback()
    finally:
        db.close()

async def monitoring_loop(interval_seconds=900):
    while True:
        try: await refresh_all_targets()
        except Exception: logger.exception('Monitoring loop iteration failed')
        await asyncio.sleep(interval_seconds)
