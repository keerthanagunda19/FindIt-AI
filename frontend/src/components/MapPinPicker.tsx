"use client";

import { MapPin } from "lucide-react";

const PRESET_LOCATIONS = [
  { name: "Main Library", lat: 37.7752, lng: -122.4189 },
  { name: "Student Union", lat: 37.7765, lng: -122.4172 },
  { name: "Central Transit Hub", lat: 37.7741, lng: -122.4205 },
  { name: "Science Building", lat: 37.7774, lng: -122.4158 },
  { name: "Campus Cafe", lat: 37.7736, lng: -122.4178 },
];

interface MapPinPickerProps {
  lat: number;
  lng: number;
  radiusMeters?: number;
  onChange: (lat: number, lng: number, label?: string) => void;
  showRadius?: boolean;
  onRadiusChange?: (r: number) => void;
}

export default function MapPinPicker({
  lat,
  lng,
  radiusMeters = 500,
  onChange,
  showRadius = false,
  onRadiusChange,
}: MapPinPickerProps) {
  // Bounding box around campus/city demo area
  const minLat = 37.771;
  const maxLat = 37.78;
  const minLng = -122.423;
  const maxLng = -122.413;

  const xPct = Math.max(4, Math.min(96, ((lng - minLng) / (maxLng - minLng)) * 100));
  const yPct = Math.max(4, Math.min(96, (1 - (lat - minLat) / (maxLat - minLat)) * 100));

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const rx = (e.clientX - rect.left) / rect.width;
    const ry = (e.clientY - rect.top) / rect.height;
    const newLng = Number((minLng + rx * (maxLng - minLng)).toFixed(5));
    const newLat = Number((maxLat - ry * (maxLat - minLat)).toFixed(5));
    onChange(newLat, newLng);
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1.5">
        {PRESET_LOCATIONS.map((loc) => (
          <button
            key={loc.name}
            type="button"
            onClick={() => onChange(loc.lat, loc.lng, loc.name)}
            className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-indigo-300 hover:bg-indigo-50"
          >
            {loc.name}
          </button>
        ))}
      </div>

      <div
        onClick={handleClick}
        className="relative h-52 w-full cursor-crosshair overflow-hidden rounded-xl border border-slate-200 bg-gradient-to-br from-slate-100 via-indigo-50/40 to-emerald-50/40"
        title="Click anywhere to drop a location pin"
      >
        {/* Subtle map grid */}
        <div
          className="absolute inset-0 opacity-30"
          style={{
            backgroundImage:
              "linear-gradient(to right, #cbd5e1 1px, transparent 1px), linear-gradient(to bottom, #cbd5e1 1px, transparent 1px)",
            backgroundSize: "32px 32px",
          }}
        />
        {PRESET_LOCATIONS.map((loc) => {
          const lx = ((loc.lng - minLng) / (maxLng - minLng)) * 100;
          const ly = (1 - (loc.lat - minLat) / (maxLat - minLat)) * 100;
          return (
            <div
              key={loc.name}
              style={{ left: `${lx}%`, top: `${ly}%` }}
              className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 text-[10px] font-medium text-slate-500"
            >
              • {loc.name}
            </div>
          );
        })}

        {/* Radius circle */}
        {showRadius && (
          <div
            style={{
              left: `${xPct}%`,
              top: `${yPct}%`,
              width: `${Math.min(180, Math.max(36, radiusMeters / 10))}px`,
              height: `${Math.min(180, Math.max(36, radiusMeters / 10))}px`,
            }}
            className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-indigo-400/60 bg-indigo-400/15"
          />
        )}

        {/* Dropped Pin */}
        <div
          style={{ left: `${xPct}%`, top: `${yPct}%` }}
          className="pointer-events-none absolute -translate-x-1/2 -translate-y-full text-indigo-600 drop-shadow"
        >
          <MapPin className="h-7 w-7 fill-indigo-600 text-white" />
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>
          Pin: {lat.toFixed(5)}, {lng.toFixed(5)} (click map to adjust)
        </span>
        {showRadius && onRadiusChange && (
          <label className="flex items-center gap-2">
            <span>Radius: {radiusMeters}m</span>
            <input
              type="range"
              min={100}
              max={2000}
              step={100}
              value={radiusMeters}
              onChange={(e) => onRadiusChange(Number(e.target.value))}
              className="accent-indigo-600"
            />
          </label>
        )}
      </div>
    </div>
  );
}
