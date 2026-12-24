<script>
  let { products, order } = $props();
</script>

{#each products as product (product.id)}
  <Card>
    <enhanced:img src={product.photo} alt={product.name} />
    <h3>{product.name}</h3>
    <p>{product.price}</p>
    <p>{product.stock}</p>
  </Card>
{/each}
<Card>{order.number} {order.customer} {order.total}</Card>
