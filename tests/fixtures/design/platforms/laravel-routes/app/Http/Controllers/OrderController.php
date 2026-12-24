<?php

namespace App\Http\Controllers;

use App\Models\Order;

class OrderController extends Controller
{
    public function index()
    {
        return view('orders.index', ['orders' => Order::all()]);
    }

    public function show(Order $order)
    {
        return view('orders.show', ['order' => $order]);
    }

    public function update(Order $order)
    {
        $order->touch();

        return view('orders.show', ['order' => $order]);
    }

    public function archive()
    {
        return view('orders.archive', ['orders' => Order::onlyTrashed()->get()]);
    }
}
