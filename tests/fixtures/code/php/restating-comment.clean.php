<?php

function send_report(Mailer $mailer, string $to): void
{
    // Create it before the mailer connects: the connection times out after 30 s.
    $report = create_report();
    // Load the defaults
    $options = ['retry' => 3];
    $mailer->send($to, $report, $options);
}
