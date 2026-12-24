<?php

namespace App\Http\Controllers;

use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class OrderController
{
    public function index(): Response
    {
        return Inertia::render('Orders/Index', [
            'orders' => [],
            'filters' => Inertia::defer(fn () => []),
        ]);
    }

    public function show(Request $request, string $order): Response|RedirectResponse
    {
        if ($order === 'latest') {
            return to_route('orders.index');
        }

        $props = ['order' => $order];

        return Inertia::render('Orders/Show', $props)->withViewData(['title' => $order]);
    }

    public function store(Request $request): RedirectResponse
    {
        return back();
    }
}
