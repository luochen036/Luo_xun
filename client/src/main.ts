import { Fragment, createApp, h } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHashHistory, RouterView } from 'vue-router'
import App from './App.vue'
import Admin from './Admin.vue'
import NotificationCenter from './NotificationCenter.vue'
import './theme/theme.css'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [{ path: '/', component: App }, { path: '/admin', component: Admin }],
})

createApp(() => h(Fragment, null, [h(RouterView), h(NotificationCenter)])).use(createPinia()).use(router).mount('#app')
