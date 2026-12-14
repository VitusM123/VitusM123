<script lang="ts">
  import { app } from '../lib/app.svelte';
  import { APPS } from '../lib/apps';
</script>

<section class="apps">
  <h1>Apps</h1>
  <div class="grid">
    {#each APPS as a (a.id)}
      <button class="tile" onclick={() => app.navigate(a.id)}>
        <span class="icon" style:--c={a.color} aria-hidden="true">{a.icon}</span>
        <span class="label">{a.label}</span>
        <span class="desc">{a.description}</span>
      </button>
    {/each}
  </div>
</section>

<style>
  .apps { max-width: 980px; margin: 0 auto; }
  h1 { margin-top: 0; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 16px;
  }
  .tile {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
    padding: 22px 14px 18px;
    background: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: var(--radius);
    text-align: center;
    min-height: 180px;
  }
  .tile:active { transform: scale(0.98); }
  .icon {
    display: grid;
    place-items: center;
    width: 76px;
    height: 76px;
    border-radius: 22px;
    background: var(--c);
    color: #fff;
    font-size: 2.3rem;
    line-height: 1;
  }
  .label { font-weight: 700; font-size: 1.1rem; }
  .desc { color: var(--color-text-muted); font-size: 0.85rem; }
</style>
