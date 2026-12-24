<?php

namespace App\Filament\Pages;

use App\Filament\Resources\Orders\OrderResource;
use Filament\Actions\Action;
use Filament\Pages\Page;

class Shifts extends Page
{
    protected string $view = 'filament.pages.shifts';

    protected function getHeaderActions(): array
    {
        return [
            Action::make('orders')->url(OrderResource::getUrl()),
        ];
    }
}
