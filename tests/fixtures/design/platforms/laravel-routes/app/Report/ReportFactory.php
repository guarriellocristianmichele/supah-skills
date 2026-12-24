<?php

namespace App\Report;

class ReportFactory
{
    public static function make(string $name): Report
    {
        return app(sprintf('App\\Report\\Custom\\%sReport', ucfirst($name)));
    }
}
