<?php

namespace App\Jobs;

final class SyncContacts
{
    public function handle(): void
    {
        try {
            $this->crm->push($this->contacts);
        } catch (\Throwable $e) {}

        try {
            $this->mailer->flush();
        } catch (Exception) {
        }
    }
}
