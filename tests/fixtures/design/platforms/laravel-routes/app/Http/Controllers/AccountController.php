<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;

class AccountController extends Controller
{
    public function show(Request $request)
    {
        return view('account.show', ['user' => $request->user()]);
    }

    public function update(Request $request)
    {
        $request->user()->update($request->validate(['name' => 'required']));

        return redirect('/account');
    }

    public function invoices(Request $request)
    {
        return $this->page('invoices', ['invoices' => $request->user()->invoices]);
    }

    private function page(string $name, array $data)
    {
        return view('account.'.$name, $data);
    }
}
