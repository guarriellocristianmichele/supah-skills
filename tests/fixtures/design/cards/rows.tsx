export function Lists({ orders, users, tickets }: Props) {
  const cards = tickets.map(({ id, title, owner, due }: Ticket) => {
    const late = due < now();
    return (
      <Link key={id} href={`/tickets/${id}`}>
        <Card>
          <CardTitle>{title}</CardTitle>
          <CardContent>{owner} ({due})</CardContent>
        </Card>
      </Link>
    );
  });
  return (
    <main>
      <div className="space-y-3">
        {orders.length > 0 ? orders.map((order) => (
          <div key={order.id} className="rounded-lg border p-4">
            <h3>Order {order.number}</h3>
            <p>{order.customer}</p>
            {order.late && <Badge>{t("late")}</Badge>}
            <p>{t("total")}: {formatMoney(order.total)}</p>
          </div>
        )) : <p>No orders</p>}
      </div>
      <ul>
        {users.filter((u) => u.active).map((user, i) => (
          <li key={user.id}>
            <Card>
              <span>{user.name}</span>
              <span>{user.role}</span>
              <span>{user.lastSeen}</span>
            </Card>
          </li>
        ))}
      </ul>
      {cards}
      {invoices.map((invoice) => (
        <a key={invoice.id} href={invoice.url} className="flex rounded-lg border p-4">
          <span>{invoice.number}</span> <span>{invoice.date}</span> <span>{invoice.total}</span>
        </a>
      ))}
      {invoices.map((invoice) => (
        <Link key={invoice.id} href={invoice.url} className="flex rounded-lg border p-4">
          <span>{invoice.number}</span> <span>{invoice.date}</span> <span>{invoice.total}</span>
        </Link>
      ))}
      {orders.map((o) => (
        <Card key={o.id}>{o.number} <b>{o.status.label}</b> <i>{o.total.value}</i> {o.date}</Card>
      ))}
      {subscriptions.map((s) => (
        <Card key={s.id}>{s.customer} <b>{s.plan.name}</b> <i>{s.renewsOn}</i> {s.amount}</Card>
      ))}
      {orders.map((o) => (
        <Card key={o.id}>{o.number} <b>{o.state.label}</b> <i>{o.state.value}</i> {o.date} {o.customer}</Card>
      ))}
    </main>
  );
}
