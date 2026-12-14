<script lang="ts">
  // Echte Karte (Leaflet) mit Route, Staus, Alternativen und Kartenoptionen.
  // Kartenarten: OpenStreetMap und Topo (ohne Schlüssel), TomTom Tag/Nacht sowie die Ebenen
  // Verkehrsfluss und Störungen (mit TomTom-Schlüssel, Kacheln kommen über den Pi).
  import L from 'leaflet';
  import 'leaflet/dist/leaflet.css';
  import { onMount } from 'svelte';
  import { app } from '../lib/app.svelte';
  import { magnitudeColor } from '../lib/traffic';
  import type { GeoLabel, RouteOption } from '../lib/types';

  interface Props {
    routes: RouteOption[];
    origin: GeoLabel;
    destination: GeoLabel;
    selected?: number;
    live?: boolean;
    tomtom?: boolean;          // TomTom-Schlüssel vorhanden
    refreshed?: string;        // Zeitstempel der letzten Abfrage → Verkehrsebenen neu laden
    onselect?: (index: number) => void;
  }
  let {
    routes, origin, destination, selected = 0, live = false, tomtom = false, refreshed = '', onselect,
  }: Props = $props();

  type Base = 'osm' | 'topo' | 'tomtom' | 'tomtom-night';
  interface Options { base: Base | null; flow: boolean; incidents: boolean; alternatives: boolean }

  const BASES: { id: Base; label: string; needsKey: boolean }[] = [
    { id: 'osm', label: 'Straße', needsKey: false },
    { id: 'topo', label: 'Gelände', needsKey: false },
    { id: 'tomtom', label: 'TomTom', needsKey: true },
    { id: 'tomtom-night', label: 'Nacht', needsKey: true },
  ];
  const OSM_ATTR = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende';

  function loadOptions(): Options {
    const fallback: Options = { base: null, flow: true, incidents: true, alternatives: true };
    try {
      return { ...fallback, ...JSON.parse(localStorage.getItem('fp-map') ?? '{}') };
    } catch {
      return fallback;
    }
  }
  let opts = $state<Options>(loadOptions());
  $effect(() => {
    try { localStorage.setItem('fp-map', JSON.stringify(opts)); } catch { /* privater Modus */ }
  });

  // Ohne Auswahl: TomTom (dunkel bei dunklem Farbschema), sonst OpenStreetMap
  const base = $derived.by<Base>(() => {
    const wanted = opts.base;
    if (wanted && (tomtom || !BASES.find((b) => b.id === wanted)?.needsKey)) return wanted;
    if (!tomtom) return 'osm';
    return app.theme?.mode === 'dark' ? 'tomtom-night' : 'tomtom';
  });

  let container: HTMLDivElement;
  let map = $state<L.Map | null>(null);
  const routeLayer = L.layerGroup();
  let baseLayer: L.TileLayer | null = null;
  let flowLayer: L.TileLayer | null = null;
  let incidentLayer: L.TileLayer | null = null;

  function makeBase(id: Base): L.TileLayer {
    switch (id) {
      case 'osm':
        return L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: OSM_ATTR });
      case 'topo':
        return L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
          maxZoom: 17, subdomains: 'abc',
          attribution: `${OSM_ATTR}, SRTM | © <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)`,
        });
      case 'tomtom':
        return L.tileLayer('/api/traffic/tiles/basic/{z}/{x}/{y}.png', { maxZoom: 22, attribution: '© TomTom' });
      case 'tomtom-night':
        return L.tileLayer('/api/traffic/tiles/night/{z}/{x}/{y}.png', { maxZoom: 22, attribution: '© TomTom' });
    }
  }

  function overlay(layer: 'flow' | 'incidents'): L.TileLayer {
    return L.tileLayer(`/api/traffic/tiles/${layer}/{z}/{x}/{y}.png?v={v}`, {
      maxZoom: 22, zIndex: 5, opacity: layer === 'flow' ? 0.85 : 1, v: refreshed,
      attribution: 'Verkehr © TomTom',
    } as L.TileLayerOptions);
  }

  onMount(() => {
    const m = L.map(container, { zoomSnap: 0.25, attributionControl: true });
    m.attributionControl.setPrefix(false);
    routeLayer.addTo(m);
    map = m;
    const ro = new ResizeObserver(() => m.invalidateSize());
    ro.observe(container);
    return () => {
      ro.disconnect();
      m.remove();
      map = null;
    };
  });

  // Grundkarte
  $effect(() => {
    if (!map) return;
    baseLayer?.remove();
    baseLayer = makeBase(base).addTo(map);
  });

  // Verkehrsebenen (nur mit TomTom); bei neuer Abfrage frisch laden
  $effect(() => {
    if (!map) return;
    void refreshed;
    flowLayer?.remove();
    incidentLayer?.remove();
    flowLayer = tomtom && opts.flow ? overlay('flow').addTo(map) : null;
    incidentLayer = tomtom && opts.incidents ? overlay('incidents').addTo(map) : null;
  });

  // Route, Staus, Alternativen, Start/Ziel
  $effect(() => {
    if (!map) return;
    routeLayer.clearLayers();
    routes.forEach((r, i) => {
      if (i === selected || !opts.alternatives) return;
      L.polyline(r.points, { color: '#5B6770', weight: 6, opacity: 0.75, dashArray: '2 10', lineCap: 'round' })
        .on('click', () => onselect?.(i))
        .bindTooltip(`Alternative ${i}`, { sticky: true })
        .addTo(routeLayer);
    });
    const main = routes[selected];
    if (main) {
      L.polyline(main.points, { color: '#fff', weight: 11, opacity: 0.9 }).addTo(routeLayer);
      L.polyline(main.points, { color: live ? '#2BA84A' : '#2E86AB', weight: 7 }).addTo(routeLayer);
      for (const t of main.traffic) {
        L.polyline(main.points.slice(t.start, t.end + 1), { color: magnitudeColor(t.magnitude), weight: 7 })
          .addTo(routeLayer);
      }
    }
    L.circleMarker([origin.lat, origin.lon], { radius: 9, color: '#2E86AB', weight: 4, fillColor: '#fff', fillOpacity: 1 })
      .bindTooltip(origin.label).addTo(routeLayer);
    L.marker([destination.lat, destination.lon], {
      icon: L.divIcon({ className: 'fp-dest', html: '<span>Z</span>', iconSize: [28, 28], iconAnchor: [14, 14] }),
    }).bindTooltip(destination.label).addTo(routeLayer);
  });

  // Bei neuer Strecke den Ausschnitt anpassen (nicht bei jeder Aktualisierung)
  let fittedFor = '';
  $effect(() => {
    if (!map) return;
    const key = `${origin.lat},${origin.lon}>${destination.lat},${destination.lon}`;
    if (key !== fittedFor) {
      fittedFor = key;
      fit();
    }
  });

  function fit() {
    if (!map) return;
    const pts = routes.flatMap((r) => r.points);
    const bounds = L.latLngBounds(pts.length ? pts : [[origin.lat, origin.lon], [destination.lat, destination.lon]]);
    map.fitBounds(bounds, { padding: [28, 28] });
  }

  function setBase(id: Base) {
    opts.base = id;
  }
</script>

<div class="wrap">
  <div class="map" bind:this={container}></div>
  <div class="options" role="group" aria-label="Kartenoptionen">
    {#each BASES as b (b.id)}
      <button class="chip" class:on={base === b.id} disabled={b.needsKey && !tomtom}
        title={b.needsKey && !tomtom ? 'TomTom-Schlüssel in den Einstellungen hinterlegen' : ''}
        onclick={() => setBase(b.id)}>{b.label}</button>
    {/each}
    <span class="sep"></span>
    <button class="chip" class:on={tomtom && opts.flow} disabled={!tomtom}
      onclick={() => (opts.flow = !opts.flow)}>🚦 Verkehrsfluss</button>
    <button class="chip" class:on={tomtom && opts.incidents} disabled={!tomtom}
      onclick={() => (opts.incidents = !opts.incidents)}>⚠ Störungen</button>
    <button class="chip" class:on={opts.alternatives && routes.length > 1} disabled={routes.length < 2}
      onclick={() => (opts.alternatives = !opts.alternatives)}>Alternativen</button>
    <button class="chip" onclick={fit}>⤢ Ganze Strecke</button>
  </div>
</div>

<style>
  .wrap { display: flex; flex-direction: column; gap: 8px; height: 100%; }
  .map {
    flex: 1;
    min-height: 0;
    border-radius: var(--radius);
    border: 1px solid var(--color-border);
    overflow: hidden;
    z-index: 0;              /* Leaflet-Ebenen unter Dialogen halten */
  }
  .options { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .chip {
    min-height: 40px;
    padding: 0 12px;
    border-radius: 20px;
    border: 1px solid var(--color-border);
    background: var(--color-surface);
    font-size: 0.85rem;
  }
  .chip.on { background: var(--color-accent); border-color: var(--color-accent); color: #fff; font-weight: 600; }
  .chip:disabled { opacity: 0.45; }
  .sep { width: 1px; height: 26px; background: var(--color-border); margin: 0 4px; }
  :global(.fp-dest) {
    display: grid;
    place-items: center;
    border-radius: 50%;
    background: #D7263D;
    border: 3px solid #fff;
    color: #fff;
    font-weight: 700;
    font-size: 12px;
    box-shadow: 0 1px 4px rgb(0 0 0 / 0.4);
  }
  :global(.leaflet-container) { font: inherit; background: var(--color-bg); }
</style>
