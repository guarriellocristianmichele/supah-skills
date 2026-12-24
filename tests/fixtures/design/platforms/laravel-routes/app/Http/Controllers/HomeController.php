<?php

namespace App\Http\Controllers;

use App\Models\Order;

class HomeController extends Controller
{
    public function __invoke()
    {
        return view('home', ['orders' => Order::latest()->take(3)->get()]);
    }
}
