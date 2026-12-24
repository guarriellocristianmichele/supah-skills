<x-card>
    <h2>{{ $plan->name }}</h2>
    <x-ui.card>{{ $plan->seats }} seats</x-ui.card>
</x-card>
<div @class(['rounded-xl border p-6', 'opacity-50' => $late])>
    @foreach ($invoices as $invoice)
        <div {{ $attributes->merge(['class' => 'rounded-md shadow p-4']) }}>{{ $invoice->number }}</div>
    @endforeach
</div>
<div class="card">
    <div class="card-body">
        <div class="card"><p>{{ $plan->address }}</p></div>
    </div>
</div>
<x-card>
    <div class="rounded-lg border p-4"><x-customer-info :order="$order" /> <p>{{ $order->vat }}</p></div>
</x-card>
