<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import AddressInput from '../components/AddressInput.svelte';
  import AppBack from '../components/AppBack.svelte';
  import Modal from '../components/Modal.svelte';
  import RouteMap from '../components/RouteMap.svelte';
  import { api, ApiError } from '../lib/api';
  import { app } from '../lib/app.svelte';
  import { fmt } from '../lib/dates';
  import {
    formatDistance, formatDuration, LEVEL_LABELS, mapsUrl, SECTION_LABELS, trafficLevel,
  } from '../lib/traffic';
  import type { RouteResult, SavedRoute, SavedRouteInput, TrafficConfig } from '../lib/types';

  const REFRESH_MS = 5 * 60_000;
  const ICONS = ['💼', '🏫', '👵', '⚽', '🛒', '🏥', '🎵', '✈️', '🏠', '📍'];
  const ADHOC = 'adhoc';

  let saved = $state<SavedRoute[]>([]);
  let config = $state<TrafficConfig | null>(null);
  let results = $state<Record<string, RouteResult>>({});
  let errors = $state<Record<string, string>>({});
  let loading = $state<Record<string, boolean>>({});
  let selected = $state<string | null>(null);
  let alt = $state(0);

  // Freie Suche
  let fromText = $state('');
  let toText = $state('');

  // Dialog „Strecke speichern/bearbeiten“
  let editing = $state<(SavedRouteInput & { id?: string }) | null>(null);
  let editBusy = $state(false);
  let editOrigin = $state('');   // Startfeld (leer = Wohnort)

  const hasHome = $derived(app.settings?.home.lat != null);
  const homeLabel = $derived(app.settings?.home.address || 'Zuhause');
  const current = $derived(selected ? results[selected] : undefined);
  const currentRoute = $derived(current?.routes[Math.min(alt, (current?.routes.length ?? 1) - 1)]);
  const selectedSaved = $derived(saved.find((r) => r.id === selected));

  async function load(key: string, destination: string, origin: string | null) {
    loading[key] = true;
    try {
      results[key] = await api.route(destination, origin);
      delete errors[key];
    } catch (err) {
      errors[key] = err instanceof ApiError ? err.message : 'Route konnte nicht berechnet werden';
    } finally {
      loading[key] = false;
    }
  }

  async function refreshAll() {
    // Nacheinander, damit das Geocoding (max. 1 Anfrage/s) nicht stockt
    for (const r of saved) await load(r.id, r.destination, r.origin);
    if (selected === ADHOC && toText.trim()) await load(ADHOC, toText.trim(), fromText.trim() || null);
  }

  async function loadSaved() {
    try {
      saved = await api.savedRoutes();
    } catch (err) {
      app.notify(err instanceof ApiError ? err.message : 'Strecken konnten nicht geladen werden');
      return;
    }
    if (!selected || (selected !== ADHOC && !saved.some((r) => r.id === selected))) {
      selected = saved[0]?.id ?? null;
      alt = 0;
    }
    await refreshAll();
  }

  onMount(() => {
    void api.trafficConfig().then((c) => (config = c)).catch(() => {});
    const timer = setInterval(() => void refreshAll(), REFRESH_MS);
    return () => clearInterval(timer);
  });

  // Erstes Laden und nach Änderungen an anderen Geräten
  $effect(() => {
    void app.trafficVersion;
    untrack(() => void loadSaved());
  });

  function select(key: string) {
    selected = key;
    alt = 0;
  }

  async function searchAdhoc(e: Event) {
    e.preventDefault();
    if (toText.trim().length < 3) return;
    select(ADHOC);
    await load(ADHOC, toText.trim(), fromText.trim() || null);
  }

  function openEditor(data: SavedRouteInput & { id?: string }) {
    editOrigin = data.origin ?? '';
    editing = data;
  }

  function openNew() {
    openEditor(selected === ADHOC && toText.trim()
      ? { name: '', icon: '📍', origin: fromText.trim() || null, destination: toText.trim() }
      : { name: '', icon: '💼', origin: null, destination: '' });
  }

  async function saveRoute() {
    if (!editing) return;
    editBusy = true;
    const { id, ...rest } = editing;
    const data = { ...rest, origin: editOrigin.trim() || null };
    try {
      const route = id ? await api.updateRoute(id, data) : await api.createRoute(data);
      editing = null;
      if (!id && selected === ADHOC && results[ADHOC]) results[route.id] = results[ADHOC];
      selected = route.id;
      await loadSaved();
    } catch (err) {
      app.notify(err instanceof ApiError ? err.message : 'Speichern fehlgeschlagen');
    } finally {
      editBusy = false;
    }
  }

  async function removeRoute(route: SavedRoute) {
    try {
      await api.deleteRoute(route.id);
      editing = null;
      selected = null;
      await loadSaved();
    } catch (err) {
      app.notify(err instanceof ApiError ? err.message : 'Löschen fehlgeschlagen');
    }
  }

  function arrival(seconds: number): string {
    return fmt.time(new Date(app.now.getTime() + seconds * 1000));
  }
</script>

<div class="traffic">
  <aside class="side">
    <AppBack title="Verkehr" />

    {#each saved as r (r.id)}
      {@const res = results[r.id]}
      {@const best = res?.routes[0]}
      {@const level = best ? trafficLevel(best) : 'unknown'}
      <button class="card" class:on={selected === r.id} onclick={() => select(r.id)}>
        <span class="icon" aria-hidden="true">{r.icon ?? '📍'}</span>
        <span class="body">
          <span class="name">{r.name}</span>
          <span class="muted small">{r.origin ?? homeLabel} → {r.destination}</span>
        </span>
        <span class="eta">
          {#if best}
            <span class="dur">{formatDuration(best.duration_s)}</span>
            {#if best.delay_s != null}
              <span class="pill {level}">{best.delay_s >= 60 ? `+${formatDuration(best.delay_s)}` : LEVEL_LABELS[level]}</span>
            {/if}
          {:else if errors[r.id]}
            <span class="pill err">Fehler</span>
          {:else}
            <span class="muted small">…</span>
          {/if}
        </span>
      </button>
    {/each}

    <button class="add" onclick={openNew}>+ Strecke speichern</button>

    <form class="adhoc" onsubmit={searchAdhoc}>
      <span class="lbl">Andere Strecke</span>
      <AddressInput bind:value={fromText} placeholder={hasHome ? `Start: ${homeLabel}` : 'Start (Adresse)'} />
      <AddressInput bind:value={toText} placeholder="Ziel (Adresse oder Ort)" />
      <button type="submit" class="go" disabled={toText.trim().length < 3 || loading[ADHOC]}>
        {loading[ADHOC] ? 'Berechne …' : 'Route anzeigen'}
      </button>
    </form>
  </aside>

  <section class="detail">
    {#if !selected}
      <div class="hint">
        <p>Speichere häufige Strecken (Arbeit, Schule, Oma …), um Fahrzeit und Verkehrslage auf einen Blick zu sehen.</p>
        {#if !hasHome}
          <p>Tipp: Mit gespeichertem Wohnort genügt das Ziel.</p>
          <button class="btn" onclick={() => app.navigate('settings')}>Wohnort festlegen</button>
        {/if}
      </div>
    {:else if errors[selected] && !current}
      <div class="hint"><p>{errors[selected]}</p></div>
    {:else if current && currentRoute}
      {@const level = trafficLevel(currentRoute)}
      <header class="summary">
        <div>
          <div class="big">{formatDuration(currentRoute.duration_s)}
            <span class="pill {level}">{LEVEL_LABELS[level]}</span>
          </div>
          <div class="muted">
            {formatDistance(currentRoute.distance_m)} · Ankunft ca. {arrival(currentRoute.duration_s)} Uhr
            {#if currentRoute.delay_s}· +{formatDuration(currentRoute.delay_s)} durch Verkehr{/if}
            {#if currentRoute.summary}· über {currentRoute.summary}{/if}
          </div>
          <div class="muted small">{current.origin.label} → {current.destination.label}</div>
        </div>
        <div class="actions">
          <button class="btn ghost" onclick={() => void refreshAll()} disabled={loading[selected]}
            aria-label="Aktualisieren">{loading[selected] ? '…' : '↻'}</button>
          {#if selectedSaved}
            <button class="btn ghost" onclick={() => selectedSaved && openEditor({ ...selectedSaved })}>Bearbeiten</button>
          {/if}
          {#if !app.kiosk}
            <a class="btn ghost" href={mapsUrl(current.origin, current.destination)} target="_blank"
              rel="noopener noreferrer">Navigation</a>
          {/if}
        </div>
      </header>

      <div class="map">
        <RouteMap routes={current.routes} origin={current.origin} destination={current.destination}
          selected={Math.min(alt, current.routes.length - 1)} live={current.live_traffic}
          tomtom={config?.provider === 'tomtom'} refreshed={current.fetched_at} onselect={(i) => (alt = i)} />
      </div>

      {#if current.routes.length > 1}
        <div class="alts">
          {#each current.routes as r, i (i)}
            <button class="chip" class:on={i === alt} onclick={() => (alt = i)}>
              {i === 0 ? 'Schnellste' : `Alternative ${i}`}: {formatDuration(r.duration_s)} · {formatDistance(r.distance_m)}
            </button>
          {/each}
        </div>
      {/if}

      {#if currentRoute.traffic.length}
        <h2>Behinderungen auf der Strecke</h2>
        <ul class="incidents">
          {#each currentRoute.traffic as t, i (i)}
            <li>
              <span class="dot" class:closure={t.magnitude >= 4} class:major={t.magnitude === 3}></span>
              <strong>{SECTION_LABELS[t.category]}</strong>
              {#if t.delay_s >= 60} · +{formatDuration(t.delay_s)}{/if}
              {#if t.speed_kmh != null} · ca. {Math.round(t.speed_kmh)} km/h{/if}
            </li>
          {/each}
        </ul>
      {:else if current.live_traffic}
        <p class="muted">Keine Behinderungen gemeldet.</p>
      {/if}

      <p class="muted small foot">
        {#if current.live_traffic}
          Live-Verkehr von TomTom · Stand {fmt.time(new Date(current.fetched_at))} Uhr · aktualisiert alle 5 min
        {:else}
          Übliche Fahrzeit ohne aktuelle Verkehrslage (OpenStreetMap/OSRM) · Stand {fmt.time(new Date(current.fetched_at))} Uhr.
          {#if config?.provider === 'osrm'}Für Live-Verkehr in den Einstellungen unter „Verkehr“ einen kostenlosen TomTom-Schlüssel hinterlegen.{/if}
        {/if}
      </p>
    {:else}
      <div class="hint"><p>Route wird berechnet …</p></div>
    {/if}
  </section>
</div>

{#if editing}
  <Modal title={editing.id ? 'Strecke bearbeiten' : 'Strecke speichern'} onclose={() => (editing = null)} width="520px">
    <form class="edit" id="route-form" onsubmit={(e) => { e.preventDefault(); void saveRoute(); }}>
      <label class="lbl" for="rn">Name</label>
      <input id="rn" type="text" bind:value={editing.name} maxlength="40" placeholder="z. B. Arbeit Papa" required />
      <span class="lbl">Symbol</span>
      <div class="chips">
        {#each ICONS as icon (icon)}
          <button type="button" class="chip icon-chip" class:on={editing.icon === icon}
            onclick={() => editing && (editing.icon = icon)}>{icon}</button>
        {/each}
      </div>
      <label class="lbl" for="ro">Start</label>
      <AddressInput id="ro" bind:value={editOrigin}
        placeholder={hasHome ? `leer = Wohnort (${homeLabel})` : 'Startadresse'} />
      <label class="lbl" for="rd">Ziel</label>
      <AddressInput id="rd" bind:value={editing.destination} minlength={3} placeholder="Adresse oder Ort" required />
    </form>
    {#snippet footer()}
      {#if editing?.id && selectedSaved}
        <button class="btn danger" onclick={() => selectedSaved && removeRoute(selectedSaved)}>Löschen</button>
      {/if}
      <button class="btn ghost" onclick={() => (editing = null)}>Abbrechen</button>
      <button class="btn" type="submit" form="route-form" disabled={editBusy}>Speichern</button>
    {/snippet}
  </Modal>
{/if}

<style>
  .traffic {
    height: 100%;
    display: grid;
    grid-template-columns: 340px 1fr;
    gap: 16px;
    min-height: 0;
  }
  .side { overflow: auto; display: flex; flex-direction: column; gap: 8px; min-height: 0; }
  .card {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 12px;
    min-height: 68px;
    text-align: left;
    background: var(--color-surface);
    border: 2px solid var(--color-border);
    border-radius: var(--radius);
  }
  .card.on { border-color: var(--color-accent); }
  .icon { font-size: 1.6rem; width: 34px; text-align: center; flex: none; }
  .body { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .body .small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .name { font-weight: 700; }
  .eta { display: flex; flex-direction: column; align-items: flex-end; gap: 3px; }
  .dur { font-weight: 700; font-size: 1.1rem; white-space: nowrap; }
  .pill {
    font-size: 0.75rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 10px;
    color: #fff;
    white-space: nowrap;
    vertical-align: middle;
  }
  .pill.free { background: #2BA84A; }
  .pill.slow { background: #E8710A; }
  .pill.jam, .pill.err { background: #D7263D; }
  .pill.unknown { background: var(--color-text-muted); }
  .add {
    min-height: 48px;
    border-radius: var(--radius);
    border: 1px dashed var(--color-border);
    color: var(--color-accent);
    font-weight: 600;
  }
  .adhoc, .edit { display: flex; flex-direction: column; gap: 8px; }
  .adhoc {
    margin-top: 8px;
    padding: 12px;
    background: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: var(--radius);
  }
  .lbl { color: var(--color-text-muted); font-size: 0.8rem; font-weight: 600; text-transform: uppercase; margin-top: 4px; }
  input {
    font: inherit;
    color: inherit;
    background: var(--color-bg);
    border: 1px solid var(--color-border);
    border-radius: 8px;
    padding: 10px 12px;
    min-height: 46px;
    width: 100%;
  }
  .go, .btn {
    min-height: 48px;
    border-radius: var(--radius);
    background: var(--color-accent);
    color: #fff;
    font-weight: 700;
    padding: 0 16px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    text-decoration: none;
  }
  .btn.ghost { background: transparent; color: var(--color-text); border: 1px solid var(--color-border); }
  .btn.danger { background: transparent; color: #D7263D; border: 1px solid #D7263D; margin-right: auto; }
  .detail { overflow: auto; min-height: 0; display: flex; flex-direction: column; gap: 12px; padding-bottom: 16px; }
  .summary { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .big { font-size: 2rem; font-weight: 800; display: flex; align-items: center; gap: 10px; }
  .actions { display: flex; gap: 8px; align-items: flex-start; }
  .map { height: clamp(300px, 55vh, 620px); flex: none; }
  .chips, .alts { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip {
    min-height: 40px;
    padding: 0 12px;
    border-radius: 20px;
    border: 1px solid var(--color-border);
    background: var(--color-bg);
    font-size: 0.85rem;
  }
  .chip.on { background: var(--color-accent); border-color: var(--color-accent); color: #fff; font-weight: 600; }
  .icon-chip { font-size: 1.3rem; min-width: 48px; }
  h2 { font-size: 1rem; margin: 4px 0 0; color: var(--color-text-muted); }
  .incidents { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  .incidents li {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 8px 12px;
    background: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: 8px;
  }
  .dot { width: 12px; height: 12px; border-radius: 50%; background: #F3A712; flex: none; }
  .dot.major { background: #D7263D; }
  .dot.closure { background: #7A0019; }
  .muted { color: var(--color-text-muted); }
  .small { font-size: 0.82rem; }
  .foot { margin: 0; }
  .hint {
    padding: 24px;
    text-align: center;
    color: var(--color-text-muted);
    background: var(--color-surface);
    border: 1px dashed var(--color-border);
    border-radius: var(--radius);
  }
  @media (max-width: 800px) {
    .traffic { grid-template-columns: 1fr; height: auto; }
  }
</style>
