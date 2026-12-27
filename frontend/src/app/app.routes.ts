import { Router, Routes } from '@angular/router';
import { inject } from '@angular/core';
import { canWrite, signedIn } from './data/auth';
import { HomeComponent } from './pages/home.component';
import { ShellComponent } from './parts/shell.component';

/** Links from before the redesign (bookmarks, saved notifications) still land in the right place. */
const old = ({ queryParams: q }: { queryParams: Record<string, string> }) => inject(Router).createUrlTree(q['holding'] ? ['/h', q['holding']] : q['group'] ? ['/g', q['group']] : ['/']);

export const routes: Routes = [
  { path: 'login', title: 'Sign in', loadComponent: () => import('./pages/login.component').then(m => m.LoginComponent) },
  {
    path: '', canActivate: [signedIn], component: ShellComponent,
    children: [
      { path: '', pathMatch: 'full', title: 'Home', component: HomeComponent },
      { path: 'add', title: 'Add', canActivate: [canWrite], loadComponent: () => import('./pages/add.component').then(m => m.AddComponent) },
      { path: 'review', title: 'Review', loadComponent: () => import('./pages/review.component').then(m => m.ReviewComponent) },
      { path: 'g/:key', title: 'Holdings', loadComponent: () => import('./pages/group.component').then(m => m.GroupComponent) },
      { path: 'h/:id', title: 'Holding', loadComponent: () => import('./pages/holding.component').then(m => m.HoldingComponent) },
      { path: 'own', title: 'Everything else', loadComponent: () => import('./pages/own.component').then(m => m.OwnComponent) },
      { path: 'history', title: 'History', loadComponent: () => import('./pages/history.component').then(m => m.HistoryComponent) },
      { path: 'settings', title: 'Settings', loadComponent: () => import('./pages/settings.component').then(m => m.SettingsComponent) },
    ],
  },
  { path: 'portfolio', redirectTo: old }, { path: 'holding/:id', redirectTo: 'h/:id' },
  { path: 'tax', redirectTo: 'review' }, { path: 'analysis', redirectTo: 'review' }, { path: 'activity', redirectTo: 'history' }, { path: 'transactions', redirectTo: 'history' }, { path: 'import', redirectTo: 'add' }, { path: 'p2p', redirectTo: 'g/p2p' }, { path: 'epf', redirectTo: 'g/epf' },
  { path: '**', redirectTo: '' },
];
