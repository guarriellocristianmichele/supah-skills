import { Card, CardContent, CardHeader } from "@/components/ui/card";

export function Account({ plan, seats, invoices }: Props) {
  return (
    <main>
      <Card>
        <CardHeader>Plan</CardHeader>
        <CardContent>
          <Card>{plan.name}</Card>
          <div className={cn("rounded-md border p-4", plan.late && "border-red-300")}><b>{seats}</b> seats</div>
        </CardContent>
      </Card>
      <section className="rounded-xl bg-white p-6 shadow-sm">
        <h2>Invoices</h2>
        {invoices.map((invoice) => (
          <article key={invoice.id} className="rounded-lg border px-4 py-3">{invoice.number}</article>
        ))}
      </section>
      <section style={{ borderRadius: 12, border: "1px solid #ddd", padding: 24 }}>
        <Card.Root>Address</Card.Root>
      </section>
      <Card>
        <div className="rounded-lg border p-4"><CustomerInfo customer={order.customer} /><p>{order.number}</p><p>{order.city}</p></div>
      </Card>
      <Card>
        <div className="rounded-lg border p-4"><p>{order.name}</p><p>{order.address}</p><p>{order.city}</p><Switch name="paid" /></div>
      </Card>
      <Card>
        <div className="rounded-lg border p-4"><b>Delivery</b> <p>Two days</p> <p>Signed for</p> <p>In the city</p> <Checkbox id="late" /></div>
      </Card>
    </main>
  );
}
