<?php

function load_rows(string $path): array
{
    // TODO: cache the rows once the import format is stable
    return file($path, FILE_IGNORE_NEW_LINES);
}

function summary(array $rows): string
{
    return count($rows) . ' rows... rest of the file is skipped';
}
