<?php

namespace App\Filament\Widgets;

use Filament\Widgets\ChartWidget;

class Revenue extends ChartWidget
{
    protected ?string $heading = 'Revenue this month';

    protected function getData(): array
    {
        return [];
    }

    protected function getType(): string
    {
        return 'line';
    }
}
