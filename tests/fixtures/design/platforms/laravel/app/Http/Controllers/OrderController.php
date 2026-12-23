<?php

namespace App\Http\Controllers;

use App\Models\Order;

class OrderController
{
    // $order->name . ' · ' . $order->size
    public function show(Order $order)
    {
        return view('orders.show', ['order' => $order]);
    }
}
