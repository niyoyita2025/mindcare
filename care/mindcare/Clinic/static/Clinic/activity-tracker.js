(() => {
  const csrfForm = document.getElementById('activity-tracker-csrf');
  const clock = document.getElementById('activeTimeClock');
  if (!csrfForm || !clock) return;

  const endpoint = csrfForm.dataset.activityUrl;
  const csrfToken = csrfForm.querySelector('[name=csrfmiddlewaretoken]')?.value;
  if (!endpoint || !csrfToken) return;

  let lastActivityAt = Date.now();
  let lastHeartbeatAt = Date.now();
  let sessionSeconds = 0;
  let sessionActive = false;
  let requestInFlight = false;
  let queuedState = null;

  const formatDuration = (seconds) => {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const remainder = seconds % 60;
    return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`;
  };

  const paintClock = () => {
    let displayedSeconds = sessionSeconds;
    if (
      sessionActive &&
      document.visibilityState === 'visible' &&
      Date.now() - lastActivityAt <= 45_000
    ) {
      displayedSeconds += Math.max(0, Math.floor((Date.now() - lastHeartbeatAt) / 1000));
    }
    clock.textContent = formatDuration(displayedSeconds);
  };

  const sendHeartbeat = async (active) => {
    if (requestInFlight) {
      queuedState = active;
      return;
    }
    requestInFlight = true;
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken,
        },
        body: JSON.stringify({ active }),
      });
      if (!response.ok) return;
      const data = await response.json();
      sessionSeconds = Number(data.session_seconds) || 0;
      sessionActive = Boolean(data.active);
      lastHeartbeatAt = Date.now();
      paintClock();
    } catch (_) {
      // A later heartbeat will retry if the connection returns.
    } finally {
      requestInFlight = false;
      if (queuedState !== null) {
        const nextState = queuedState;
        queuedState = null;
        sendHeartbeat(nextState);
      }
    }
  };

  const recordInteraction = () => {
    lastActivityAt = Date.now();
  };

  ['pointerdown', 'keydown', 'scroll', 'touchstart', 'mousemove', 'click'].forEach((eventName) => {
    document.addEventListener(eventName, recordInteraction, { passive: true });
  });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      sendHeartbeat(false);
    } else {
      recordInteraction();
      sendHeartbeat(true);
    }
  });

  sendHeartbeat(true);
  window.setInterval(() => {
    const recentlyActive = Date.now() - lastActivityAt <= 45_000;
    sendHeartbeat(document.visibilityState === 'visible' && recentlyActive);
    paintClock();
  }, 30_000);
  window.setInterval(paintClock, 1000);
})();
