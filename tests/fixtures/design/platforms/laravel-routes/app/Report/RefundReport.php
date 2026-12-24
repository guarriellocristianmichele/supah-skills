<?php

namespace App\Report;

use App\Models\Order;

class RefundReport
{
    public function page(int $year)
    {
        $refunds = Order::where('refunded', true)->whereYear('created_at', $year)->get();

        return view('admin.report.refunds', ['refunds' => $refunds]);
    }
}
