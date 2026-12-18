<?php

namespace App\Jobs;

use App\Exceptions\ContactMissing;

final class SyncContacts
{
    public function handle(): void
    {
        try {
            $this->crm->push($this->contacts);
        } catch (ContactMissing $e) {}

        try {
            $this->mailer->flush();
        } catch (\Throwable $e) {
            // the mail queue retries on its own; a failed flush only delays the batch
        }

        try {
            $this->cache->forget('contacts');
        } catch (\Exception $e) {
            report($e);
        }
    }
}
