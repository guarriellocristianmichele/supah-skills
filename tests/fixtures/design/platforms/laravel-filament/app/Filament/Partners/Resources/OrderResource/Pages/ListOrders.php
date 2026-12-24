<?php

namespace App\Filament\Partners\Resources\OrderResource\Pages;

use App\Filament\Partners\Resources\OrderResource;
use Filament\Resources\Pages\ListRecords;

class ListOrders extends ListRecords
{
    protected static string $resource = OrderResource::class;
}
