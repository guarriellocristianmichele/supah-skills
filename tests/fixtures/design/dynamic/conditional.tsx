const SEPARATOR = " · ";

export const Conditional = ({ item, facts, wide }) => {
  const gap = wide ? " · " : " ";
  const label = item.name + (item.size ? " · " : "") + item.size;
  const line = `${item.name}${item.size ? " · " : ""}${item.size}`;
  return (
    <section aria-label={label} data-line={line}>
      <p>{item.name}{item.size ? " · " : ""}{item.size}</p>
      {facts.map((fact, i) => <b key={fact}>{i > 0 && " · "}{fact}</b>)}
      <i>{wide ? " · " : ""}</i>
      <p>{wide ? SEPARATOR : gap}</p>
      <p>{item.name}{item.size ? ", " : ""}{item.size}</p>
    </section>
  );
};
