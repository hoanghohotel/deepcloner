export function mountBillingCalculator() {
  const qtyEl = document.getElementById('qty');
  const tierEl = document.getElementById('tier');
  const submitBtn = document.getElementById('calc-submit');
  const errEl = document.getElementById('calc-error');
  const totalEl = document.getElementById('calc-total');
  const toggleBtn = document.getElementById('toggle-tax');
  const taxNote = document.getElementById('tax-note');

  if (submitBtn && qtyEl && tierEl && errEl && totalEl) {
    submitBtn.addEventListener('click', () => {
      const qty = Number(qtyEl.value);
      if (!Number.isInteger(qty) || qty < 1) {
        errEl.textContent = 'Quantity must be a positive whole number.';
        errEl.hidden = false;
        errEl.setAttribute('data-state', 'error');
        totalEl.textContent = 'Total: invalid';
        totalEl.setAttribute('data-state', 'invalid');
        return;
      }
      errEl.hidden = true;
      errEl.textContent = '';
      errEl.removeAttribute('data-state');
      const unit = tierEl.value === 'enterprise' ? 60 : 25;
      totalEl.textContent = `Total: $${qty * unit}`;
      totalEl.setAttribute('data-state', 'calculated');
    });
  }

  if (toggleBtn && taxNote) {
    toggleBtn.addEventListener('click', () => {
      taxNote.hidden = !taxNote.hidden;
    });
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('DOMContentLoaded', mountBillingCalculator);
}
