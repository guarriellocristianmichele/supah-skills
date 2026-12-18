<?php

declare(strict_types=1);

namespace App\Domain;

use Attribute;
use Closure;
use JsonSerializable;

#[Attribute(Attribute::TARGET_CLASS | Attribute::TARGET_METHOD)]
final readonly class Money implements JsonSerializable
{
    public function __construct(
        private int $cents,
        public string $currency = 'EUR',
    ) {
    }

    public function jsonSerialize(): array
    {
        return ['cents' => $this->cents, 'currency' => $this->currency];
    }
}

enum Status: string implements HasLabel
{
    case Paid = 'paid';
    case Open = 'open';

    public function label(string $locale): string
    {
        return match ($this) {
            self::Paid => 'Paid',
            self::Open => 'Open',
        };
    }
}

interface HasLabel
{
    public function label(string $locale): string;
}

abstract class Report
{
    abstract protected function rows(int $limit, bool $withTotals): array;

    #[
        Route('/report', methods: ['GET'])
    ]
    public function show(int $page): array
    {
        return $this->rows($page * 10, false);
    }
}

trait Greets
{
    public function greet(string $name, string $unusedSalutation): string
    {
        return "Hello $name";
    }
}

final class Pipeline
{
    /** @var list<Closure> */
    private array $steps = [];

    public function pipe(callable ...$steps): self
    {
        foreach ($steps as $step) {
            $this->steps[] = $step(...);
        }
        return $this;
    }

    public function run(mixed $input, ?Logger $logger = null): mixed
    {
        $total = 0;
        $add = function (int $n) use (&$total, $logger): void {
            $total += $n;
            $logger?->debug('added');
        };
        array_walk($this->steps, fn (Closure $step) => $add($step($input)));
        return $logger?->flush($total) ?? $total;
    }

    public function swap(array &$left, array &$right): void
    {
        [$left, $right] = [$right, $left];
    }

    public function first(array $items): mixed
    {
        return $items[array_key_first($items)] ?? null;
    }

    public function format(
        string $text,
        int $width = 80,
    ): string {
        return wordwrap($text, $width);
    }
}
