<?php

namespace App\Filament\Pages;

use Filament\Pages\Page;
use Filament\Panel;

class Exports extends Page
{
    public static function getSlug(?Panel $panel = null): string
    {
        return config('bakery.exports_path');
    }
}
