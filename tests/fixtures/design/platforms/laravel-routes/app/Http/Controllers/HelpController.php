<?php

namespace App\Http\Controllers;

class HelpController extends Controller
{
    public function index()
    {
        return view('help.index');
    }

    public function topic(string $topic)
    {
        return view('help.topic', ['topic' => $topic]);
    }
}
