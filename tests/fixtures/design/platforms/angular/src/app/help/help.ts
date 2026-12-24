import { Component, inject } from '@angular/core';
import { Router } from '@angular/router';
import { routes } from '../app.routes';

@Component({
  template: `
    <h1>Help</h1>
    <p>{{ count }} pages</p>
    <button type="button" (click)="router.navigateByUrl('/')">Back to the shop</button>
  `,
})
export class Help {
  protected readonly router = inject(Router);
  protected readonly count = routes.length;
}
