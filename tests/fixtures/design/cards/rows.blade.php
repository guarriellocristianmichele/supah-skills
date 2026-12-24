<div class="space-y-3">
    @foreach ($orders as $order)
        <x-card>
            <h3>{{ $order->number }}</h3>
            @if ($order->late)
                <x-badge>{{ __('Late') }}</x-badge>
            @endif
            <p>{{ $order->customer->name }}</p>
            <p>{{ number_format($order->total, 2) }}</p>
        </x-card>
    @endforeach
    @forelse ($users as $user)
        <a href="{{ route('users.show', $user) }}">
            <div @class(['rounded-lg border p-4', 'opacity-50' => $user->blocked])>
                {{ $user->name }} {{ $user->role }} <time>{{ $user->last_seen }}</time>
            </div>
        </a>
    @empty
        <x-card>{{ $empty->title }} {{ $empty->text }} {{ $empty->action }}</x-card>
    @endforelse
    @foreach ($orders as $order)
        <a href="{{ $order->url }}" class="flex rounded-lg border p-4">
            <span>{{ $order->number }}</span> <span>{{ $order->customer }}</span> <span>{{ $order->total }}</span>
        </a>
    @endforeach
</div>
