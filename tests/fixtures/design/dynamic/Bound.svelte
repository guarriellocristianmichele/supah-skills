<script>
  export let item;
</script>

<Card subtitle={`${item.name} · ${item.size}`} />
<Card subtitle="{item.name} · {item.size}" />
<Card title={item.name + " · " + item.size} />
<span title="{item.name} · {item.size}" aria-label={`${item.name} · ${item.size}`}>{item.name}</span>
<Seo title={`${item.name} · Workshop`} />
