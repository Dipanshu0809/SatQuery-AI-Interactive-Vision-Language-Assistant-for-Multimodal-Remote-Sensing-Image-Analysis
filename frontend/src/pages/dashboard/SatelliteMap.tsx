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
  const [copiedField, setCopiedField] = useState<'lat' | 'lon' | 'both' | null>(null);

  const handlePick = (lat: number, lon: number) => {
    setSelected({ lat, lon });
    setCopiedField(null);
  };

  const copyText = async (field: 'lat' | 'lon' | 'both', text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 1800);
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
            <div className="mb-2.5 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium">
                <MapPin size={14} style={{ color: 'var(--accent)' }} />
                Selected location
              </div>
              <button
                type="button"
                onClick={() => copyText('both', `${selected.lat.toFixed(5)}, ${selected.lon.toFixed(5)}`)}
                className="flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px]"
                style={{ borderColor: 'var(--border)', background: 'var(--surface-2)', color: copiedField === 'both' ? 'var(--color-vegetation)' : 'var(--text-muted)' }}
              >
                {copiedField === 'both' ? <Check size={11} /> : <Copy size={11} />}
                {copiedField === 'both' ? 'Copied' : 'Copy both'}
              </button>
            </div>

            <div className="space-y-1.5 text-xs" style={{ fontFamily: 'var(--font-data)' }}>
              <div className="flex items-center justify-between rounded-lg border px-3 py-1.5" style={{ borderColor: 'var(--border)', background: 'var(--surface-2)' }}>
                <span className="select-all">Lat: {selected.lat.toFixed(5)}</span>
                <button
                  type="button"
                  onClick={() => copyText('lat', selected.lat.toFixed(5))}
                  className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium"
                  style={{ color: copiedField === 'lat' ? 'var(--color-vegetation)' : 'var(--accent)' }}
                >
                  {copiedField === 'lat' ? <Check size={12} /> : <Copy size={12} />}
                  {copiedField === 'lat' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <div className="flex items-center justify-between rounded-lg border px-3 py-1.5" style={{ borderColor: 'var(--border)', background: 'var(--surface-2)' }}>
                <span className="select-all">Lon: {selected.lon.toFixed(5)}</span>
                <button
                  type="button"
                  onClick={() => copyText('lon', selected.lon.toFixed(5))}
                  className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium"
                  style={{ color: copiedField === 'lon' ? 'var(--color-vegetation)' : 'var(--accent)' }}
                >
                  {copiedField === 'lon' ? <Check size={12} /> : <Copy size={12} />}
                  {copiedField === 'lon' ? 'Copied' : 'Copy'}
                </button>
              </div>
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
