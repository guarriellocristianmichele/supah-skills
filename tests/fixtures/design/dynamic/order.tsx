type Item = { name: string; size: string; stock: number };

export function Order({ item, items }: { item: Item; items: Item[] }) {
  return (
    <section>
      <p>{item.name} · {item.size}</p>
      <p><b>{item.name}</b> · {item.size}</p>
      <p>{items.filter((i) => i.stock > 0).length} &middot; in stock</p>
      <p>{item.name}<span>·</span>{item.size}</p>
      <a href="/orders">{item.name} →</a>
      <p>STATUS — {item.size}</p>
      <h2>🚀 {item.name}</h2>
    </section>
  );
}
