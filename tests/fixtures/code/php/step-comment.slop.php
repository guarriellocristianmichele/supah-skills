<?php

function import_users(string $path): int
{
    // Step 1: Read the file
    $rows = file($path);
    // 2. Count the rows
    return count($rows);
}
