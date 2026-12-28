import { createApp, h } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHashHistory, RouterView } from 'vue-router'
import App from './App.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [{ path: '/', component: App }],
})

createApp(() => h(RouterView)).use(createPinia()).use(router).mount('#app')
