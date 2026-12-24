<?php

use Livewire\Attributes\Layout;
use Livewire\Component;

new #[Layout('layouts.plain')] class extends Component {
    public string $month = '';
};
