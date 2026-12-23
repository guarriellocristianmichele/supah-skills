@extends('layouts.app')

@section('title', $item->name . ' · ' . config('app.name'))

@section('content')
  {{-- <p>{{ $item->name }} · {{ $item->size }}</p> --}}
  <p>{{ $item->name }} · {!! $item->size !!}</p>
  <p><b @class(['live' => $item->stock > 0])>{{ $item->name }}</b> · {{ $item->size }}</p>
  <p>@if ($item->stock > 0 && $item->stock < 10) · {{ $item->stock }} left @endif</p>
  <p>@if ($item->stock > 0){{ $item->stock }} &middot; @lang('in stock')@endif</p>
  @foreach ($items as $key => $other)
    <p>{{ $other->name . ' · ' . $other->size }}</p>
  @endforeach
  <p>{{ $item->name }}<span>·</span>{{ $item->size }}</p>
  <a href="{{ route("orders.show", $item->id) }}">{{ $item->name }} →</a>
  <p>STATUS — {{ $item->size }}</p>
  <h2>🚀 {{ $item->name }}</h2>
  @php
    // $item->name . ' · ' . $item->size: don't
    $facts = collect([$item->name, $item->size])->filter()->join(' · ');
    Log::info($item->name . ' · ' . $item->size);
  @endphp
  <{{ $tag }} title="Size · weight">{{ $facts }}</{{ $tag }}>
@endsection
