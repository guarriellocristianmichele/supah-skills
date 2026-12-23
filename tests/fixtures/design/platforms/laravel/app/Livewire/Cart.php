<?php

namespace App\Livewire;

use Livewire\Component;

class Cart extends Component
{
    public function render()
    {
        return <<<'HTML'
        <div>
            {{-- {{ $a }} · {{ $b }} --}}
            <p>{{ $count }} · {{ $total }}</p>
        </div>
        HTML;
    }
}
