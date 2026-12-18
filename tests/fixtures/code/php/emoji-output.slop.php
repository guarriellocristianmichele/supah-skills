<?php

function finish(int $count): void
{
    echo "✅ Imported {$count} users\n";
    printf("🚀 Done in %d s\n", $count);
}
