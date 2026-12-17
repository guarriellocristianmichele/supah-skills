<?php

function format_price(float $amount, string $currency, string $locale): string
{
    return number_format($amount, 2) . ' ' . $currency;
}

final class Mailer
{
    public function send(string $to, string $subject, array $headers = []): bool
    {
        return mail($to, $subject, '');
    }

    public function print(string $text, bool $newline): string
    {
        return $text;
    }
}
