<?php

namespace App\Services;

use App\Models\User;

final class UserService
{
    /**
     * Get the user, including soft-deleted ones, so restores can find them.
     */
    public function getUser(int $id): User
    {
        return $this->users->withTrashed()->findOrFail($id);
    }

    /**
     * Sends the welcome mail once the account is verified.
     *
     * @param User $user Must have a verified email address
     * @return bool False when the mailer queued the mail for later
     */
    public function sendWelcome(User $user): bool
    {
        return $this->mailer->send(new WelcomeMail($user));
    }

    /**
     * The user name.
     */
    private string $name;
}
