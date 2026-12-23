<x-card subtitle="{{ implode(' · ', $item->facts) }}" />
<x-card subtitle="{{ $item->name }} · {{ $item->size }}" />
<x-card :subtitle="$item->name . ' · ' . $item->size" />
<livewire:card :title="$item->name . ' · ' . $item->size" />
<p x-text="item.name + ' · ' + item.size"></p>
<span title="{{ $item->name }} · {{ $item->size }}" aria-label="{{ $item->name . ' · ' . $item->size }}">{{ $item->name }}</span>
<img alt="{{ $item->name }} · {{ $item->size }}" src="{{ $item->photo }}" :data-label="item.name + ' · ' + item.size">
<x-app-layout :title="$item->name . ' · Workshop'" />
<x-layouts.app title="{{ $item->name }} · Workshop" />
