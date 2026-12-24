<?php

namespace App\Report;

interface Report
{
    public function render(): string;
}
