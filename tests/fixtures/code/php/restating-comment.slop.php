<?php

function send_report(Mailer $mailer, string $to): void
{
    // Create the report
    $report = create_report();
    // Send the report
    $mailer->send($to, $report);
}
