<?php
// Benchmark of common(): the same input on every run.
require getcwd() . '/common.php';

$a = range(0, 23998, 2);
$b = range(0, 23997, 3);
if (count(common($a, $b)) !== 4000) {
    throw new RuntimeException("wrong result");
}
