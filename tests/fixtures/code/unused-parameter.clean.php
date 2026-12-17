<?php

interface Notifier
{
    public function notify(string $user, string $message): void;
}

final class SmsNotifier implements Notifier
{
    public function __construct(private readonly Client $client)
    {
    }

    public function notify(string $user, string $message): void
    {
        $this->client->send($user);
    }
}

class Listener extends BaseListener
{
    public function handle($event, $payload)
    {
        return null;
    }
}

abstract class Job
{
    abstract public function run(array $options): void;

    public function fail(string $reason): void
    {
        throw new \LogicException('not supported');
    }

    public function __call($name, $arguments)
    {
        return null;
    }
}

function greet(string $name): string
{
    return "Hello $name";
}

function summary(string $name, int $age): array
{
    return compact('name', 'age');
}

function on_init($context, $hook)
{
    return $hook;
}

$double = function ($a, $b) {
    return $b * 2;
};

$ids = array_map(fn ($row, $i) => $i, $rows, array_keys($rows));
