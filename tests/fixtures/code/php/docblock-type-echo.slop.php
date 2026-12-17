<?php

namespace App\Services;

use App\Models\Invoice;

final class InvoiceService
{
    /**
     * Totals in cents, rounding each line as the tax office requires.
     *
     * @param \App\Models\Invoice $invoice
     * @param ?string $currency
     * @return int
     */
    public function total(Invoice $invoice, string|null $currency): int
    {
        return $this->sum($invoice->lines, $currency);
    }
}
