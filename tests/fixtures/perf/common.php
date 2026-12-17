<?php
// The items of $a that are also in $b, in the order of $a: a linear search per item, the slow path.
function common(array $a, array $b): array
{
    return array_values(array_filter($a, fn ($x) => in_array($x, $b, true)));
}
