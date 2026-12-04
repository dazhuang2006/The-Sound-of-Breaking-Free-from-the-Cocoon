import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './styles.css'

// After a redeploy an old tab can still hold the previous index.html and ask
// for a lazy-route chunk that has been replaced. Reload once, then remember
// that we already tried, so a genuinely broken deployment cannot loop forever.
const CHUNK_RELOAD_KEY = 'pojian_chunk_reload'

function isChunkLoadError(value) {
  const text = String(value?.message || value || '')
  return /dynamically imported module|Loading chunk|Importing a module script failed|vite:preloadError/i.test(text)
}

function reloadOnceForStaleChunk() {
  try {
    if (sessionStorage.getItem(CHUNK_RELOAD_KEY)) return
    sessionStorage.setItem(CHUNK_RELOAD_KEY, '1')
  } catch {
    /* private mode: still try one reload */
  }
  window.location.reload()
}

window.addEventListener('vite:preloadError', (event) => {
  event.preventDefault()
  reloadOnceForStaleChunk()
})

window.addEventListener('unhandledrejection', (event) => {
  if (isChunkLoadError(event.reason)) {
    event.preventDefault()
    reloadOnceForStaleChunk()
  }
})

createApp(App).use(router).mount('#app')

window.setTimeout(() => {
  try {
    sessionStorage.removeItem(CHUNK_RELOAD_KEY)
  } catch {
    /* ignore */
  }
}, 5000)
