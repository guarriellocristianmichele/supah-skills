import type { RouteRecordRaw } from 'vue-router'
import AccountLayout from '../layouts/AccountLayout.vue'

export const accountRoutes: RouteRecordRaw[] = [
  {
    path: '/account',
    component: AccountLayout,
    children: [
      { path: '', component: () => import('../pages/Profile.vue') },
      {
        path: 'settings',
        components: {
          default: () => import('../pages/Settings.vue'),
          sidebar: () => import('../pages/SettingsSidebar.vue'),
        },
      },
    ],
  },
]
