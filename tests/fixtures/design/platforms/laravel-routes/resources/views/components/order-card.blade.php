@props(["order"])
<article>
    <a href="/orders/{{ $order->id }}">{{ $order->number }}</a>
</article>
