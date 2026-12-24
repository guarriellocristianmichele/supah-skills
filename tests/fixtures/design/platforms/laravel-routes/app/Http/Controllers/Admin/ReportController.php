<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\Order;
use App\Report\RefundReport;
use App\Report\ReportFactory;

class ReportController extends Controller
{
    public function __construct(private readonly RefundReport $refunds)
    {
    }

    public function sales()
    {
        return view('admin.report.sales', ['total' => Order::sum('total')]);
    }

    public function export()
    {
        return response()->download(storage_path('app/sales.csv'));
    }

    public function figures()
    {
        return response()->json(['total' => Order::sum('total')]);
    }

    public function rows()
    {
        $rows = view('admin.report.rows', ['orders' => Order::all()])->render();

        return response()->json(['html' => $rows]);
    }

    public function refunds()
    {
        return $this->refunds->page(now()->year);
    }

    public function custom(string $report)
    {
        $page = ReportFactory::make($report);

        return $page->render();
    }
}
