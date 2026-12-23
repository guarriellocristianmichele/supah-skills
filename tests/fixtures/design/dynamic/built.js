const row = document.querySelector("#row");

export function show(item) {
  row.querySelector("p").textContent = `${item.name} · ${item.size}`;
  row.querySelector("b").textContent = "Size " + item.size + '·' + item.stock;
  let meta = item.name;
  meta += " · " + item.size;
  return meta;
}
