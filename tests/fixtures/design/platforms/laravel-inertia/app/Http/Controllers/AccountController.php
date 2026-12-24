<?php

namespace App\Http\Controllers;

class AccountController
{
    public function __invoke()
    {
        return inertia()->render('Account/Profile');
    }
}
