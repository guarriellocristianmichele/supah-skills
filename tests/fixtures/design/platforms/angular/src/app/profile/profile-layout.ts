import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({ selector: 'app-profile-layout', imports: [RouterOutlet], template: '<h1>Profile</h1><router-outlet />' })
export class ProfileLayout {}
