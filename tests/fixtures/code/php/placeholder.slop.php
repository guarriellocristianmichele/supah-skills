<?php

function load_rows(string $path): array
{
    // TODO: implement the cache
    return file($path, FILE_IGNORE_NEW_LINES);
}

function save_rows(string $path, array $rows): void
{
    /* ... rest of the writer */
    file_put_contents($path, implode("\n", $rows)); // ... existing checks
}
