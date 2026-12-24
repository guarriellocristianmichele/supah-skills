<?php

namespace App\Filament\Components;

use Filament\Forms\Components\TextInput;

class PriceInput extends TextInput
{
    protected function setUp(): void
    {
        parent::setUp();

        $this->numeric()->prefix('EUR');
    }
}
