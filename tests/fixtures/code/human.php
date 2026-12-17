<?php

declare(strict_types=1);

namespace App\Http\Controllers;

use App\Models\Invoice;
use Illuminate\Http\Request;

#[\Attribute(\Attribute::TARGET_METHOD)]
final class InvoiceController
{
    private const HELP = <<<'MD'
    # Step 1: Create an invoice
    // Return the invoice when it is paid
    MD;

    public function show(Request $request, int $id): array
    {
        // Drafts stay private until the customer has been emailed the link
        $invoice = Invoice::query()->where('id', $id)->firstOrFail();
        $url = 'https://billing.example.com/' . $invoice->number; // public mirror
        if ($request->user()?->cannot('view', $invoice)) {
            abort(403);
        }

        $badge = ['paid' => '✅ paid', 'open' => '⏳ open'][$invoice->status];
        return ['invoice' => $invoice, 'url' => $url, 'badge' => $badge, 'help' => self::HELP];
    }

    /**
     * Totals in cents: rounding per line, as the tax office requires,
     * so the sum can differ from rounding the total once.
     */
    public function total(Invoice $invoice): int
    {
        return array_sum(array_map(fn ($line) => (int) round($line->amount * 100), $invoice->lines));
    }
}
