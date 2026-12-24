import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Pagination } from "@/components/pagination";
import { SortHeader } from "@/components/sort-header";
import { Table, TableBody, TableCell, TableHeader, TableRow } from "@/components/ui/table";
import { fetchOrders } from "@/lib/orders";

const SIZE = 25;

export default function OrdersPage() {
  const params = useSearchParams();
  const sort = params.get("sort") ?? "placedOn";
  const direction = params.get("direction") ?? "desc";
  const page = Number(params.get("page") ?? 1);
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["orders", sort, direction, page],
    queryFn: () => fetchOrders({ sort, direction, page, size: SIZE }),
  });

  if (isPending) return <p role="status">Loading orders</p>;
  if (error) {
    return (
      <p role="alert">
        The orders did not load. <button onClick={() => refetch()}>Try again</button>
      </p>
    );
  }
  if (data.total === 0) return <p>No orders yet. New orders from the shop show up here.</p>;

  return (
    <main className="mx-auto max-w-5xl p-6">
      <h1 className="text-2xl font-semibold">Orders</h1>
      <p>
        {(page - 1) * SIZE + 1} to {Math.min(page * SIZE, data.total)} of {data.total}
      </p>
      <Table className="hidden md:table">
        <TableHeader>
          <TableRow>
            <SortHeader field="number" sort={sort} direction={direction}>Order</SortHeader>
            <SortHeader field="customer" sort={sort} direction={direction}>Customer</SortHeader>
            <SortHeader field="placedOn" sort={sort} direction={direction}>Placed on</SortHeader>
            <SortHeader field="total" sort={sort} direction={direction}>Total</SortHeader>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.orders.map((order) => (
            <TableRow key={order.id}>
              <TableCell>{order.number}</TableCell>
              <TableCell>{order.customer}</TableCell>
              <TableCell>{order.placedOn}</TableCell>
              <TableCell>{order.total}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <ul className="space-y-3 md:hidden">
        {data.orders.map((order) => (
          <li key={order.id} className="rounded-lg border p-4">
            <b>{order.customer}</b> {order.total} <time>{order.placedOn}</time>
          </li>
        ))}
      </ul>
      <Pagination page={page} size={SIZE} total={data.total} />
    </main>
  );
}
