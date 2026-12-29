import { createApp } from 'vue'
import '@fontsource-variable/alegreya'
import '@fontsource-variable/alegreya/wght-italic.css'
import '@fontsource-variable/grenze-gotisch'
import '@fontsource/noto-sans-old-italic/400.css'
import './styles/main.css'
import App from './App.vue'
import AppDropdown from './components/AppDropdown.vue'
import AppCombobox from './components/AppCombobox.vue'
import { router } from './router.js'
import './lib/settings.js' // sets the theme
import { loadMeta, loadSession } from './lib/store.js'

Promise.all([loadMeta(), loadSession()]).catch((e) => console.error(e))

// In-app dropdowns and suggestion fields, instead of the browser's <select> and <datalist>.
createApp(App).use(router).component('AppDropdown', AppDropdown).component('AppCombobox', AppCombobox).mount('#app')
