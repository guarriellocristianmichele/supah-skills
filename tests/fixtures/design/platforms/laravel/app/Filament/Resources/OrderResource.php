<?php

namespace App\Filament\Resources;

use Filament\Resources\Resource;
use Filament\Tables\Columns\TextColumn;

class OrderResource extends Resource
{
    public static function columns(): array
    {
        return [
            TextColumn::make('name')
                ->description(fn ($record) => $record->size.' · '.$record->stock),
        ];
    }

    public function getTitle(): string
    {
        return "Order {$this->record->id} · {$this->record->name}";
    }
}
