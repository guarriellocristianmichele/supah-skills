<?php

function is_adult(int $age): bool
{
    if ($age >= 18) {
        return true;
    } else {
        return false;
    }
}

final class Gate
{
    public function denies(User $user): bool
    {
        if ($user->banned)
            return TRUE;
        else
            return FALSE;
    }
}
