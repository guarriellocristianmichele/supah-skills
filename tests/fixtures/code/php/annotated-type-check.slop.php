<?php

namespace App\Support;

use App\Models\Order;

function greet(string $name): string
{
    if (!is_string($name)) {
        throw new \InvalidArgumentException('name must be a string');
    }
    return "Hello {$name}";
}

final class Totals
{
    public function of(Order $order, int $discount): int
    {
        if (!$order instanceof Order || !is_int($discount)) {
            throw new \TypeError('bad arguments');
        }
        return $order->total - $discount;
    }
}
