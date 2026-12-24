@foreach ($orders as $order)
    <tr><td>{{ $order->total }}</td></tr>
@endforeach
