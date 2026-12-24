@extends('layouts.app')

@section('title', 'Your account')

@section('content')
    <h1>Your account</h1>
    <p>{{ $user->name }}</p>
@endsection
