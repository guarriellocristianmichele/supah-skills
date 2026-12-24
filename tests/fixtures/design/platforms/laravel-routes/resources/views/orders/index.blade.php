@extends('layouts.app')

@section('title', 'Orders')

@section('content')
    <h1>Orders</h1>
    @foreach ($orders as $order)
        <x-order-card :order="$order" />
    @endforeach
@endsection
