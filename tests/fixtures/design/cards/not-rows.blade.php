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
@foreach ($once as $offer)
    <x-card>{{ $offer['name'] }} {{ $offer['amount'] }} {{ $offer['seats'] }}</x-card>
@endforeach
@foreach ($groups as $group)
    <x-card>
        {{ $group->name }} {{ $group->owner }} {{ $group->total }}
        <table>@foreach ($group->orders as $order)<tr><td>{{ $order->number }}</td></tr>@endforeach</table>
    </x-card>
@endforeach
@foreach ($files as $file)
    <x-card>@icon('grip') {{ $file->name }} <button>@icon('edit')</button> <button>@icon('close')</button></x-card>
@endforeach
@foreach ($signatures as $signature)
    <x-card>
        {{ $signature->name }} {{ $signature->email }}
        <div class="prose prose-sm mt-3">{!! $sanitizer->clean($signature->html) !!}</div>
    </x-card>
@endforeach
<x-card>{{ $order->number }} {{ $order->customer }} {{ $order->total }}</x-card>
