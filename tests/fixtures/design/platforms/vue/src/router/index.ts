import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import Home from '../pages/Home.vue'
import Orders from '@/pages/Orders.vue'
import { accountRoutes } from './account'
import { PATHS, Section } from './paths'

const Order = () => import('../pages/Order.vue')
const partner = document.body.dataset.partner

const routes: RouteRecordRaw[] = [
  { path: '/', component: Home, alias: '/home' },
  { path: '/orders', component: Orders },
  { path: '/orders/archive', component: Orders, props: { archived: true } },
  { path: '/orders/:id', component: Order },
  { path: PATHS.help, component: () => import('../pages/Help.vue') },
  // { path: '/old', component: () => import('../pages/Old.vue') },
  /*
  { path: '/older', component: () => import('../pages/Old.vue') },
  */
  { path: '/start', redirect: '/' },
  {
    path: `/partners/${partner}`,
    component: () => import('../pages/Partner.vue'),
  },
  {
    path: Section.Reports,
    component: () => import('../pages/Reports.vue'),
    children: [{ path: ':year', component: () => import('../pages/ReportYear.vue') }],
  },
  ...accountRoutes,
]

export default createRouter({ history: createWebHistory(), routes })
