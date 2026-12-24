@extends('layouts.app')

@section('title', 'Your last orders')

@section('content')
    <h1>Your last orders</h1>
    @foreach ($orders ?? [] as $order)
        <x-order-card :order="$order" />
    @endforeach
@endsection
