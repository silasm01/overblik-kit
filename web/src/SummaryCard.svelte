<script lang="ts">
  // One app's card on the Overblik home page, drawn from its summary blocks.
  // Every card has the same width; the page grid decides how many fit in a row. The card adapts to its
  // own width (container queries), so it looks right on a phone, a tablet and a wide screen.
  import AppLogo from './AppLogo.svelte';
  import type { Block, Manifest, Summary } from './contract';

  let { manifest, summary = null, stale = false, href = undefined, size = 'full' }:
    { manifest: Manifest; summary?: Summary | null; stale?: boolean; href?: string; wide?: boolean;
      size?: 'full' | 'compact' } = $props();

  type Stat = Extract<Block, { type: 'stat' }>;
  type Group = { kind: 'stats'; items: Stat[] } | { kind: 'block'; block: Block };

  const blocks = $derived(summary?.blocks ?? []);
  const of = <T extends Block['type']>(t: T) => blocks.filter((b) => b.type === t) as Extract<Block, { type: T }>[];
  const badge = $derived(of('badge')[0]);
  const ring = $derived(of('ring')[0]);
  const link = $derived(of('link')[0]);
  const target = $derived(href ?? manifest.url + (link?.path ?? '/'));
  // Stats that follow each other stand side by side.
  const groups = $derived.by(() => {
    const out: Group[] = [];
    for (const b of blocks) {
      if (b.type === 'badge' || b.type === 'ring' || b.type === 'link') continue;
      const last = out[out.length - 1];
      if (b.type === 'stat' && last?.kind === 'stats') last.items.push(b);
      else if (b.type === 'stat') out.push({ kind: 'stats', items: [b] });
      else out.push({ kind: 'block', block: b });
    }
    return out;
  });
  const R = 26, C = 2 * Math.PI * R;

  // Compact: only the most important thing. The ring; else a number at the start of the headline
  // ("3 varer på listen" -> 3, "varer på listen"); else the first stat; else the headline.
  const headline = $derived(of('headline')[0]);
  const firstStat = $derived(of('stat')[0]);
  const lead = $derived.by(() => {
    const m = headline?.text.match(/^([\d.,]+)\s+(.+)$/);
    return m ? { value: m[1], text: m[2] } : null;
  });
</script>

<a class="card tile" class:small-tile={size === 'compact'} href={target} data-app={manifest.id}>
  <div class="head">
    <AppLogo icon={manifest.icon} color={manifest.color} />
    <b class="name">{manifest.name}</b>
    {#if stale}<span class="pill warn">Ikke opdateret</span>
    {:else if badge && size !== 'compact'}<span class="pill" class:ok={badge.tone === 'ok'} class:warn={badge.tone === 'warn'} title={badge.text}>{badge.text}</span>{/if}
  </div>

  {#if size === 'compact'}
    {#if badge && !stale}<span class="pill cbadge" class:ok={badge.tone === 'ok'} class:warn={badge.tone === 'warn'} title={badge.text}>{badge.text}</span>{/if}
    <div class="compact">
      {#if !summary}<span class="muted small">Henter …</span>
      {:else if ring}
        <div class="cring">
          <svg class="ring" viewBox="0 0 64 64" role="img" aria-label="{ring.done} af {ring.total} klaret">
            <circle cx="32" cy="32" r={R} fill="none" stroke="var(--track)" stroke-width="8" />
            <circle cx="32" cy="32" r={R} fill="none" stroke="var(--app-{manifest.color}-ink)" stroke-width="8" stroke-linecap="round"
              stroke-dasharray="{(ring.done / ring.total) * C} {C}" transform="rotate(-90 32 32)" />
            <text x="32" y="37" text-anchor="middle" font-size="15" font-weight="600" fill="var(--ink)" font-family="var(--display)">{ring.done}/{ring.total}</text>
          </svg>
          {#if headline}<small class="clamp">{headline.text}</small>{/if}
        </div>
      {:else if lead}
        <div class="stat"><span class="num">{lead.value}</span><small class="clamp">{lead.text}</small></div>
      {:else if firstStat}
        <div class="stat"><span class="num">{firstStat.value}{#if firstStat.unit}<span class="unit"> {firstStat.unit}</span>{/if}</span>
          {#if firstStat.text}<small class="clamp">{firstStat.text}</small>{/if}</div>
      {:else if headline}
        <b class="ctext clamp">{headline.text}</b>
      {/if}
    </div>
  {:else}
  <div class="main" class:withring={!!ring}>
      {#if ring}
        <svg class="ring" viewBox="0 0 64 64" role="img" aria-label="{ring.done} af {ring.total} klaret">
          <circle cx="32" cy="32" r={R} fill="none" stroke="var(--track)" stroke-width="8" />
          <circle cx="32" cy="32" r={R} fill="none" stroke="var(--app-{manifest.color}-ink)" stroke-width="8" stroke-linecap="round"
            stroke-dasharray="{(ring.done / ring.total) * C} {C}" transform="rotate(-90 32 32)" />
          <text x="32" y="37" text-anchor="middle" font-size="15" font-weight="600" fill="var(--ink)" font-family="var(--display)">{ring.done}/{ring.total}</text>
        </svg>
      {/if}
      <div class="blocks">
        {#if !summary}<span class="muted small">Henter …</span>{/if}
        {#each groups as g, i (i)}
          {#if g.kind === 'stats'}
            <div class="stats">
              {#each g.items as s, j (j)}
                <div class="stat"><span class="num">{s.value}{#if s.unit}<span class="unit"> {s.unit}</span>{/if}</span>{#if s.text}<small>{s.text}</small>{/if}</div>
              {/each}
            </div>
          {:else if g.block.type === 'headline'}
            <div class="headline"><b>{g.block.text}</b>{#if g.block.sub}<small>{g.block.sub}</small>{/if}</div>
          {:else if g.block.type === 'progress'}
            <div class="progress">
              {#if g.block.text}<small>{g.block.text}</small>{/if}
              <span class="track"><span style="width:{Math.round(g.block.value * 100)}%;background:var(--app-{manifest.color}-ink)"></span></span>
            </div>
          {:else if g.block.type === 'rows'}
            {@const timed = g.block.rows.some((r) => r.time)}
            <div class="rows" class:timed>
              {#each g.block.rows as r, j (j)}
                {#if timed}<b>{r.time ?? ''}</b>{/if}<span>{r.text}</span>
              {/each}
            </div>
          {/if}
        {/each}
      </div>
    </div>
  {/if}
</a>

<style>
  .tile { container-type: inline-size; text-decoration: none; color: var(--ink); gap: 12px; padding: 14px 16px; min-width: 0; }
  .tile:hover { border-color: var(--line-strong); }
  .head { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .head .pill { flex: none; max-width: 55%; overflow: hidden; text-overflow: ellipsis; }
  .pill.ok { background: var(--ok-bg); color: var(--ok-ink); }

  .main { display: flex; flex-direction: column; gap: 10px; flex: 1; }
  .main.withring { flex-direction: row; align-items: center; gap: 14px; }
  .ring { width: 60px; height: 60px; flex: none; }
  .blocks { display: flex; flex-direction: column; gap: 8px; min-width: 0; flex: 1; }

  .headline { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
  .headline b { font-size: 17px; line-height: 1.25; overflow-wrap: anywhere; }
  small { font-size: 12.5px; color: var(--ink-3); line-height: 1.35; }

  .stats { display: flex; flex-wrap: wrap; gap: 4px 24px; }
  .stat { display: flex; flex-direction: column; min-width: 0; }
  .num { font: 600 28px/1.1 var(--display); white-space: nowrap; }
  .unit { font-size: 14px; color: var(--ink-2); }

  .progress { display: flex; flex-direction: column; gap: 5px; }
  .track { height: 6px; border-radius: 3px; background: var(--track); overflow: hidden; display: block; }
  .track span { display: block; height: 100%; }

  .rows { display: grid; grid-template-columns: minmax(0, 1fr); row-gap: 4px; column-gap: 12px; font-size: 14px; }
  .rows.timed { grid-template-columns: max-content minmax(0, 1fr); }
  .rows b { font-weight: 600; color: var(--ink-2); font-variant-numeric: tabular-nums; }
  .rows span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  /* Compact */
  .small-tile { gap: 10px; padding: 12px 14px; }
  .compact { display: flex; flex-direction: column; justify-content: flex-end; flex: 1; min-width: 0; }
  .cring { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .cring .ring { width: 52px; height: 52px; }
  .clamp { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .ctext { font-size: 15px; line-height: 1.3; -webkit-line-clamp: 3; line-clamp: 3; }
  .cbadge { align-self: flex-start; max-width: 100%; overflow: hidden; text-overflow: ellipsis; font-size: 11px; padding: 2px 7px; }
  .small-tile .num { font-size: 30px; }

  /* Narrow cards (a small phone, or many columns): a bit smaller. */
  @container (max-width: 280px) {
    .ring { width: 52px; height: 52px; }
    .headline b { font-size: 16px; }
    .num { font-size: 24px; }
  }
  /* Wide cards (one column on a tablet): more room. */
  @container (min-width: 520px) {
    .headline b { font-size: 18px; }
    .num { font-size: 30px; }
  }
</style>
