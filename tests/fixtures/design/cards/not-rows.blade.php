@php
    $stats = [
        ['label' => 'Orders', 'value' => 12, 'change' => 3],
    ];
@endphp
@foreach ($stats as $stat)
    <x-card>{{ $stat['label'] }} {{ $stat['value'] }} {{ $stat['change'] }}</x-card>
@endforeach
@foreach ($products as $product)
    <x-card>
        <img src="{{ $product->photo }}" alt="">
        {{ $product->name }} <b>{{ $product->price }}</b> <i>{{ $product->stock }}</i>
    </x-card>
@endforeach
@foreach ($users as $user)
    <x-card>{{ $user->name }} {{ __('Role') }} {{ $user->role }}</x-card>
@endforeach
<x-card>{{ $order->number }} {{ $order->customer }} {{ $order->total }}</x-card>
