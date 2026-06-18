// EduGrant Theme Manager
// Saves preference to localStorage and applies on every page load

(function () {
  const STORAGE_KEY = 'edugrant_theme';

  function applyTheme(theme) {
    if (theme === 'light') {
      document.documentElement.setAttribute('data-theme', 'light');
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    // Update toggle button icon if it exists
    const btn = document.getElementById('theme-toggle');
    if (btn) btn.textContent = theme === 'light' ? '🌙' : '☀️';
  }

  function toggleTheme() {
    const current = localStorage.getItem(STORAGE_KEY) || 'dark';
    const next = current === 'dark' ? 'light' : 'dark';
    localStorage.setItem(STORAGE_KEY, next);
    applyTheme(next);
  }

  // Apply saved theme immediately (before page renders to avoid flash)
  const saved = localStorage.getItem(STORAGE_KEY) || 'dark';
  applyTheme(saved);

  // Expose toggle function globally
  window.toggleTheme = toggleTheme;

  // Re-apply after DOM is ready (updates button icon)
  document.addEventListener('DOMContentLoaded', function () {
    applyTheme(localStorage.getItem(STORAGE_KEY) || 'dark');
  });
})();