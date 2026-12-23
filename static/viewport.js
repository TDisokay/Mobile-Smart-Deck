'use strict';
(() => {
  // Home Screen Safari can retain a magnified visual viewport across launches.
  const standalone = window.navigator.standalone === true;
  if (!standalone) return;
  const viewport = document.querySelector('meta[name="viewport"]');
  if (!viewport) return;
  const normal = viewport.content;
  let restoreTimer;
  function resetViewport() {
    if (document.hidden) return;
    clearTimeout(restoreTimer);
    viewport.content = 'width=device-width, initial-scale=1, minimum-scale=1, maximum-scale=1, viewport-fit=cover';
    // Release the temporary bounds so users can still pinch to zoom.
    restoreTimer = setTimeout(() => { viewport.content = normal; }, 250);
  }
  window.addEventListener('pageshow', resetViewport);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) resetViewport();
  });
  resetViewport();
})();
