<?php

namespace App\Services;

use App\Exceptions\PaymentFailed;

final class PaymentService
{
    public function charge(int $cents): string
    {
        try {
            return $this->gateway->charge($cents);
        } catch (PaymentFailed $e) {
            throw $e;
        }
    }

    public function refund(string $id): void
    {
        try {
            $this->gateway->refund($id);
        } catch (\RuntimeException|\LogicException $error) { throw $error; }
    }
}
