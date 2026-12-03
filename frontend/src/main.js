import './index.css';
import { createApp } from 'vue';
import { resourcesPlugin, frappeRequest, setConfig } from 'frappe-ui';

import App from './App.vue';
import router from './router';
import { ThemeController } from './theme';
import { installErrorInterceptors } from './errors';
import { subscribeSettings } from './realtime';

// Apply theme before mount — prevents flash of wrong accent.
ThemeController.init();

// Wire CSRF token from boot dict.
if (typeof window !== 'undefined') {
  const boot = window.boot || {};
  if (boot.csrf_token && !window.csrf_token) {
    window.csrf_token = boot.csrf_token;
  }
}

setConfig('resourceFetcher', frappeRequest);
// The fetch interceptor (errors.js) already toasts every failed call; a
// resource with no onError must not add a second toast.
setConfig('fallbackErrorHandler', () => {});

router.afterEach((to) => {
  document.title = `${to.meta?.title || 'Cashew'} · Cashew`;
});

const app = createApp(App);
app.use(router);
app.use(resourcesPlugin);
// NOTE: no chart component is registered globally. The dashboard charts import
// frappe-ui/charts (f017 c007) inside the lazily loaded FinanceDashboard route, so
// echarts downloads only on that page, not at first paint on every route.

installErrorInterceptors();

app.mount('#app');

// c008 — open the Cashew Settings doc subscription for the SPA lifetime so
// accent_color edits in another tab repaint this one (D14).
subscribeSettings(() => {});

// c014 — register PWA service worker. SW is served by Frappe at
// /cashew/sw.js with Service-Worker-Allowed: /cashew/ so it can control
// the whole SPA scope (required for install prompt — start_url is /cashew/).
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/cashew/sw.js', { scope: '/cashew/' })
      .catch((err) => console.warn('[cashew] SW register failed', err));
  });
}
