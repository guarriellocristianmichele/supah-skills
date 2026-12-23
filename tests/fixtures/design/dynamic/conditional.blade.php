@foreach ($facts as $fact)
  <b>{{ $fact }}{{ $loop->last ? '' : ' · ' }}</b>
@endforeach
<p>{{ $name . ($size ? ' · ' : '') . $size }}</p>
<p><?= $name ?><?= $size ? ' · ' : '' ?><?= $size ?></p>
<i>{{ $wide ? ' · ' : '' }}</i>
@php $gap = $wide ? ' · ' : ' '; @endphp
<p>{{ $name }}{{ $size ? ', ' : '' }}{{ $size }}</p>
