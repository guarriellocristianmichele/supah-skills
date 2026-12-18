<?php

declare(strict_types=1);

namespace Shop;

final class Invoice
{
    /** @param array<string, string> $row */
    public function total(array $row): Money
    {
        return new Money($row['total']);
    }
}
