// f017 c005 — the one nav item list of the SPA. The desktop Sidebar and the
// mobile MobileNav both render it, so the two cannot drift apart.
export const NAV_ITEMS = [
  { label: 'Dashboard', icon: 'lucide-bar-chart-2', route: '/', match: (p) => p === '/' },
  { label: 'Imports', icon: 'lucide-file-text', route: '/runs', match: (p) => p.startsWith('/runs') },
  { label: 'Settings', icon: 'lucide-settings', route: '/settings', match: (p) => p.startsWith('/settings') },
];
