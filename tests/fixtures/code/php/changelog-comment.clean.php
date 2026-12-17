<?php

// Fixed header size: the protocol reserves 16 bytes.
const HEADER = 16;

function total(array $prices): float
{
    // Sums in cents to avoid float drift.
    return array_sum($prices) / 100;
}
