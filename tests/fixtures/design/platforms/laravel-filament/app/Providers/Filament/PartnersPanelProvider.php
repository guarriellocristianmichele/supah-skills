<?php

namespace App\Providers\Filament;

use App\Filament\Partners\Resources\OrderResource;
use Filament\Panel;
use Filament\PanelProvider;

class PartnersPanelProvider extends PanelProvider
{
    public function panel(Panel $panel): Panel
    {
        return $panel
            ->id('partners')
            ->path('partners')
            ->login()
            ->resources([
                OrderResource::class,
            ]);
    }
}
