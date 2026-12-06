import { useEffect, useMemo, useRef, useState } from 'react';
import { Flame, CloudSun, Satellite as SatelliteIcon, Loader2, RefreshCw } from 'lucide-react';
import { MapContainer, TileLayer, WMSTileLayer, CircleMarker, Popup, useMapEvents } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatCard } from '@/components/ui/StatCard';
import { api, ApiError } from '@/services/api';
import type { FireDetection, WeatherData } from '@/types';
import { PALETTE, PAGE_ACCENT } from '@/lib/theme-colors';

const CAPITALS: { name: string; lat: number; lon: number }[] = [
  { name: 'New Delhi', lat: 28.6139, lon: 77.209 },
  { name: 'Washington D.C.', lat: 38.9072, lon: -77.0369 },
  { name: 'Ottawa', lat: 45.4215, lon: -75.6972 },
  { name: 'Brasília', lat: -15.7975, lon: -47.8919 },
  { name: 'London', lat: 51.5074, lon: -0.1278 },
  { name: 'Paris', lat: 48.8566, lon: 2.3522 },
  { name: 'Berlin', lat: 52.52, lon: 13.405 },
  { name: 'Madrid', lat: 40.4168, lon: -3.7038 },
  { name: 'Rome', lat: 41.9028, lon: 12.4964 },
  { name: 'Moscow', lat: 55.7558, lon: 37.6173 },
  { name: 'Cairo', lat: 30.0444, lon: 31.2357 },
  { name: 'Nairobi', lat: -1.2921, lon: 36.8219 },
  { name: 'Pretoria', lat: -25.7479, lon: 28.2293 },
  { name: 'Riyadh', lat: 24.7136, lon: 46.6753 },
  { name: 'Abu Dhabi', lat: 24.4539, lon: 54.3773 },
  { name: 'Beijing', lat: 39.9042, lon: 116.4074 },
  { name: 'Tokyo', lat: 35.6762, lon: 139.6503 },
  { name: 'Seoul', lat: 37.5665, lon: 126.978 },
  { name: 'Bangkok', lat: 13.7563, lon: 100.5018 },
  { name: 'Jakarta', lat: -6.2088, lon: 106.8456 },
  { name: 'Canberra', lat: -35.2809, lon: 149.13 },
];

function ZoomWeatherWatcher({ onSelectCity }: { onSelectCity: (city: { name: string; lat: number; lon: number }) => void }) {
  const map = useMapEvents({
    moveend: () => {
      if (map.getZoom() < 4) return;
      const center = map.getCenter();
      let best = CAPITALS[0];
      let bestDist = Infinity;
      for (const c of CAPITALS) {
        const d = (c.lat - center.lat) ** 2 + (c.lon - center.lng) ** 2;
        if (d < bestDist) {
          bestDist = d;
          best = c;
        }
      }
      if (bestDist < 400) {
        onSelectCity(best);
      }
    },
  });
  return null;
}

export default function LiveEarth() {
  const [fires, setFires] = useState<FireDetection[] | null>(null);
  const [firesSource, setFiresSource] = useState('');
  const [weather, setWeather] = useState<WeatherData | null>(null);
  const [weatherCity, setWeatherCity] = useState('New Delhi');
  const lastCityRef = useRef('New Delhi');

  const [weatherSource, setWeatherSource] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fetchedAt, setFetchedAt] = useState<string | null>(null);

  const visibleFires = useMemo(() => {
    if (!fires) return [];
    const rank = (c?: string | null) => (c === 'h' ? 0 : c === 'n' ? 1 : 2);
    return [...fires].sort((a, b) => rank(a.confidence) - rank(b.confidence)).slice(0, 1500);
  }, [fires]);

  const handleSelectCity = async (city: { name: string; lat: number; lon: number }) => {
    if (lastCityRef.current === city.name) return;
    lastCityRef.current = city.name;
    try {
      const res = await api.liveWeather(city.lat, city.lon);
      setWeather(res.weather);
      setWeatherSource(res.source);
      setWeatherCity(city.name);
    } catch {
      // Silently keep existing weather if zoom lookup fails.
    }
  };

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [fireRes, weatherRes] = await Promise.all([
        api.liveFires(1),
        api.liveWeather(28.6139, 77.209), // default reference point: New Delhi
      ]);
      setFires(fireRes.fires);
      setFiresSource(fireRes.source);
      setFetchedAt(fireRes.fetched_at);
      setWeather(weatherRes.weather);
      setWeatherSource(weatherRes.source);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not load Live Earth data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div>
      <PageHeader
        title="Live Earth"
        subtitle="Near-real-time Earth observation signals."
        action={
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg border px-3 py-2 text-xs disabled:opacity-50"
            style={{ borderColor: 'var(--border)', color: 'var(--text-muted)' }}
          >
            {loading ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />}
            Refresh Data
          </button>
        }
      />

      <div className="space-y-6 p-6">
        {error && (
          <div className="rounded-lg border p-3 text-sm" style={{ borderColor: 'var(--color-alert)', color: 'var(--color-alert)' }}>
            {error}
          </div>
        )}

        {false && (
          <div className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs" style={{ borderColor: PAGE_ACCENT.liveearth, color: PAGE_ACCENT.liveearth }}>
            Live sources only
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-3">
          <StatCard label="Active Fires (24h)" value={fires ? String(fires.length) : '—'} icon={Flame} accent={PAGE_ACCENT.liveearth} />
          <StatCard label={`Weather · ${weatherCity}`} value={weather ? `${weather.temperature_c ?? '—'}°C` : '—'} icon={CloudSun} accent={PAGE_ACCENT.water} />
          <StatCard label="Imagery Status" value="NASA GIBS live layer" icon={SatelliteIcon} accent={PALETTE.orbit} />
        </div>

        <p className="text-xs" style={{ color: 'var(--text-faint)' }}>
          Fires: {firesSource} {fetchedAt && `· fetched ${new Date(fetchedAt).toLocaleTimeString()}`} · Weather: {weatherSource} · Showing top {visibleFires.length} priority hotspots
        </p>

        <div className="overflow-hidden rounded-xl border" style={{ borderColor: 'var(--border)' }}>
          <MapContainer center={[20, 10]} zoom={2} style={{ height: 420, width: '100%' }} scrollWheelZoom={false}>
            <ZoomWeatherWatcher onSelectCity={handleSelectCity} />
            <TileLayer attribution='&copy; OpenStreetMap contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            <WMSTileLayer url="https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi" layers="VIIRS_SNPP_CorrectedReflectance_TrueColor" format="image/png" transparent opacity={0.55} />
            {visibleFires.map((f, i) => (
              <CircleMarker
                key={i}
                center={[f.latitude, f.longitude]}
                radius={4}
                pathOptions={{ color: '#ffd166', weight: 1, fillColor: '#ff5a1f', fillOpacity: 0.85 }}
              >
                <Popup>
                  <div style={{ fontSize: 12 }}>
                    <strong>Active fire detection</strong>
                    <br />
                    {f.latitude.toFixed(3)}, {f.longitude.toFixed(3)}
                    <br />
                    Confidence: {f.confidence ?? 'n/a'}
                    <br />
                    Source: {f.satellite ?? 'n/a'}
                    <br />
                    Detected: {f.acq_time ?? 'n/a'}
                  </div>
                </Popup>
              </CircleMarker>
            ))}
          </MapContainer>
        </div>
      </div>
    </div>
  );
}
