<?php

function import_users(string $path): int
{
    // Blank lines count too: the report gives the file's line count.
    $rows = file($path);
    return count($rows);
}

$help = <<<TXT
# Step 1: copy the file
TXT;
