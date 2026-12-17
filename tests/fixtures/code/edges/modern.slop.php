<?php

declare(strict_types=1);

namespace App\Domain;

final class Invoices
{
    public function find(
        int $id,
        bool $withLines,
    ): ?Invoice {
        return $this->repository?->find($id, $withLines);
    }

    public function total(array &$lines, string $currency): int
    {
        $lines = array_filter($lines);
        return array_sum(array_map(fn (Line $line): int => $line->cents, $lines));
    }
}

enum Unit: string
{
    case Piece = 'pc';

    public function symbol(string $locale): string
    {
        return $this->value;
    }
}
