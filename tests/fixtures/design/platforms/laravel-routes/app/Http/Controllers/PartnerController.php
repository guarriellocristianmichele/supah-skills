<?php

namespace App\Http\Controllers;

class PartnerController extends Controller
{
    public function orders()
    {
        return view('partners.orders');
    }

    public function deliveries()
    {
        return view('partners.deliveries');
    }
}
