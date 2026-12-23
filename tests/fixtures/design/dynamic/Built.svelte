<script lang="ts">
  let { name, size }: { name: string; size: string } = $props();
  const subtitle = $derived(`${name} · ${size}`);
  const label = $derived(name + " · " + size);
</script>

<p>{subtitle} {label}</p>
<p>{[name, size].join(" · ")}</p>
