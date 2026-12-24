@extends('layouts.app')

@section('title', 'Order')

@section('content')
    <h1>Order</h1>
    <p>{{ $order->number }}</p>
@endsection
