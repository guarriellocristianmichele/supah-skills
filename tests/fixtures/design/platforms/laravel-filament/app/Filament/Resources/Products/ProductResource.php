<?php

namespace App\Filament\Resources\Products;

use App\Filament\Components\PriceInput;
use App\Filament\Resources\Orders\OrderResource;
use App\Filament\Resources\Products\Pages\ManageProducts;
use Filament\Actions\Action;
use Filament\Resources\Resource;
use Filament\Schemas\Schema;
use Filament\Tables\Table;

class ProductResource extends Resource
{
    protected static ?string $slug = 'catalogue';

    public static function form(Schema $schema): Schema
    {
        return $schema->components([
            PriceInput::make('price'),
        ]);
    }

    public static function table(Table $table): Table
    {
        return $table->recordActions([
            Action::make('orders')->url(OrderResource::getUrl('index')),
        ]);
    }

    public static function getPages(): array
    {
        return [
            'index' => ManageProducts::route('/'),
        ];
    }
}
