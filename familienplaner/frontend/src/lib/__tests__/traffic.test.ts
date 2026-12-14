import { describe, expect, it } from 'vitest';
import { formatDistance, formatDuration, trafficLevel } from '../traffic';
import type { RouteOption } from '../types';

function route(partial: Partial<RouteOption>): RouteOption {
  return { distance_m: 1000, duration_s: 1800, no_traffic_duration_s: 1800, delay_s: 0, summary: null,
    points: [], traffic: [], ...partial };
}

describe('Verkehr', () => {
  it('formatiert Dauer und Strecke', () => {
    expect(formatDuration(20)).toBe('< 1 min');
    expect(formatDuration(95)).toBe('2 min');
    expect(formatDuration(3600)).toBe('1 Std.');
    expect(formatDuration(3900)).toBe('1 Std. 5 min');
    expect(formatDistance(847)).toBe('850 m');
    expect(formatDistance(38512)).toBe('38,5 km');
    expect(formatDistance(412300)).toBe('412 km');
  });

  it('bestimmt die Verkehrsstufe', () => {
    expect(trafficLevel(route({ delay_s: null }))).toBe('unknown');
    expect(trafficLevel(route({ delay_s: 60 }))).toBe('free');
    expect(trafficLevel(route({ duration_s: 2100, delay_s: 300 }))).toBe('slow');
    expect(trafficLevel(route({ duration_s: 2340, delay_s: 540, no_traffic_duration_s: 1800 }))).toBe('jam');
    expect(trafficLevel(route({ delay_s: 0, traffic: [
      { start: 0, end: 1, magnitude: 4, delay_s: 0, category: 'closure', speed_kmh: null }] }))).toBe('jam');
  });
});
