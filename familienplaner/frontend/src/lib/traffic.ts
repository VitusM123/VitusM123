// Hilfsfunktionen für die Verkehrs-App (Formatierung, Verkehrsstufe, Kartenskizze).
import type { RouteOption, TrafficSection } from './types';

export type TrafficLevel = 'free' | 'slow' | 'jam' | 'unknown';

export const LEVEL_LABELS: Record<TrafficLevel, string> = {
  free: 'frei', slow: 'zähfließend', jam: 'Stau', unknown: 'ohne Verkehrsdaten',
};

/** 95 s → „2 min“, 3900 s → „1 Std. 5 min“. */
export function formatDuration(seconds: number): string {
  const min = Math.round(seconds / 60);
  if (min < 1) return '< 1 min';
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const rest = min % 60;
  return rest ? `${h} Std. ${rest} min` : `${h} Std.`;
}

/** 850 → „850 m“, 38512 → „38,5 km“, 412000 → „412 km“. */
export function formatDistance(meters: number): string {
  if (meters < 1000) return `${Math.round(meters / 10) * 10} m`;
  const km = meters / 1000;
  return `${km.toLocaleString('de-DE', { maximumFractionDigits: km < 100 ? 1 : 0 })} km`;
}

/** Gesamtlage einer Route aus der Verzögerung relativ zur freien Fahrt. */
export function trafficLevel(route: RouteOption): TrafficLevel {
  if (route.delay_s == null) return 'unknown';
  if (route.traffic.some((t) => t.magnitude >= 4)) return 'jam';
  const free = route.no_traffic_duration_s ?? Math.max(1, route.duration_s - route.delay_s);
  const ratio = route.delay_s / Math.max(free, 1);
  if (route.delay_s < 120 || ratio < 0.1) return 'free';
  if (ratio < 0.3 && route.delay_s < 15 * 60) return 'slow';
  return 'jam';
}

export const SECTION_LABELS: Record<TrafficSection['category'], string> = {
  jam: 'Stau', roadworks: 'Baustelle', closure: 'Sperrung', other: 'Behinderung',
};

/** Farbe eines Stauabschnitts nach Schwere (1 leicht … 4 gesperrt). */
export function magnitudeColor(magnitude: number): string {
  return ['#F3A712', '#F3A712', '#E8710A', '#D7263D', '#7A0019'][Math.min(Math.max(magnitude, 0), 4)];
}

/** Link zur Routenplanung in Google Maps (Handy/Laptop). */
export function mapsUrl(origin: { lat: number; lon: number }, dest: { lat: number; lon: number }): string {
  const p = new URLSearchParams({
    api: '1', origin: `${origin.lat},${origin.lon}`, destination: `${dest.lat},${dest.lon}`, travelmode: 'driving',
  });
  return `https://www.google.com/maps/dir/?${p}`;
}
