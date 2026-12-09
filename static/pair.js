'use strict';
document.getElementById('pair-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = document.getElementById('pair-submit');
  const error = document.getElementById('pair-error');
  button.disabled = true; error.textContent = '';
  try {
    const response = await fetch('/api/pair', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json','X-Deck-Request':'1'}, body:JSON.stringify({pin:document.getElementById('pin').value.trim()})});
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.message || 'Pairing failed. Try again.');
    location.replace('/');
  } catch (failure) { error.textContent = failure.message || 'Cannot reach your PC.'; }
  finally { button.disabled = false; }
});
