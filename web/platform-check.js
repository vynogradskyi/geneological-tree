/* Temporary platform POC: with ?platform-check=1 a small panel calls the Cloud Run API once per click.
   Without the flag it does nothing (no DOM changes, no requests). No Firebase SDK, config, sign-in or data here. */
(() => {
  const API_URL = 'https://platform-api-665326195787.europe-west1.run.app';
  if (new URLSearchParams(window.location.search).get('platform-check') !== '1') return;

  function mount() {
    const panel = document.createElement('section');
    panel.id = 'platform-check';
    panel.setAttribute('aria-label', 'Проверка backend');
    panel.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:2147483000;max-width:calc(100vw - 16px);'
      + 'box-sizing:border-box;padding:8px 10px;background:#fff;color:#222;border:1px solid #888;border-radius:8px;'
      + 'font:13px/1.35 system-ui,sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.2)';
    const button = document.createElement('button');
    button.type = 'button';
    button.id = 'platform-check-run';
    button.textContent = 'Проверить backend';
    button.style.cssText = 'font:inherit;padding:4px 10px;cursor:pointer';
    const result = document.createElement('output');
    result.id = 'platform-check-result';
    result.setAttribute('aria-live', 'polite');
    result.style.cssText = 'display:block;margin-top:6px;overflow-wrap:anywhere';
    panel.append(button, result);
    document.body.append(panel);

    button.addEventListener('click', async () => {
      button.disabled = true;
      result.textContent = 'Запрос…';
      try {
        const response = await fetch(API_URL + '/v1/poc/phrase', { mode: 'cors', credentials: 'omit', cache: 'no-store' });
        if (response.status === 404) throw new Error('API ответил 404: фраза не задана или проверка выключена.');
        if (!response.ok) throw new Error('API ответил ошибкой HTTP ' + response.status + '.');
        const body = await response.json();
        const at = body.updatedAt ? new Date(body.updatedAt).toLocaleString() : '—';
        result.textContent = String(body.phrase) + ' · обновлено ' + at;
      } catch (error) {
        result.textContent = error instanceof TypeError
          ? 'Нет ответа от API: сеть недоступна или запрос заблокирован CORS.'
          : error.message;
      } finally {
        button.disabled = false;
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, { once: true });
  else mount();
})();
