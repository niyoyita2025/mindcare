(function () {
  'use strict';
  var form = document.querySelector('.compose-form') || document.querySelector('.client-message-form');
  if (!form) return;
  var area = form.querySelector('textarea');
  var file = form.querySelector('input[type=file]');
  var isClient = form.classList.contains('client-message-form');

  function make(cls, icon, label, fn) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'ig-btn ' + cls;
    b.setAttribute('aria-label', label);
    b.title = label;
    b.innerHTML = '<i class="fa-solid ' + icon + '"></i>';
    b.addEventListener('click', fn);
    return b;
  }
  function recipientOk() {
    var s = form.querySelector('select[name=recipient]');
    if (s && !s.value) { alert('Choose a clinic professional first.'); return false; }
    return true;
  }
  function send() { if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
  function roomName() {
    var a = new Uint8Array(9);
    crypto.getRandomValues(a);
    return 'MindCare-' + Array.prototype.map.call(a, function (n) { return (n % 36).toString(36); }).join('') + Date.now().toString(36);
  }
  function call(video) {
    if (!recipientOk()) return;
    var url = 'https://meet.jit.si/' + roomName() + (video ? '' : '#config.startWithVideoMuted=true');
    area.value = (video ? '🎥 Video call' : '📞 Voice call') + ' — tap to join: ' + url;
    window.open(url, '_blank', 'noopener');
    send();
  }

  /* call buttons in the header */
  var tools = document.querySelector('.conversation-tools') || document.querySelector('.client-chat-history-panel .portal-panel-head');
  if (tools) {
    var wrap = document.createElement('div');
    wrap.className = 'ig-actions';
    wrap.appendChild(make('ig-call', 'fa-phone', 'Start a voice call', function () { call(false); }));
    wrap.appendChild(make('ig-video', 'fa-video', 'Start a video call', function () { call(true); }));
    tools.insertBefore(wrap, tools.firstChild);
  }

  /* voice notes */
  var rec = document.createElement('div');
  rec.className = 'ig-rec';
  rec.innerHTML = '<button type="button" class="ig-btn ig-rec-cancel" aria-label="Cancel recording"><i class="fa-solid fa-trash"></i></button><span class="ig-dot"></span><span class="ig-time">0:00</span><span class="ig-rec-label">Recording…</span><button type="button" class="ig-btn ig-rec-send" aria-label="Send voice message"><i class="fa-solid fa-paper-plane"></i></button>';
  form.appendChild(rec);
  var timeEl = rec.querySelector('.ig-time');
  var recorder, chunks, stream, timer, started, cancelled, kind;

  function pick() {
    var list = [['audio/webm;codecs=opus', 'webm'], ['audio/webm', 'webm'], ['audio/mp4', 'm4a'], ['audio/ogg;codecs=opus', 'ogg']];
    for (var i = 0; i < list.length; i++) if (MediaRecorder.isTypeSupported(list[i][0])) return list[i];
    return null;
  }
  function finish(discard) {
    cancelled = discard;
    if (recorder && recorder.state !== 'inactive') recorder.stop();
  }
  async function start() {
    if (!recipientOk()) return;
    if (!navigator.mediaDevices || !window.MediaRecorder) { alert('Voice messages are not supported in this browser.'); return; }
    kind = pick();
    if (!kind) { alert('Voice messages are not supported in this browser.'); return; }
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch (e) { alert('Allow microphone access to record a voice message.'); return; }
    chunks = []; cancelled = false;
    recorder = new MediaRecorder(stream, { mimeType: kind[0] });
    recorder.ondataavailable = function (ev) { if (ev.data && ev.data.size) chunks.push(ev.data); };
    recorder.onstop = function () {
      stream.getTracks().forEach(function (t) { t.stop(); });
      clearInterval(timer);
      form.classList.remove('is-recording');
      if (cancelled || !chunks.length) return;
      var f = new File(chunks, 'voice-note.' + kind[1], { type: kind[0].split(';')[0] });
      var dt = new DataTransfer();
      dt.items.add(f);
      file.files = dt.files;
      if (!area.value.trim()) area.value = '🎤 Voice message';
      send();
    };
    recorder.start();
    started = Date.now();
    timeEl.textContent = '0:00';
    form.classList.add('is-recording');
    timer = setInterval(function () {
      var s = Math.floor((Date.now() - started) / 1000);
      timeEl.textContent = Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
      if (s >= 300) finish(false);
    }, 250);
  }
  rec.querySelector('.ig-rec-cancel').addEventListener('click', function () { finish(true); });
  rec.querySelector('.ig-rec-send').addEventListener('click', function () { finish(false); });
  var mic = make('ig-mic', 'fa-microphone', 'Record a voice message', start);
  if (isClient) {
    var holder = form.querySelector('.client-attachment-field');
    (holder || form).appendChild(mic);
  } else {
    var sendBtn = form.querySelector('.send-button');
    sendBtn.parentNode.insertBefore(mic, sendBtn);
  }

  /* turn call invitations into a join card */
  var pattern = /https:\/\/meet\.jit\.si\/MindCare-[A-Za-z0-9]+(?:#\S*)?/;
  document.querySelectorAll('.message-content, .client-chat-message > div:not(.client-chat-heading):not(.client-chat-actions)').forEach(function (el) {
    var m = el.textContent.match(pattern);
    if (!m) return;
    var video = el.textContent.indexOf('🎥') !== -1;
    var card = document.createElement('div');
    card.className = 'ig-call-card';
    var icon = document.createElement('span');
    icon.className = 'ig-call-icon';
    icon.innerHTML = '<i class="fa-solid ' + (video ? 'fa-video' : 'fa-phone') + '"></i>';
    var text = document.createElement('span');
    text.className = 'ig-call-text';
    text.textContent = video ? 'Video call' : 'Voice call';
    var link = document.createElement('a');
    link.href = m[0]; link.target = '_blank'; link.rel = 'noopener'; link.textContent = 'Join';
    card.appendChild(icon); card.appendChild(text); card.appendChild(link);
    el.textContent = '';
    el.appendChild(card);
  });
})();
