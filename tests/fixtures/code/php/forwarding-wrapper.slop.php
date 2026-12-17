<?php

namespace App\Repositories;

use App\Models\User;
use Illuminate\Support\Str;

final class UserRepository
{
    public function find(int $id): ?User
    {
        return $this->users->find($id);
    }

    public static function make(array $attributes): User
    {
        return User::create($attributes);
    }
}

function slugify(string $text): string
{
    return Str::slug($text);
}
