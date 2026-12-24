<x-layouts::app>
    <h1>Bicycle workshop</h1>
    <livewire:opening-hours.week-table :week="$week" />
    @livewire('newsletter-form')
    {{-- <livewire:old-banner /> --}}
</x-layouts::app>
