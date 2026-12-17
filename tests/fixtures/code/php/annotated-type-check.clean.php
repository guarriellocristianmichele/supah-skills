<?php

namespace App\Support;

use App\Models\Order;

function greet(?string $name, int|string $id, $raw, string $label): string
{
    if (!is_string($name) || is_int($id) || is_string($raw)) {
        throw new \InvalidArgumentException('bad arguments');
    }
    $label = json_decode($label, true);
    if (is_string($label)) {
        return $label;
    }
    return "Hello {$name}";
}

final class Totals
{
    public function of(Order $order, int $discount): int
    {
        $lines = array_map(function ($discount) {
            return is_int($discount) ? $discount : 0;
        }, $order->lines);
        return array_sum($lines) - $discount;
    }
}
