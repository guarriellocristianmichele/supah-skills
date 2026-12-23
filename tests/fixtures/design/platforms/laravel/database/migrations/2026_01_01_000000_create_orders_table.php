<?php

return new class
{
    public function up(): void
    {
        DB::statement("comment on table orders is '{$this->name} · {$this->size}'");
    }
};
