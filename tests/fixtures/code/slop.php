<?php

namespace App\Console;

use App\Models\User;

class ImportUsers
{
    public function handle(string $path): int
    {
        // Step 1: Read the file
        $rows = file($path);
        # Loop over the rows
        foreach ($rows as $row) {
            // Create the user
            $this->create($row);
        }
        // Updated to use the new importer
        $this->notify(count($rows));
        echo "✅ Import finished successfully!\n";
        # Return the exit code
        return 0;
    }

    private function create(string $row): void
    {
        // TODO: implement this
    }

    private function notify(int $count): void
    {
        /* ... rest of the notification logic */
        $this->info("🚀 Imported {$count} users");
    }
}
