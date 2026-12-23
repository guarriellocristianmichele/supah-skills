const SEPARATOR = /\s+·\s+/;

/* name + " · " + size, `${name} · ${size}`, facts.join(" · ") */
export async function sync(order, log, process, reject) {
  // facts.join(" · ")
  console.error("Order " + order.id + " · " + order.state);
  console.table(order.rows.map((row) => `${row.name} · ${row.size}`));
  await log.info({ id: order.id }, `${order.id} · ${order.state}`);
  this.logger.debug([order.id, order.state].join(" · "));
  this.#auditLogger.child({ id: order.id }).warn(order.id + " · " + order.state);
  process.stdout.write(`${order.id} · ${order.state}\n`);
  if (!order.id) throw new RangeError([order.id, order.state].join(" · "))
  if (!order.state) throw order.id + " · " + order.state;
  reject(new OrderError(`${order.id} · ${order.state}`));
  document.title = `${order.id} · ${order.shop}`;
  return order.name.split(" · ").concat(order.name.split(SEPARATOR));
}
