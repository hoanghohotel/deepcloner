export function bindPortalControls() {
  const summaryBtn = document.getElementById('toggle-summary');
  const noteEl = document.getElementById('audit-note');
  if (summaryBtn && noteEl) {
    summaryBtn.addEventListener('click', () => {
      noteEl.hidden = !noteEl.hidden;
    });
  }
  const quoteBtn = document.getElementById('calc-quote');
  const quoteOut = document.getElementById('quote-out');
  if (quoteBtn && quoteOut) {
    quoteBtn.addEventListener('click', () => {
      const estimate = 12 * 19;
      quoteOut.textContent = `$${estimate}/mo`;
      quoteOut.setAttribute('data-state', 'calculated');
    });
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('DOMContentLoaded', bindPortalControls);
}
