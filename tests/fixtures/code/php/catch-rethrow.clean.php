<?php

namespace App\Services;

use App\Exceptions\PaymentFailed;
use Psr\Log\LoggerInterface;

final class PaymentService
{
    public function charge(int $cents): string
    {
        try {
            return $this->gateway->charge($cents);
        } catch (PaymentFailed $e) {
            // a declined card is the caller's to report; only gateway faults are retried below
            throw $e;
        } catch (\RuntimeException $e) {
            return $this->retry($cents);
        }
    }

    public function refund(string $id): void
    {
        try {
            $this->gateway->refund($id);
        } catch (\RuntimeException $e) {
            $this->logger->error('refund failed', ['id' => $id]);
            throw $e;
        }
    }

    public function capture(string $id): void
    {
        try {
            $this->gateway->capture($id);
        } catch (\RuntimeException $e) {
            throw new PaymentFailed('capture failed: ' . $id, 0, $e);
        }
    }
}
