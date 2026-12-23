export const Bound = ({ item }) => (
  <BaseLayout title={`${item.name} · Workshop`}>
    <Card subtitle={`${item.name} · ${item.size}`} />
    <Card title={item.name + " · " + item.size} />
    <span title={`${item.name} · ${item.size}`} aria-label={`${item.name} · ${item.size}`}>{item.name}</span>
  </BaseLayout>
);
