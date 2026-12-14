<script lang="ts">
  import { onMount } from 'svelte';
  import { api, ApiError } from '../../lib/api';
  import { app } from '../../lib/app.svelte';
  import type { TrafficConfig } from '../../lib/types';

  let config = $state<TrafficConfig | null>(null);
  let key = $state('');
  let busy = $state(false);

  onMount(() => void api.trafficConfig().then((c) => (config = c)).catch(() => {}));

  async function save(value: string) {
    busy = true;
    try {
      config = await api.setTrafficKey(value);
      key = '';
      app.notify(config.provider === 'tomtom' ? 'TomTom-Schlüssel gespeichert – Live-Verkehr aktiv'
        : 'Schlüssel entfernt – Fahrzeiten ohne Verkehrslage');
    } catch (err) {
      app.notify(err instanceof ApiError ? err.message : 'Speichern fehlgeschlagen');
    } finally {
      busy = false;
    }
  }
</script>

<div class="box">
  {#if config?.provider === 'tomtom'}
    <p><strong>Live-Verkehr aktiv</strong> (TomTom{config.key_source === 'config' ? ', Schlüssel aus config.yaml' : ''}).</p>
    {#if config.key_source === 'settings'}
      <button class="btn ghost" onclick={() => save('')} disabled={busy}>Schlüssel entfernen</button>
    {/if}
  {:else}
    <p>Ohne Schlüssel zeigt die Verkehrs-App Strecke und übliche Fahrzeit (OpenStreetMap), aber keine Staus.
      Für die aktuelle Verkehrslage einen kostenlosen Schlüssel auf <strong>developer.tomtom.com</strong> anlegen
      (Registrieren → Dashboard → „API Keys“, 2.500 Abfragen pro Tag frei) und hier eintragen.</p>
  {/if}
  <form onsubmit={(e) => { e.preventDefault(); if (key.trim()) void save(key); }}>
    <input type="password" bind:value={key} autocomplete="off" maxlength="200"
      placeholder={config?.provider === 'tomtom' ? 'Neuen Schlüssel eintragen' : 'TomTom-API-Schlüssel'} />
    <button class="btn" type="submit" disabled={busy || !key.trim()}>Speichern</button>
  </form>
</div>

<style>
  .box {
    padding: 14px;
    background: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: var(--radius);
  }
  p { margin: 0 0 10px; }
  form { display: flex; gap: 8px; }
  input {
    flex: 1;
    font: inherit;
    color: inherit;
    background: var(--color-bg);
    border: 1px solid var(--color-border);
    border-radius: 8px;
    padding: 10px 12px;
    min-height: 46px;
  }
  .btn {
    min-height: 46px;
    padding: 0 18px;
    border-radius: var(--radius);
    background: var(--color-accent);
    color: #fff;
    font-weight: 600;
  }
  .btn.ghost { background: transparent; color: var(--color-text); border: 1px solid var(--color-border); margin-bottom: 10px; }
</style>
