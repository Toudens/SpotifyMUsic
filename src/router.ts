import { createRouter, createWebHistory } from 'vue-router'

import AnalysisLayout from '@/layouts/AnalysisLayout.vue'

const routes = [{
    path: '/', component: AnalysisLayout, redirect: '/markets', children: [
        { path: 'markets', component: () => import('@/views/MarketOverviewView.vue') },
        { path: 'synchronization', component: () => import('@/views/SynchronizationView.vue') },
        { path: 'diffusion', component: () => import('@/views/DiffusionView.vue') },
        { path: 'homogenization', component: () => import('@/views/HomogenizationView.vue') },
    ],
}]

export const router = createRouter({
    history: createWebHistory(import.meta.env.BASE_URL),
    routes,
})
