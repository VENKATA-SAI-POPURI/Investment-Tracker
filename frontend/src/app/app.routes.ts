import { Router, Routes } from '@angular/router';
import { inject } from '@angular/core';
import { canWrite, signedIn } from './data/auth';
import { DashboardComponent } from './pages/dashboard.component';
import { ShellComponent } from './parts/shell.component';

/** Links from before the redesign (bookmarks, saved notifications) still land in the right place. */
const old = ({ queryParams: q }: { queryParams: Record<string, string> }) => inject(Router).createUrlTree(q['holding'] ? ['/h', q['holding']] : q['group'] ? ['/g', q['group']] : ['/']);

export const routes: Routes = [
  { path: 'login', title: 'Sign in', loadComponent: () => import('./pages/login.component').then(m => m.LoginComponent) },
  {
    path: '', canActivate: [signedIn], component: ShellComponent,
    children: [
      { path: '', pathMatch: 'full', title: 'Dashboard', component: DashboardComponent },
      // Portfolio
      { path: 'holdings', title: 'Holdings', loadComponent: () => import('./pages/holdings.component').then(m => m.HoldingsComponent) },
      { path: 'g/:key', title: 'Holdings', loadComponent: () => import('./pages/group.component').then(m => m.GroupComponent) },
      { path: 'h/:id', title: 'Holding', loadComponent: () => import('./pages/holding.component').then(m => m.HoldingComponent) },
      { path: 'transactions', title: 'Transactions', loadComponent: () => import('./pages/transactions.component').then(m => m.TransactionsComponent) },
      { path: 'sips', title: 'SIPs', loadComponent: () => import('./pages/sips.component').then(m => m.SipsComponent) },
      { path: 'import', title: 'Import', canActivate: [canWrite], loadComponent: () => import('./pages/add.component').then(m => m.AddComponent) },
      { path: 'assets', title: 'Assets & loans', loadComponent: () => import('./pages/own.component').then(m => m.OwnComponent) },
      { path: 'insurance', title: 'Insurance', loadComponent: () => import('./pages/insurance.component').then(m => m.InsuranceComponent) },
      // Planning
      { path: 'goals', title: 'Goals', loadComponent: () => import('./pages/goals.component').then(m => m.GoalsComponent) },
      { path: 'buckets', title: 'Buckets', loadComponent: () => import('./pages/buckets.component').then(m => m.BucketsComponent) },
      { path: 'rebalance', title: 'Rebalance', loadComponent: () => import('./pages/rebalance.component').then(m => m.RebalanceComponent) },
      { path: 'risk', title: 'Risk', loadComponent: () => import('./pages/risk.component').then(m => m.RiskComponent) },
      { path: 'tax', title: 'Capital gains', loadComponent: () => import('./pages/tax.component').then(m => m.TaxComponent) },
      { path: 'family', title: 'Family', loadComponent: () => import('./pages/family.component').then(m => m.FamilyComponent) },
      // Support
      { path: 'settings', title: 'Settings', loadComponent: () => import('./pages/settings.component').then(m => m.SettingsComponent) },
      { path: 'help', title: 'Help', loadComponent: () => import('./pages/help.component').then(m => m.HelpComponent) },
      // the older names
      { path: 'add', redirectTo: 'import' }, { path: 'history', redirectTo: 'transactions' }, { path: 'review', redirectTo: 'tax' }, { path: 'own', redirectTo: 'assets' },
    ],
  },
  { path: 'portfolio', redirectTo: old }, { path: 'holding/:id', redirectTo: 'h/:id' },
  { path: 'analysis', redirectTo: 'tax' }, { path: 'activity', redirectTo: 'transactions' }, { path: 'p2p', redirectTo: 'g/p2p' }, { path: 'epf', redirectTo: 'g/epf' },
  { path: '**', redirectTo: '' },
];
