@extends('layouts.app')

@section('content')
    {{-- The invoice list hides drafts from customers --}}
    @php
        // Step 1: Load the invoices
        $invoices = $user->invoices;
    @endphp
    <p>{{ '{{-- Step 2: Show the list --}}' }}</p>
    @verbatim
        <div>{{ step }}</div>
    @endverbatim
    @foreach ($invoices as $invoice)
        {{-- Show the invoice --}}
        <x-invoice :invoice="$invoice" />
    @endforeach
    {{--
        Step 3: Render the footer
    --}}
    {!! $footer !!}
@endsection
