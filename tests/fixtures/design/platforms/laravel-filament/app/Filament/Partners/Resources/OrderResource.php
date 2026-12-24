<?php

namespace App\Filament\Partners\Resources;

use App\Filament\Partners\Resources\OrderResource\Pages;
use Filament\Resources\Resource;

class OrderResource extends Resource
{
    public static function getPages(): array
    {
        return [
            'index' => Pages\ListOrders::route('/'),
        ];
    }
}
