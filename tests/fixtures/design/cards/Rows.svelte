<script>
  let { orders } = $props();
</script>

{#each orders as order (order.id)}
  <div class="rounded-lg shadow p-4">
    <h3>{order.number}</h3>
    {#if order.late}<Badge>Late</Badge>{/if}
    <p>{order.customer}</p>
    <p>{order.total}</p>
  </div>
{:else}
  <p>No orders</p>
{/each}
{#each orders as order (order.id)}
  <a href={order.url} class="flex rounded-lg border p-4">
    <span>{order.number}</span> <span>{order.customer}</span> <span>{order.total}</span>
  </a>
{/each}
