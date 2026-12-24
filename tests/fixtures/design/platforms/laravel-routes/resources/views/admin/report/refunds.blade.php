@extends('layouts.app')

@section('title', 'Refunds')

@section('content')
    <h1>Refunds</h1>
    <p>{{ $refunds->count() }}</p>
@endsection
