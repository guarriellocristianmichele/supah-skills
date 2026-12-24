import { useQuery } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchOrders } from "@/lib/orders";

export default function OrdersPage() {
  const { data: orders = [] } = useQuery({ queryKey: ["orders"], queryFn: () => fetchOrders() });

  return (
    <main className="mx-auto max-w-5xl p-6">
      <Card>
        <CardHeader>
          <CardTitle>Orders</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {orders.map((order) => (
            <div key={order.id} className="rounded-lg border p-4">
              <p className="text-sm">{order.number}</p>
              <p className="text-sm">{order.customer}</p>
              <p className="text-sm">{order.placedOn}</p>
              <p className="text-sm">{order.total}</p>
              <Badge>{order.status}</Badge>
            </div>
          ))}
        </CardContent>
      </Card>
    </main>
  );
}
