<?php

use App\Http\Controllers\AccountController;
use App\Http\Controllers\OrderController;
use Illuminate\Support\Facades\Route;
use Inertia\Inertia;

Route::inertia('/', 'Welcome')->name('home');

Route::prefix('orders')->group(function () {
    Route::get('/', [OrderController::class, 'index'])->name('orders.index');
    Route::get('{order}', [OrderController::class, 'show'])->name('orders.show');
    Route::post('/', [OrderController::class, 'store'])->name('orders.store');
});

Route::get('/help', fn () => Inertia::render('Help', ['topics' => []]));
Route::get('/support', function () {
    return inertia('Help');
});
Route::get('/account', AccountController::class);

// Route::inertia('/archive', 'Archive');
Route::redirect('/shop', '/orders');

Route::get('/figures/{name}', function (string $name) {
    return Inertia::render('Figures/'.ucfirst($name));
});
