<script>
  let { plan, invoices } = $props();
</script>

<Card>
  <h2>{plan.name}</h2>
  {#each invoices as invoice (invoice.id)}
    <div class="rounded-md border p-4">{invoice.number}</div>
  {/each}
</Card>
