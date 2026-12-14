<script lang="ts">
  import { app } from '../lib/app.svelte';

  let { title }: { title: string } = $props();
</script>

<div class="bar">
  <button class="back" onclick={() => app.navigate('apps')} aria-label="Zurück zu den Apps">‹ Apps</button>
  <h1>{title}</h1>
</div>

<style>
  .bar { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
  h1 { margin: 0; font-size: 1.3rem; }
  .back {
    min-height: 44px;
    padding: 0 14px;
    border-radius: 22px;
    border: 1px solid var(--color-border);
    background: var(--color-surface);
    color: var(--color-accent);
    font-weight: 600;
  }
</style>
