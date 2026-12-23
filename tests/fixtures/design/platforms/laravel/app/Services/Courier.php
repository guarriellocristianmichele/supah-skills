<?php

namespace App\Services;

use Illuminate\Support\Facades\Log;
use RuntimeException;

/**
 * Books a courier: $order->name . ' · ' . $order->size, or "{$order->name} · {$order->size}".
 */
class Courier
{
    #[Deprecated('old')]
    public function book($order): array
    {
        # "$order->id · $order->state"
        /* implode(' · ', $order->facts) */
        Log::info("Booked {$order->id} · {$order->state}");
        Log::channel('courier')->warning($order->id . ' · ' . $order->state);
        logger()->debug(implode(' · ', $order->facts));
        logger("$order->id · $order->state");
        error_log(sprintf('%s · %s', $order->id, $order->state));
        $this->logger->error("$order->id · $order->state");
        \Illuminate\Support\Facades\Log::warning("$order->id · $order->state");
        app('log')->info("$order->id · $order->state");
        app(\Psr\Log\LoggerInterface::class)->info("$order->id · $order->state");
        $this->app['log']->info("$order->id · $order->state");

        if (! $order->ready) {
            throw new RuntimeException("{$order->id} · {$order->state}");
        }

        return explode(' · ', $order->address);
    }
}
