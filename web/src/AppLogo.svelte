<script lang="ts">
  import Icon from './Icon.svelte';
  import type { AppColor } from './contract';

  let { icon, color = 'gray', size = 28, label = '' }:
    { icon: string; color?: AppColor; size?: number; label?: string } = $props();
</script>

<span class="logo" role={label ? 'img' : undefined} aria-label={label || undefined} aria-hidden={label ? undefined : 'true'}
  style="width:{size}px;height:{size}px;border-radius:{Math.round(size * 0.29)}px;background:var(--app-{color}-bg);color:var(--app-{color}-ink)">
  <Icon name={icon} size={Math.round(size * 0.58)} />
</span>

<style>
  .logo { display: inline-flex; align-items: center; justify-content: center; flex: none; }
</style>
