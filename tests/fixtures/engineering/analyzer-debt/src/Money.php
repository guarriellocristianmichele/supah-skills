<?php

declare(strict_types=1);

namespace Shop;

final class Money
{
    public function __construct(private int $cents)
    {
    }

    public function cents(): int
    {
        return $this->cents;
    }
}
