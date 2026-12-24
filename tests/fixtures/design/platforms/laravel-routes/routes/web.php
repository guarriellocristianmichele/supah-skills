<?php

use App\Http\Controllers\AccountController;
use App\Http\Controllers\CampaignController;
use App\Http\Controllers\HomeController;
use App\Http\Controllers\OrderController;
use App\Http\Controllers\PartnerController;
use Illuminate\Support\Facades\Route;

Route::get('/', HomeController::class)->name('home');
Route::view('/about', 'about');
Route::get('/welcome', fn () => view('home', ['guest' => true]));

// Route::get('/archive', [OrderController::class, 'archive']);
/*
Route::view('/old-archive', 'orders.archive');
*/
Route::redirect('/shop', '/orders');

Route::prefix('account')->middleware('auth')->group(function () {
    Route::controller(AccountController::class)->group(function () {
        Route::get('/', 'show');
        Route::post('/', 'update');
        Route::get('invoices', 'invoices');
    });

    Route::prefix('/addresses/')->group(function () {
        Route::get('{address:slug}', function (string $address) {
            // the parenthesis of a comment, and a "quote'
            return view('account.address', compact('address'));
        });
    });
});

Route::group(['prefix' => 'admin', 'namespace' => 'App\Http\Controllers\Admin', 'middleware' => ['auth']], function () {
    Route::group(['prefix' => 'reports', 'as' => 'reports.'], function () {
        Route::get('sales', 'ReportController@sales')->name('sales');
        Route::get('sales.csv', 'ReportController@export')->name('export');
        Route::get('sales.json', 'ReportController@figures')->name('figures');
        Route::get('sales/rows', 'ReportController@rows')->name('rows');
        Route::get('refunds', 'ReportController@refunds')->name('refunds');
        Route::get('custom/{report}', 'ReportController@custom')->name('custom');
    });
});

Route::resource('orders', OrderController::class)->only(['index', 'show', 'update']);

Route::get(config('shop.campaign_path'), [CampaignController::class, 'show']);

Route::domain('partners.shop.test')->group(function () {
    Route::get('orders', [PartnerController::class, 'orders']);
    Route::get('deliveries', [PartnerController::class, 'deliveries']);
});
