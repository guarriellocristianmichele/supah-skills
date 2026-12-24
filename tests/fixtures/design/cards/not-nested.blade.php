@if ($late)
    <div class="rounded-xl border border-gray-300 p-6">
@else
    <div class="rounded-xl border p-6">
@endif
    <x-slot name="footer">{{ $plan->name }}</x-slot>
    <x-card.header class="rounded-md border p-4">{{ $plan->seats }} seats</x-card.header>
    <x-alert class="rounded-md border p-4">{{ $warning }}</x-alert>
    <div class="alert rounded-md border p-4">{{ $warning }}</div>
    <x-modal><x-card>{{ $terms }}</x-card></x-modal>
</div>
{{-- <x-card><x-card>old</x-card></x-card> --}}
<x-card>Invoices</x-card>
