@props(['variant' => 'primary', 'size' => 'md'])

{{-- {{ $attributes->merge(['class' => 'transition-all']) }} --}}
<div {{ $attributes->class(['flex items-center gap-3 p-4', 'font-semibold' => $size === 'transition-all']) }}>
  <button
    {{ $attributes
        ->only(['type', 'transition-all'])
        ->merge([
            'type' => 'button',
            'data-label' => 'transition-all',
            'class' => 'h-10 bg-white px-4 text-gray-900 ' . ($variant === 'primary' ? 'font-semibold' : 'font-normal'),
        ]) }}
  >{{ $slot }}</button>
</div>
