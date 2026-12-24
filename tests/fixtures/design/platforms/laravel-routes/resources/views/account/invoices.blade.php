@extends('layouts.app')

@section('title', 'Invoices')

@section('content')
    <h1>Invoices</h1>
    <p>{{ count($invoices) }} invoices</p>
@endsection
