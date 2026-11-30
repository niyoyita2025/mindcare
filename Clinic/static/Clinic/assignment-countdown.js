(() => {
  const format = (seconds) => {
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;
    return `${days ? `${days}d ` : ''}${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  };
  const update = () => {
    document.querySelectorAll('[data-countdown-target]').forEach((timer) => {
      const target = Date.parse(timer.dataset.countdownTarget);
      if (!Number.isFinite(target)) return;
      const remaining = Math.ceil((target - Date.now()) / 1000);
      if (remaining > 0) {
        timer.textContent = `${timer.dataset.countdownKind === 'start' ? 'Starts in' : 'Time left'}: ${format(remaining)}`;
        return;
      }
      if (timer.dataset.countdownKind === 'start') {
        timer.textContent = 'Available now';
        const key = `assignment-started-${timer.dataset.countdownTarget}`;
        if (!sessionStorage.getItem(key)) { sessionStorage.setItem(key, '1'); window.location.reload(); }
        return;
      }
      timer.textContent = 'Closed';
      const card = timer.closest('[data-assignment-card]');
      if (!card) return;
      const badge = card.querySelector('[data-assignment-status]');
      if (badge) badge.textContent = 'Closed';
      const form = card.querySelector('.assignment-submit-form');
      if (form) {
        form.querySelectorAll('textarea, input, button').forEach((field) => { field.disabled = true; });
        if (!form.querySelector('.assignment-closed-notice')) {
          const notice = document.createElement('p');
          notice.className = 'assignment-closed-notice';
          notice.textContent = 'The deadline has passed. Submissions are closed.';
          form.prepend(notice);
        }
      }
    });
  };
  update();
  window.setInterval(update, 1000);
})();
