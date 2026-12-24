<?php

use App\Http\Controllers\HelpController;
use Illuminate\Support\Facades\Route;

Route::get('/', [HelpController::class, 'index']);
Route::get('/{topic}', [HelpController::class, 'topic']);
