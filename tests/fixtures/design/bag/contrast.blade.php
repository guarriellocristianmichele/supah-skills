{{-- text and background in two class strings that apply together --}}
<p class="bg-white p-4" {{ $attributes->class(['text-gray-300']) }}>a</p>
<p class="bg-white p-4" @if ($id) id="{{ $id }}" @endif {{ $attributes->class(['text-gray-300']) }}>b</p>
<p class="bg-white p-4" @if ($muted) {{ $attributes->class(['text-gray-300']) }} @endif>c</p>
<p class="p-4 {{ $wide ? 'w-full' : 'w-auto' }} bg-white" {{ $attributes->class(['text-gray-300' => $muted]) }}>d</p>
{{-- one string says it alone, whatever the others say --}}
<p class="bg-white text-gray-300" {{ $attributes->class(['text-gray-900']) }}>e</p>
<p class="bg-white text-gray-300" {{ $attributes->class(['text-primary' => $on]) }}>f</p>
<input data-type="range" type="text" {{ $attributes->merge(['class' => 'bg-white text-gray-300']) }}>
{{-- the class that replaces a colour is one the scanner cannot read --}}
<a class="text-white bg-gray-900" {{ $attributes->class(['bg-white text-primary' => $on]) }}>g</a>
<p class="bg-white" {{ $attributes->class(['text-white bg-primary' => $on]) }}>h</p>
<p class="bg-white" {{ $attributes->class(['text-white bg-gradient-to-r from-blue-700 to-blue-900' => $on]) }}>i</p>
<p class="bg-gray-900 text-white" {{ $attributes->class(['bg-white text-[var(--ink)]' => $on]) }}>j</p>
<p class="bg-gray-900 text-white" {{ $attributes->class(['bg-white', "text-{$colour}-900"]) }}>k</p>
{{-- a condition inside the class attribute decides on the background --}}
<p class="bg-white {{ $on ? 'bg-gray-900' : '' }}" {{ $attributes->class(['text-white' => $on]) }}>l</p>
<p class="p-4 @if ($on) bg-gray-900 @else bg-white @endif" {{ $attributes->class(['text-white' => $on]) }}>m</p>
<p class="bg-white" x-bind:class="on ? 'bg-gray-900' : ''" {{ $attributes->class(['text-white' => $on]) }}>n</p>
<p @unlesscloud class="bg-white" @else class="bg-gray-900" @endcloud {{ $attributes->class(['text-white' => $cloud]) }}>o</p>
{{-- the mark of a checkbox is not text --}}
<input data-type="text" class="bg-white" {{ $attributes->merge(['type' => 'checkbox', 'class' => 'text-gray-300']) }}>
<!-- no element holds these -->
@php $row = $attributes->class(['bg-white']); $cell = $attributes->class(['text-gray-300']); @endphp
