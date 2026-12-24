<?php

namespace App\Livewire\Bookings;

use App\Models\Booking;
use Livewire\Component;

class ShowBooking extends Component
{
    public Booking $booking;

    public function back()
    {
        return $this->redirect(Index::class);
    }

    public function render()
    {
        return view('bookings.details', ['steps' => $this->booking->steps])
            ->layout('layouts.plain', ['title' => 'Booking']);
    }
}
