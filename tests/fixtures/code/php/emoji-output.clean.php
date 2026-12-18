<?php

const STATUS = ['done' => '✅', 'failed' => '❌'];

function finish(int $count): string
{
    return STATUS['done'] . " {$count}";
}
