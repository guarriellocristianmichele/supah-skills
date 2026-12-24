<?php

use App\Livewire\Bookings;
use Illuminate\Support\Facades\Route;
use Livewire\Volt\Volt;

Route::view('/', 'home');

Route::middleware('auth')->prefix('bookings')->group(function () {
    Route::get('/', Bookings\Index::class);
    Route::get('{booking}', Bookings\ShowBooking::class);
});

Route::livewire('/settings', 'pages::settings.profile');
Route::livewire('/calendar', 'pages::calendar');
// Route::livewire('/archive', 'pages::archive');
Route::redirect('/account', '/settings');
Route::livewire('/plans/{plan}', config('workshop.plan_page'));

Volt::route('/reviews', 'reviews.all-reviews');
