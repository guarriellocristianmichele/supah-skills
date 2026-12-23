<?php

namespace App\Support;

class Facts
{
    public static function line(string $a, string $b): string
    {
        return implode(" · ", [$a, $b]);
    }
}
