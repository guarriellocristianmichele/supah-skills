import { Routes } from '@angular/router';
import { ProfileLayout } from './profile-layout';

const routes: Routes = [
  {
    path: '',
    component: ProfileLayout,
    children: [
      { path: '', loadComponent: () => import('./profile-articles') },
      { path: 'favorites', loadComponent: () => import('./profile-favorites') },
    ],
  },
];

export default routes;
