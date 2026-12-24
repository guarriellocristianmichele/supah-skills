<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\Order;

class ReportController extends Controller
{
    public function sales()
    {
        return view('admin.reports.sales', ['total' => Order::sum('total')]);
    }

    public function export()
    {
        return response()->download(storage_path('app/sales.csv'));
    }

    public function figures()
    {
        return response()->json(['total' => Order::sum('total')]);
    }
}
