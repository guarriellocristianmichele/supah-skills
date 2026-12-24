import { Routes } from '@angular/router';
import { Home } from '@app/home/home';
import { AppPath, partner } from './paths';

export const routes: Routes = [
  { path: '', pathMatch: 'full', component: Home },
  { path: 'home', component: Home, title: 'Shop' },
  { path: AppPath.Help, loadComponent: () => import('./help/help').then((m) => m.Help) },
  { path: AppPath.Orders, loadChildren: () => import('@app/orders/orders.module').then((m) => m.OrdersModule) },
  { path: 'profile/:username', loadChildren: () => import('./profile/profile.routes') },
  // { path: 'old', loadComponent: () => import('./old/old').then((m) => m.Old) },
  { path: 'purchases', redirectTo: 'orders' },
  { path: `partners/${partner}`, loadComponent: () => import('./partners/partner-page') },
];
