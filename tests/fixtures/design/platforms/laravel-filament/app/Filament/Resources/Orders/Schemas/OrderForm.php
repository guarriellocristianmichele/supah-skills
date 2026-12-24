<?php

namespace App\Filament\Resources\Orders\Schemas;

use App\Filament\Components\PriceInput;
use Filament\Forms\Components\DatePicker;
use Filament\Schemas\Schema;

class OrderForm
{
    public static function configure(Schema $schema): Schema
    {
        return $schema->components([
            DatePicker::make('delivered_on'),
            PriceInput::make('total'),
        ]);
    }
}
