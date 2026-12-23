<input class="h-12" {{ $attributes->merge(['type' => 'text', 'class' => 'rounded-full']) }}>
<x-ui.input {{ $attributes->class(['h-10', 'rounded-full' => $round]) }} />
<x-ui.input class="h-10" :attributes="$attributes->class(['rounded-none'])" />
<input {{ $attributes->merge(['type' => 'checkbox', 'class' => 'h-4 rounded border']) }}>
<input {{ $attributes->class(['h-10 rounded-md border', 'w-full' => $wide]) }} type="file">
<a class="rounded-md px-3 py-2" @class(['bg-gray-100' => $active, 'text-gray-600' => ! $active])>Orders</a>
<a {{ $attributes->class(['rounded-md px-3 py-2', 'bg-gray-900 text-white']) }}>New order</a>
