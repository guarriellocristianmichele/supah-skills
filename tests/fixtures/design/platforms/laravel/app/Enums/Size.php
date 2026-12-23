<?php

namespace App\Enums;

/** The size printed on the label · one per item. */
enum Size: string
{
    case Medium = 'm';
    case Large = 'l';

    // $this->name . ' · ' . $this->value
    public function label(int $stock): string
    {
        return match (true) {
            $stock > 1 => $this->name . ' · ' . $stock . ' pieces',
            default => sprintf('%s · %d piece', $this->name, $stock),
        };
    }

    public function summary(int $stock): string
    {
        $size = $this->name . ($stock ? ' · ' : '') . $stock;

        return $size . sprintf(__('%s · %s'), $this->name, $stock);
    }
}
