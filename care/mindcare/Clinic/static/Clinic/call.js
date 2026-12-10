/* In-app voice and video calls (WebRTC). Signalling goes through /api/call/send/ and /api/call/poll/. */
(function () {
  'use strict';
  var csrfInput = document.querySelector('#activity-tracker-csrf input[name=csrfmiddlewaretoken]');
  if (!csrfInput || window.MindCareCall) return;

  var iceServers = [{ urls: 'stun:stun.l.google.com:19302' }];
  var st = null;          /* the current call, or null */
  var ui = null;
  var tone = null;
  var ringtoneUrl = null;
  var ringAudio = null;
  var baseTitle = document.title;
  var flash = null;

  function post(kind, to, data) {
    return fetch('/api/call/send/', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfInput.value },
      body: JSON.stringify({ kind: kind, to: to, data: data || {} })
    }).catch(function () {});
  }

  function post2(url, body) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfInput.value }, body: JSON.stringify(body) }).catch(function () {});
  }

  /* ---------- interface ---------- */
  function build() {
    if (ui) return ui;
    var style = document.createElement('style');
    style.textContent =
      '.mc-call{position:fixed;inset:0;z-index:99999;display:none;flex-direction:column;align-items:center;justify-content:center;background:#111;color:#fff;font-family:inherit}' +
      '.mc-call.on{display:flex}' +
      '.mc-remote{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#111}' +
      '.mc-local{position:absolute;right:16px;bottom:130px;width:120px;height:160px;object-fit:cover;border-radius:16px;border:2px solid rgba(255,255,255,.7);background:#222;transform:scaleX(-1)}' +
      '.mc-info{position:relative;text-align:center;padding:1rem;text-shadow:0 1px 6px rgba(0,0,0,.6)}' +
      '.mc-avatar{width:110px;height:110px;margin:0 auto 1rem;border-radius:50%;display:grid;place-items:center;font-size:2.8rem;font-weight:800;background:linear-gradient(135deg,#6A5CFF,#B13AFF 55%,#E4408E)}' +
      '.mc-call.ringing .mc-avatar{animation:mc-pulse 1.1s infinite}@keyframes mc-pulse{0%{box-shadow:0 0 0 0 rgba(177,58,255,.7)}100%{box-shadow:0 0 0 38px rgba(177,58,255,0)}}' +
      '.mc-name{font-size:1.5rem;font-weight:700}.mc-status{margin-top:.3rem;opacity:.85}' +
      '.mc-actions{position:absolute;bottom:36px;left:0;right:0;display:flex;justify-content:center;gap:1.2rem}' +
      '.mc-btn{width:62px;height:62px;border:0;border-radius:50%;display:grid;place-items:center;font-size:1.35rem;color:#fff;background:rgba(255,255,255,.2);cursor:pointer}' +
      '.mc-btn.off{background:#fff;color:#111}.mc-btn.red{background:#ED4956}.mc-btn.green{background:#2ECC71}' +
      '.mc-toast{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:99999;background:#262626;color:#fff;padding:.7rem 1.2rem;border-radius:999px;font-size:.9rem}';
    document.head.appendChild(style);
    var box = document.createElement('div');
    box.className = 'mc-call';
    box.innerHTML =
      '<video class="mc-remote" autoplay playsinline></video><video class="mc-local" autoplay playsinline muted></video>' +
      '<div class="mc-info"><div class="mc-avatar"></div><div class="mc-name"></div><div class="mc-status"></div></div>' +
      '<div class="mc-actions">' +
      '<button type="button" class="mc-btn mc-accept green" aria-label="Answer"><i class="fa-solid fa-phone"></i></button>' +
      '<button type="button" class="mc-btn mc-mute" aria-label="Mute microphone"><i class="fa-solid fa-microphone"></i></button>' +
      '<button type="button" class="mc-btn mc-cam" aria-label="Turn camera off"><i class="fa-solid fa-video"></i></button>' +
      '<button type="button" class="mc-btn mc-end red" aria-label="End call"><i class="fa-solid fa-phone-slash"></i></button>' +
      '</div>';
    document.body.appendChild(box);
    ui = {
      box: box, remote: box.querySelector('.mc-remote'), local: box.querySelector('.mc-local'),
      avatar: box.querySelector('.mc-avatar'), name: box.querySelector('.mc-name'), status: box.querySelector('.mc-status'),
      accept: box.querySelector('.mc-accept'), mute: box.querySelector('.mc-mute'), cam: box.querySelector('.mc-cam'), end: box.querySelector('.mc-end')
    };
    ui.accept.addEventListener('click', accept);
    ui.end.addEventListener('click', function () { hangup(); });
    ui.mute.addEventListener('click', function () { toggle('audio', ui.mute); });
    ui.cam.addEventListener('click', function () { toggle('video', ui.cam); });
    return ui;
  }
  function toast(text) {
    var t = document.createElement('div');
    t.className = 'mc-toast';
    t.textContent = text;
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 3500);
  }
  function show(status, incoming) {
    var u = build();
    u.name.textContent = st.name || 'Call';
    u.avatar.textContent = (st.name || '?').charAt(0).toUpperCase();
    u.status.textContent = status;
    u.box.classList.add('on');
    u.accept.style.display = incoming ? '' : 'none';
    u.mute.style.display = u.cam.style.display = incoming ? 'none' : '';
    if (!st.video) u.cam.style.display = 'none';
    u.avatar.style.display = (st.video && st.connected) ? 'none' : '';
    u.local.style.display = (!incoming && st.video) ? '' : 'none';
  }
  function toggle(type, btn) {
    if (!st || !st.local) return;
    st.local.getTracks().forEach(function (t) { if (t.kind === type) { t.enabled = !t.enabled; btn.classList.toggle('off', !t.enabled); } });
  }

  /* ---------- ringing ---------- */
  function beepLoop() {
    var beep = function () {
      try {
        var ctx = ring.ctx || (ring.ctx = new (window.AudioContext || window.webkitAudioContext)());
        if (ctx.state === 'suspended') ctx.resume();
        [0, 0.35].forEach(function (d) {
          var o = ctx.createOscillator(), g = ctx.createGain();
          o.frequency.value = 520; g.gain.value = 0.08;
          o.connect(g); g.connect(ctx.destination);
          o.start(ctx.currentTime + d); o.stop(ctx.currentTime + d + 0.25);
        });
      } catch (e) {}
    };
    beep();
    tone = setInterval(beep, 1800);
  }
  function ring(on, name) {
    clearInterval(tone); clearInterval(flash);
    if (ringAudio) { try { ringAudio.pause(); ringAudio.currentTime = 0; } catch (e) {} }
    document.title = baseTitle;
    if (ui) ui.box.classList.toggle('ringing', !!on);
    if (!on) { if (navigator.vibrate) navigator.vibrate(0); return; }
    var on1 = false;
    flash = setInterval(function () { document.title = (on1 = !on1) ? '📞 ' + (name || 'Incoming call') : baseTitle; }, 800);
    if (navigator.vibrate) navigator.vibrate([400, 250, 400, 250, 400]);
    try {
      if (window.Notification && Notification.permission === 'granted' && document.hidden) new Notification('Incoming call', { body: (name || 'Someone') + ' is calling you', tag: 'mindcare-call' });
    } catch (e) {}
    if (ringtoneUrl) {
      if (!ringAudio || ringAudio.dataset.src !== ringtoneUrl) { ringAudio = new Audio(ringtoneUrl); ringAudio.dataset.src = ringtoneUrl; ringAudio.loop = true; }
      var p = ringAudio.play();
      if (p && p.catch) p.catch(beepLoop);
    } else {
      beepLoop();
    }
  }
  /* browsers only allow sound after the person has touched the page once, so unlock it early */
  function unlock() {
    document.removeEventListener('pointerdown', unlock, true);
    document.removeEventListener('keydown', unlock, true);
    try {
      var ctx = ring.ctx || (ring.ctx = new (window.AudioContext || window.webkitAudioContext)());
      if (ctx.state === 'suspended') ctx.resume();
    } catch (e) {}
    if (ringtoneUrl) {
      ringAudio = new Audio(ringtoneUrl); ringAudio.dataset.src = ringtoneUrl; ringAudio.loop = true; ringAudio.muted = true;
      var p = ringAudio.play();
      if (p && p.then) p.then(function () { ringAudio.pause(); ringAudio.currentTime = 0; ringAudio.muted = false; }).catch(function () { ringAudio.muted = false; });
    }
    try { if (window.Notification && Notification.permission === 'default') Notification.requestPermission(); } catch (e) {}
  }
  document.addEventListener('pointerdown', unlock, true);
  document.addEventListener('keydown', unlock, true);

  /* ---------- WebRTC ---------- */
  function media(video) {
    return navigator.mediaDevices.getUserMedia({ audio: true, video: video ? { facingMode: 'user' } : false });
  }
  function makePeer() {
    var pc = new RTCPeerConnection({ iceServers: iceServers });
    st.pc = pc; st.queue = [];
    st.local.getTracks().forEach(function (t) { pc.addTrack(t, st.local); });
    pc.onicecandidate = function (e) { if (e.candidate && st) post('ice', st.peer, { candidate: e.candidate }); };
    pc.ontrack = function (e) { build().remote.srcObject = e.streams[0]; };
    pc.onconnectionstatechange = function () {
      if (!st) return;
      if (pc.connectionState === 'connected') {
        st.connected = true; st.since = Date.now(); clearTimeout(st.ringTimer);
        build().local.style.display = st.video ? '' : 'none';
        show('Connected', false);
        clearInterval(st.clock);
        st.clock = setInterval(function () {
          var s = Math.floor((Date.now() - st.since) / 1000);
          ui.status.textContent = Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
        }, 500);
      } else if (pc.connectionState === 'failed' || pc.connectionState === 'closed') {
        cleanup('Call ended');
      } else if (pc.connectionState === 'disconnected') {
        st.dropTimer = setTimeout(function () { if (st && pc.connectionState !== 'connected') cleanup('Connection lost'); }, 8000);
      }
    };
    return pc;
  }
  function flush() {
    var q = st.queue; st.queue = [];
    q.forEach(function (c) { st.pc.addIceCandidate(c).catch(function () {}); });
  }
  function cleanup(message) {
    if (!st) return;
    var s = st; st = null;
    ring(false);
    clearTimeout(s.ringTimer); clearTimeout(s.dropTimer); clearInterval(s.clock);
    if (s.pc) { try { s.pc.close(); } catch (e) {} }
    if (s.local) s.local.getTracks().forEach(function (t) { t.stop(); });
    if (s.role === 'caller') {
      post2('/api/call/log/', { to: s.peer, video: s.video, outcome: s.connected ? 'completed' : (s.declined ? 'declined' : 'missed'), seconds: s.since ? Math.round((Date.now() - s.since) / 1000) : 0 });
    }
    if (ui) { ui.box.classList.remove('on'); ui.remote.srcObject = null; ui.local.srcObject = null; ui.mute.classList.remove('off'); ui.cam.classList.remove('off'); }
    if (message) toast(message);
  }
  function hangup(silent) {
    if (!st) return;
    var kind = (st.role === 'callee' && !st.accepted) ? 'decline' : 'end';
    post(kind, st.peer, {});
    cleanup(silent ? '' : 'Call ended');
  }

  async function start(to, video, name) {
    if (st) { toast('You are already in a call.'); return; }
    if (!navigator.mediaDevices || !window.RTCPeerConnection) { alert('Calls are not supported in this browser.'); return; }
    var stream;
    try { stream = await media(video); }
    catch (e) { alert('Allow microphone' + (video ? ' and camera' : '') + ' access to make a call.'); return; }
    st = { peer: Number(to), name: name || '', video: !!video, role: 'caller', local: stream };
    build().local.srcObject = stream;
    ui.local.style.display = video ? '' : 'none';
    show('Calling…', false);
    post('invite', to, { video: !!video });
    st.ringTimer = setTimeout(function () { if (st && !st.connected) { post('end', st.peer, {}); cleanup('No answer'); } }, 45000);
  }
  async function accept() {
    if (!st || st.role !== 'callee' || st.accepted) return;
    ring(false);
    try { st.local = await media(st.video); }
    catch (e) { alert('Allow microphone' + (st.video ? ' and camera' : '') + ' access to answer.'); hangup(true); return; }
    st.accepted = true;
    build().local.srcObject = st.local;
    ui.local.style.display = st.video ? '' : 'none';
    makePeer();
    show('Connecting…', false);
    post('accept', st.peer, {});
  }

  async function handle(sig) {
    var k = sig.kind;
    if (k === 'invite') {
      if (sig.age > 40) return;
      if (st) { post('busy', sig.from, {}); return; }
      st = { peer: sig.from, name: sig.name, video: !!sig.data.video, role: 'callee' };
      show('Incoming ' + (st.video ? 'video' : 'voice') + ' call', true);
      ring(true, sig.name);
      st.ringTimer = setTimeout(function () { if (st && !st.accepted) cleanup('Missed call from ' + sig.name); }, 45000);
      return;
    }
    if (st && st.role === 'caller' && k === 'accept' && !st.pc) st.peer = sig.from;
    if (!st || sig.from !== st.peer) return;
    if (k === 'decline') { st.declined = true; cleanup(st.name + ' declined the call'); }
    else if (k === 'busy') cleanup(st.name + ' is on another call');
    else if (k === 'end') cleanup(st.accepted || st.connected ? 'Call ended' : 'Missed call from ' + st.name);
    else if (k === 'accept' && st.role === 'caller') {
      clearTimeout(st.ringTimer);
      show('Connecting…', false);
      var pc = makePeer();
      var offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      post('offer', st.peer, { sdp: pc.localDescription });
    } else if (k === 'offer' && st.pc) {
      await st.pc.setRemoteDescription(sig.data.sdp);
      flush();
      var answer = await st.pc.createAnswer();
      await st.pc.setLocalDescription(answer);
      post('answer', st.peer, { sdp: st.pc.localDescription });
    } else if (k === 'answer' && st.pc) {
      await st.pc.setRemoteDescription(sig.data.sdp);
      flush();
    } else if (k === 'ice' && sig.data.candidate) {
      if (st.pc && st.pc.remoteDescription) st.pc.addIceCandidate(sig.data.candidate).catch(function () {});
      else if (st.queue) st.queue.push(sig.data.candidate);
      else (st.early = st.early || []).push(sig.data.candidate);
    }
  }

  /* ---------- polling ---------- */
  var busy = false;
  async function poll() {
    if (busy) return;
    busy = true;
    try {
      var r = await fetch('/api/call/poll/', { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      if (r.ok) {
        var data = await r.json();
        if (data.ice && data.ice.length) iceServers = data.ice;
        ringtoneUrl = data.ringtone || null;
        for (var i = 0; i < data.signals.length; i++) await handle(data.signals[i]);
      }
    } catch (e) { if (window.console) console.error('call poll', e); }
    busy = false;
  }
  (function loop() {
    poll().then(function () {
      setTimeout(loop, st ? 700 : (document.hidden ? 6000 : 2000));
    });
  })();
  window.addEventListener('beforeunload', function () { if (st) post('end', st.peer, {}); });

  /* ---------- online dot / last seen ---------- */
  (function presence() {
    var chatForm = document.querySelector('.compose-form') || document.querySelector('.client-message-form');
    var threads = document.querySelectorAll('.thread-item[href]');
    var contacts = document.querySelectorAll('.cm-contact[data-uid]');
    if (!chatForm && !threads.length) return;
    var css = document.createElement('style');
    css.textContent =
      '.pres-line{display:inline-flex;align-items:center;gap:.35rem;font-size:.76rem;opacity:.85}' +
      '.pres-dot{width:9px;height:9px;border-radius:50%;background:#9aa0a6;display:inline-block;flex:0 0 9px}' +
      '.pres-line.on{color:#1f9d55;opacity:1;font-weight:600}.pres-line.on .pres-dot{background:#2ECC71;box-shadow:0 0 0 3px rgba(46,204,113,.25)}' +
      '.thread-item .thread-avatar{position:relative}' +
      '.thread-item.is-online .thread-avatar::after{content:"";position:absolute;right:-1px;bottom:-1px;width:12px;height:12px;border-radius:50%;background:#2ECC71;border:2px solid #fff}';
    document.head.appendChild(css);
    var line = document.createElement('span');
    line.className = 'pres-line';
    line.innerHTML = '<i class="pres-dot"></i><span class="pres-text"></span>';
    var host = document.querySelector('.contact-details') || document.querySelector('.client-chat-history-panel .portal-panel-head > div');
    if (host && chatForm) {
      var old = host.querySelector('span'); /* "Client conversation" caption */
      if (old && host.classList.contains('contact-details')) old.style.display = 'none';
      host.appendChild(line);
      line.style.display = 'flex';
    }
    var data = {};
    function ago(iso) {
      if (!iso) return 'Last seen a while ago';
      var d = new Date(iso), diff = (Date.now() - d.getTime()) / 1000;
      if (diff < 60) return 'Last seen just now';
      if (diff < 3600) return 'Last seen ' + Math.floor(diff / 60) + ' min ago';
      var hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
      var today = new Date(); today.setHours(0, 0, 0, 0);
      if (d >= today) return 'Last seen today at ' + hm;
      var yest = new Date(today.getTime() - 86400000);
      if (d >= yest) return 'Last seen yesterday at ' + hm;
      return 'Last seen ' + d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ' at ' + hm;
    }
    function currentId() {
      var f = chatForm && chatForm.querySelector('[name=recipient]');
      return f ? String(f.value || '') : '';
    }
    function paint() {
      var id = currentId(), p = data[id];
      if (host && chatForm) {
        line.classList.toggle('on', !!(p && p.online));
        line.querySelector('.pres-text').textContent = !id ? '' : (p ? (p.online ? 'Online' : ago(p.last_seen)) : '');
      }
      threads.forEach(function (a) {
        var m = a.getAttribute('href').match(/(\d+)\/?$/);
        var q = m && data[m[1]];
        a.classList.toggle('is-online', !!(q && q.online));
      });
      var online = 0;
      contacts.forEach(function (c) {
        var q = data[c.getAttribute('data-uid')], on = !!(q && q.online);
        c.classList.toggle('is-online', on);
        var sm = c.querySelector('small');
        if (sm) sm.textContent = on ? 'Online' : (q ? ago(q.last_seen).replace('Last seen ', 'Seen ') : 'Clinic professional');
        if (on) online++;
      });
      threads.forEach(function (a) { if (a.classList.contains('is-online')) online++; });
      var box = document.getElementById('cm-online');
      if (box) box.textContent = online;
    }
    function refresh() {
      var ids = [];
      var cid = currentId();
      if (cid) ids.push(cid);
      threads.forEach(function (a) { var m = a.getAttribute('href').match(/(\d+)\/?$/); if (m) ids.push(m[1]); });
      contacts.forEach(function (c) { ids.push(c.getAttribute('data-uid')); });
      if (!ids.length) return;
      fetch('/api/presence/?ids=' + ids.join(','), { credentials: 'same-origin', headers: { Accept: 'application/json' } })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { if (j && j.people) { data = j.people; paint(); } })
        .catch(function () {});
    }
    var sel = chatForm && chatForm.querySelector('select[name=recipient]');
    if (sel) sel.addEventListener('change', function () { refresh(); });
    refresh();
    setInterval(function () { if (!document.hidden) refresh(); }, 20000);
    setInterval(paint, 30000);
  })();

  window.MindCareCall = { start: start, active: function () { return !!st; } };
})();
