@props(['order', 'rows' => [], 'limit' => 10])
@use('App\Models\Order')

{{-- header · navigation --}}
{{--
  <p class="bg-clip-text text-transparent transition-all">{{ $order->name }} · {{ $order->size }} → 🚀</p>
--}}
@section('title', 'Orders · Workshop')
@section("title")
  {{ $order->name }} · {{ config('app.name') }}
@endsection
<!doctype html>
<html lang="{{ str_replace('_', '-', app()->getLocale()) }}">
<head>
  @include('partials.head')
  <title>@yield('title', 'Orders · Workshop') · {{ config('app.name') }}</title>
</head>
<body @class(['p-4', 'font-bold' => $order->state === 'transition-all', 'mt-2' => count($rows) > 3])>
  <p>{{ $order->total > 3 ? $order->total : '-' }}</p>
  @if ($order->total >= 3 && $limit < 10 || $order->rows->count() > $limit)
    <p @if ($order->total > 3) hidden @endif>Write to orders@example.com, or @workshop.</p>
  @elseif ($order->is($rows[0]))
    <x-card :rows="$rows->filter(fn ($row) => $row->size > 2)" title="{{ $order->label("size") }}" />
  @endif
  @foreach ($rows as $id => $row)
    <img src="/a.jpg" alt="{{ $row->name }} · {{ $row->size }}" title="Size · weight">
    <button {{ $attributes->merge(['type' => 'button']) }} @click="open = {{ $row->id }} > 1" @disabled($row->size < 1)>Save</button>
  @endforeach
  <p>{{ $order->customer }}<span> · </span>@@if ($x)</p>
  @php
    // $order->name . ' · ' . $order->size
    # it's $order->name . ' · ' . $order->size
    throw_if($limit > 100, new RangeException($order->name . ' · ' . $limit));
    Log::warning($order->name . ' · ' . $order->size);
  @endphp
  <script>
    const rows = @json($rows->map(fn ($row) => $row->size > 2));
    @if ($limit > 3) load(rows, {{ $limit }}); @endif
  </script>
</body>
</html>
