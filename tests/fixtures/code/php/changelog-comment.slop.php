<?php

function total(array $prices): float
{
    // Updated to use array_sum instead of a loop
    return array_sum($prices) / 100;
}

function tax(float $amount): float
{
    # Now returns the rounded value
    return round($amount * 0.2, 2);
}
