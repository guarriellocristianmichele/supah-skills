<script lang="ts">
  let { item }: { item: { name: string; size: string; stock: number } } = $props();
</script>

<section>
  <p>{item.name} · {item.size}</p>
  <p><b>{item.name}</b> · {item.size}</p>
  <p>{#if item.stock > 0}{item.stock} &#xB7; in stock{/if}</p>
  <p>{item.name}<span>·</span>{item.size}</p>
  <a href="/orders">{item.name} →</a>
  <p>STATUS — {item.size}</p>
  <h2>🚀 {item.name}</h2>
</section>
