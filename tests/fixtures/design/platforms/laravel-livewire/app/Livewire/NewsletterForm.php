<?php

namespace App\Livewire;

use Livewire\Component;

class NewsletterForm extends Component
{
    public string $email = '';

    public function render()
    {
        return view('livewire.newsletter-form');
    }
}
