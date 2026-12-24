<?php

use function Livewire\Volt\{layout, state};

layout('layouts.plain');

state(['reviews' => []]);

?>

<div>
    <livewire:newsletter-form />
</div>
