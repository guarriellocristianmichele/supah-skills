@extends('layouts.app')

@section('title', 'Archive')

@section('content')
    <h1>Archive</h1>
    <p>{{ count($orders) }} orders</p>
@endsection
