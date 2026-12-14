<script lang="ts">
  // Textfeld mit Adressvorschlägen beim Tippen (Photon über das Backend, Wohnort-Nähe bevorzugt).
  // Funktioniert auch mit der Bildschirmtastatur: Vorschläge reagieren auf input-Events, ein Tipp auf
  // einen Vorschlag behält den Fokus im Feld.
  import { api } from '../lib/api';
  import type { AddressSuggestion } from '../lib/types';

  interface Props {
    value: string;
    id?: string;
    placeholder?: string;
    maxlength?: number;
    minlength?: number;
    required?: boolean;
    disabled?: boolean;
    onpick?: (s: AddressSuggestion) => void;
  }
  let {
    value = $bindable(''), id, placeholder, maxlength = 200, minlength, required = false, disabled = false, onpick,
  }: Props = $props();

  const ICONS: Record<AddressSuggestion['kind'], string> = { address: '🏠', place: '🏙️', poi: '📍' };
  const listId = `ac-${Math.random().toString(36).slice(2, 9)}`;

  let items = $state<AddressSuggestion[]>([]);
  let open = $state(false);
  let active = $state(-1);
  let timer: ReturnType<typeof setTimeout> | undefined;
  let seq = 0;

  function oninput() {
    open = true;
    clearTimeout(timer);
    const q = value.trim();
    if (q.length < 3) {
      items = [];
      seq++;
      return;
    }
    timer = setTimeout(async () => {
      const mine = ++seq;
      try {
        const result = await api.suggest(q);
        if (mine === seq) {
          items = result.filter((s) => s.label !== q);
          active = -1;
        }
      } catch {
        if (mine === seq) items = [];
      }
    }, 300);
  }

  function pick(s: AddressSuggestion) {
    value = s.label;
    items = [];
    open = false;
    seq++;
    onpick?.(s);
  }

  function onkeydown(e: KeyboardEvent) {
    if (!open || items.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      active = (active + 1) % items.length;
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      active = (active - 1 + items.length) % items.length;
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault();
      pick(items[active]);
    } else if (e.key === 'Escape') {
      e.stopPropagation();   // nicht gleich den Dialog schließen
      open = false;
    }
  }
</script>

<div class="ac">
  <input type="text" {id} bind:value {placeholder} {maxlength} {minlength} {required} {disabled}
    autocomplete="off" role="combobox" aria-autocomplete="list" aria-controls={listId}
    aria-expanded={open && items.length > 0}
    aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
    {oninput} {onkeydown} onfocus={() => (open = true)} onblur={() => (open = false)} />
  {#if open && items.length > 0}
    <ul id={listId} role="listbox">
      {#each items as s, i (s.label)}
        <li id={`${listId}-${i}`} role="option" aria-selected={i === active} class:active={i === active}
          onpointerdown={(e) => { e.preventDefault(); pick(s); }}>
          <span class="icon" aria-hidden="true">{ICONS[s.kind]}</span>
          <span class="label">{s.label}</span>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .ac { position: relative; flex: 1; min-width: 0; width: 100%; }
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
  ul {
    position: absolute;
    z-index: 1100;            /* über Leaflet-Karte und Dialogen */
    left: 0;
    right: 0;
    top: calc(100% + 4px);
    margin: 0;
    padding: 4px;
    list-style: none;
    background: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: 10px;
    box-shadow: 0 8px 24px rgb(0 0 0 / 0.18);
    max-height: 320px;
    overflow: auto;
  }
  li {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 48px;         /* Touch-Ziel */
    padding: 6px 10px;
    border-radius: 8px;
    cursor: pointer;
  }
  li.active, li:hover { background: var(--color-bg); }
  .icon { flex: none; }
  .label { line-height: 1.25; }
</style>
