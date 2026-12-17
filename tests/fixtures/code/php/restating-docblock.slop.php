<?php

namespace App\Services;

use App\Models\User;

final class UserService
{
    /**
     * Get the user.
     */
    public function getUser(int $id): User
    {
        return $this->users->with("profile")->findOrFail($id);
    }

    /**
     * Sends the welcome mail once the account is verified.
     *
     * @param User $user The user
     */
    public function sendWelcome(User $user): bool
    {
        return $this->mailer->send(new WelcomeMail($user));
    }
}
