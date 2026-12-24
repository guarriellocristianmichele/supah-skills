import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Badge } from '@app/shared/badge';
import { routes } from '../app.routes';
import { Hero } from './hero';

@Component({
  selector: 'app-home',
  imports: [Badge, Hero, RouterLink],
  templateUrl: './home.html',
  styleUrl: './home.css',
})
export class Home {
  protected readonly links = routes.filter((route) => route.title);
}
