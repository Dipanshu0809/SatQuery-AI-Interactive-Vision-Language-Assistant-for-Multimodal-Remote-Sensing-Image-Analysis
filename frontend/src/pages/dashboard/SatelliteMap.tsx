import { useState } from 'react';
import { MapContainer, TileLayer, Marker, useMapEvents, WMSTileLayer } from 'react-leaflet';
import L from 'leaflet';
import { MapPin, Copy, Check } from 'lucide-react';
import { PageHeader } from '@/components/ui/PageHeader';
import 'leaflet/dist/leaflet.css';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';

L.Icon.Default.mergeOptions({ iconRetinaUrl: markerIcon2x, iconUrl: markerIcon, shadowUrl: markerShadow });

function ClickHandler({ onPick }: { onPick: (lat: number, lon: number) => void }) {
  useMapEvents({
    click: (e) => onPick(e.latlng.lat, e.latlng.lng),
  });
  return null;
}

export default function SatelliteMap() {
  const [selected, setSelected] = useState<{ lat: number; lon: number } | null>(null);
  const [copied, setCopied] = useState(false);

  const handlePick = (lat: number, lon: number) => {
    setSelected({ lat, lon });
    setCopied(false);
  };

  const copyCoords = async () => {
    if (!selected) return;
    const text = `${selected.lat.toFixed(5)}, ${selected.lon.toFixed(5)}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Fallback ignored if clipboard permission denied
    }
  };

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Satellite Map" subtitle="Real NASA GIBS imagery with selectable coordinates." />
      <div className="relative flex-1">
        <MapContainer center={[20.59, 78.96]} zoom={5} className="h-full w-full" style={{ background: 'var(--bg)' }}>
          <TileLayer attribution='&copy; OpenStreetMap contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <WMSTileLayer
            url="https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
            layers="VIIRS_SNPP_CorrectedReflectance_TrueColor"
            format="image/png"
            transparent
            opacity={0.8}
          />
          <ClickHandler onPick={handlePick} />
          {selected && <Marker position={[selected.lat, selected.lon]} />}
        </MapContainer>

        {selected && (
          <div
            onClick={(e) => e.stopPropagation()}
            className="absolute right-4 bottom-4 z-[1000] w-76 rounded-xl border p-4 shadow-lg"
            style={{ borderColor: 'var(--border)', background: 'var(--surface)' }}
          >
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium">
                <MapPin size={14} style={{ color: 'var(--accent)' }} />
                Selected location
              </div>
              <button
                type="button"
                onClick={copyCoords}
                className="flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium"
                style={{ borderColor: 'var(--border)', background: 'var(--surface-2)', color: copied ? 'var(--color-vegetation)' : 'var(--text)' }}
              >
                {copied ? <Check size={12} /> : <Copy size={12} />}
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>

            <div className="space-y-1 rounded-lg border px-3 py-2 text-xs select-all" style={{ borderColor: 'var(--border)', background: 'var(--surface-2)', fontFamily: 'var(--font-data)' }}>
              <div>Lat: {selected.lat.toFixed(5)}</div>
              <div>Lon: {selected.lon.toFixed(5)}</div>
            </div>

            <div className="mt-2 text-[10px]" style={{ color: 'var(--text-faint)' }}>
              Imagery: NASA GIBS VIIRS corrected reflectance. Use Vegetation/Water or Time Machine for quantitative Sentinel-2 analysis.
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
