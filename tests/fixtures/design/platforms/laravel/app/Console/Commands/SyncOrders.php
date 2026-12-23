<?php

namespace App\Console\Commands;

use Illuminate\Console\Command;
use function Laravel\Prompts\note;

class SyncOrders extends Command
{
    protected $signature = 'orders:sync';

    public function handle(): int
    {
        foreach ($this->orders() as $order) {
            $this->info("{$order->id} · {$order->state}");
            $this->line($order->id . ' · ' . $order->state);
            $this->components->twoColumnDetail($order->id, implode(' · ', $order->facts));
            $this->output->writeln(sprintf('%s · %s', $order->id, $order->state));
            note("$order->id · $order->state");
        }
        $this->table(['Order'], $this->orders()->map(fn ($o) => [$o->id . ' · ' . $o->state]));

        return self::SUCCESS;
    }
}
