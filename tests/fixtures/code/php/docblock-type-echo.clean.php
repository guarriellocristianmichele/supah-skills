<?php

namespace App\Services;

use App\Models\Invoice;

final class InvoiceService
{
    /**
     * Totals in cents, rounding each line as the tax office requires.
     *
     * @param Invoice $invoice An invoice with its lines loaded
     * @param array<int, string> $codes
     * @param string|null $currency
     * @return int<0, max>
     */
    public function total(Invoice $invoice, array $codes, string $currency, $rate): int
    {
        return $this->sum($invoice->lines, $codes, $currency, $rate);
    }
}
