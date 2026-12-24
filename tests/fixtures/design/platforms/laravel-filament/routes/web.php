<?php

use Illuminate\Support\Facades\Route;

Route::view('/', 'home');
Route::redirect('/backoffice', '/admin');
// Route::view('/opening-hours', 'home');
