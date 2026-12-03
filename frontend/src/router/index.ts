import { createRouter, createWebHistory } from 'vue-router';
import CustomerPortal from '../views/CustomerPortal.vue';
import AdminWorkspace from '../views/AdminWorkspace.vue';

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'customer', component: CustomerPortal },
    { path: '/admin', name: 'admin', component: AdminWorkspace }
  ]
});

export default router;
