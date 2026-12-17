<?php

function is_adult(int $age): bool
{
    return $age >= 18;
}

final class Gate
{
    public function denies(User $user): bool
    {
        if ($user->banned) {
            $this->audit->record($user);
            return true;
        } else {
            return false;
        }
    }

    public function label(User $user): string
    {
        if ($user->banned) {
            return 'banned';
        } else {
            return 'active';
        }
    }
}
