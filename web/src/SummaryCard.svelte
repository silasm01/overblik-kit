<script lang="ts">
  // One app's card on the Overblik home page, drawn from its summary blocks.
  import AppLogo from './AppLogo.svelte';
  import type { Block, Manifest, Summary } from './contract';

  let { manifest, summary = null, stale = false, href = undefined, wide = false }:
    { manifest: Manifest; summary?: Summary | null; stale?: boolean; href?: string; wide?: boolean } = $props();

  const blocks = $derived(summary?.blocks ?? []);
  const of = <T extends Block['type']>(t: T) => blocks.filter((b) => b.type === t) as Extract<Block, { type: T }>[];
  const badge = $derived(of('badge')[0]);
  const ring = $derived(of('ring')[0]);
  const link = $derived(of('link')[0]);
  const target = $derived(href ?? manifest.url + (link?.path ?? '/'));
  const body = $derived(blocks.filter((b) => b.type !== 'badge' && b.type !== 'ring' && b.type !== 'link'));
  const R = 26, C = 2 * Math.PI * R;
</script>

<a class="card tile" class:wide href={target} data-app={manifest.id}>
  <div class="head">
    <AppLogo icon={manifest.icon} color={manifest.color} />
    <b class="grow">{manifest.name}</b>
    {#if stale}<span class="pill warn">Ikke opdateret</span>
    {:else if badge}<span class="pill" class:ok={badge.tone === 'ok'} class:warn={badge.tone === 'warn'}>{badge.text}</span>{/if}
  </div>

  <div class="main" class:withring={!!ring}>
    {#if ring}
      <svg width="64" height="64" viewBox="0 0 64 64" role="img" aria-label="{ring.done} af {ring.total} klaret">
        <circle cx="32" cy="32" r={R} fill="none" stroke="var(--track)" stroke-width="8" />
        <circle cx="32" cy="32" r={R} fill="none" stroke="var(--app-{manifest.color}-ink)" stroke-width="8" stroke-linecap="round"
          stroke-dasharray="{(ring.done / ring.total) * C} {C}" transform="rotate(-90 32 32)" />
        <text x="32" y="37" text-anchor="middle" font-size="15" font-weight="600" fill="var(--ink)" font-family="var(--display)">{ring.done}/{ring.total}</text>
      </svg>
    {/if}
    <div class="blocks">
      {#if !summary}<span class="muted small">Henter …</span>{/if}
      {#each body as b, i (i)}
        {#if b.type === 'headline'}
          <div class="headline"><b>{b.text}</b>{#if b.sub}<small>{b.sub}</small>{/if}</div>
        {:else if b.type === 'stat'}
          <div class="stat"><span class="num">{b.value}{#if b.unit}<span class="unit"> {b.unit}</span>{/if}</span>{#if b.text}<small>{b.text}</small>{/if}</div>
        {:else if b.type === 'progress'}
          <div class="progress">
            {#if b.text}<small>{b.text}</small>{/if}
            <span class="track"><span style="width:{Math.round(b.value * 100)}%;background:var(--app-{manifest.color}-ink)"></span></span>
          </div>
        {:else if b.type === 'rows'}
          <div class="rows">{#each b.rows as r, j (j)}<b>{r.time ?? ''}</b><span>{r.text}</span>{/each}</div>
        {/if}
      {/each}
    </div>
  </div>
</a>

<style>
  .tile { text-decoration: none; color: var(--ink); min-height: 120px; }
  .tile:hover { border-color: var(--line-strong); }
  .wide { grid-column: span 2; }
  .head { display: flex; align-items: center; gap: 8px; }
  .main { display: flex; flex-direction: column; gap: 8px; flex: 1; justify-content: flex-end; }
  .main.withring { flex-direction: row; align-items: center; gap: 14px; justify-content: flex-start; }
  .blocks { display: flex; flex-direction: column; gap: 6px; min-width: 0; flex: 1; }
  .headline { display: flex; flex-direction: column; }
  .headline b { font-size: 17px; }
  small { font-size: 12px; color: var(--ink-3); }
  .stat { display: flex; flex-direction: column; }
  .num { font: 600 30px/1.1 var(--display); }
  .unit { font-size: 15px; color: var(--ink-2); }
  .progress { display: flex; flex-direction: column; gap: 4px; }
  .track { height: 6px; border-radius: 3px; background: var(--track); overflow: hidden; display: block; }
  .track span { display: block; height: 100%; }
  .rows { display: grid; grid-template-columns: 52px minmax(0, 1fr); row-gap: 4px; font-size: 14px; }
</style>
