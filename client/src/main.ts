import { createApp, h } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHashHistory, RouterView } from 'vue-router'
import App from './App.vue'
import Admin from './Admin.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [{ path: '/', component: App }, { path: '/admin', component: Admin }],
})

createApp(() => h(RouterView)).use(createPinia()).use(router).mount('#app')
