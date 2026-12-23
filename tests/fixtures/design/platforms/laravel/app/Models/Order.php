<?php

namespace App\Models;

class Order
{
    public function summary(): string
    {
        $size = $this->size?->label($this->stock);

        return "{$this->name} · {$this->details["colour"]} · $size";
    }

    public function note(): string
    {
        return <<<TEXT
            Order $this->id for {$this->customer->name}, packed and ready to leave the shop
            {$this->name} · $this->size
            Thank you for shopping with us, the courier rings twice and then leaves a card.
            TEXT;
    }

    public function badge(): string
    {
        return "<b class=\"price\">{$this->name} · {$this->size}</b>";
    }
}
