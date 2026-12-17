<?php

namespace App\Support;

final class Templates
{
    private const SQL = "SELECT id FROM users -- TODO: implement paging
// Step 1: Read the users
# Load the config
WHERE active = 1";

    private const HELP = '/* Step 2: Save the file */ and # Return the value';

    public function banner(string $name): string
    {
        $intro = <<<EOT
            // Step 1: Greet {$name}
            # Load the profile
            EOT;
        $notes = sprintf(<<<'TXT'
        // TODO: implement nothing, this is the text users see
        TXT, $name);
        $url = "https://example.com/#load"; # anchor kept for old links
        return $intro . $notes . $url;
    }

    # function wrap($text) { return trim($text); }
    /* } catch (Exception $e) {} */

    public function done(): string
    {
        // Step 3: Return the banner
        return self::HELP . '// Step 4: not a comment';
    }
}
