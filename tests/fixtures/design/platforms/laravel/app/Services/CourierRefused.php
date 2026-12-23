<?php

namespace App\Services;

class CourierRefused extends \RuntimeException
{
    public function __construct($order)
    {
        parent::__construct("{$order->id} · {$order->state}");
    }

    public static function late($order): self
    {
        return new self($order->id . ' · late · ' . $order->state);
    }
}
