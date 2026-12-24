<?php

use Livewire\Attributes\Title;
use Livewire\Component;

new #[Title('Profile [yours]')] class extends Component {
    public string $name = '';
}; ?>

<section>
    <x-pages::settings.frame>
        <x-field name="name" wire:model="name" />
        <livewire:pages::settings.delete-account />
    </x-pages::settings.frame>
</section>
