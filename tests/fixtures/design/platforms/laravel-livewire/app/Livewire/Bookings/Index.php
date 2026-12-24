<?php

namespace App\Livewire\Bookings;

use Livewire\Component;

class Index extends Component
{
    public string $search = '';

    public function open(int $booking)
    {
        return $this->redirect(ShowBooking::class);
    }
}
