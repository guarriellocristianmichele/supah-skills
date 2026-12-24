import '../css/app.css'
import { createApp, h } from 'vue'
import { createInertiaApp } from '@inertiajs/vue3'
import { resolvePageComponent } from 'laravel-vite-plugin/inertia-helpers'
import Toast from '@/Components/Toast.vue'

createInertiaApp({
  title: (title) => `${title} - Shop`,
  resolve: (name) => resolvePageComponent(`./Pages/${name}.vue`, import.meta.glob('./Pages/**/*.vue')),
  setup({ el, App, props, plugin }) {
    createApp({ render: () => [h(App, props), h(Toast)] }).use(plugin).mount(el)
  },
})
