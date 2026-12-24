<script>
  let { plan, late } = $props();
</script>

{#if late}
  <Card>Late</Card>
{:else}
  <Card.Root>
    <Card.Header class="rounded-md border p-4">{plan.name}</Card.Header>
    <Card.Content class="rounded-md border p-4">Paid</Card.Content>
  </Card.Root>
{/if}
<Card>Invoices</Card>
