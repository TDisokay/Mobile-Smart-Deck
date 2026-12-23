'use strict';
const byId = id => document.getElementById(id);
byId('refresh-deck').addEventListener('click', () => {
  location.reload();
});
document.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button || button.disabled || !button.animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  button.getAnimations().forEach(animation => animation.cancel());
  button.animate([
    {transform:'scale(0.95)'},
    {transform:'scale(1.025)', offset:0.65},
    {transform:'scale(1)'}
  ], {duration:240, easing:'ease-out'});
});
let feedbackTimer;
const feedback = (message, error = false) => {
  clearTimeout(feedbackTimer);
  byId('feedback').hidden = !error;
  if (!error) return;
  byId('feedback').textContent = message;
  byId('feedback').classList.toggle('error', error);
  feedbackTimer = setTimeout(() => { byId('feedback').hidden = true; }, 5000);
};
let socket;
let dragging = false;
let lastUpdate = 0;
let lastMedia = {};
let lastAudio = {};
let volumeDragging = false;
let lastReconnect = 0;
let checkingSession = false;
let powerToken = null;
let powerRequest = 0;
let powerTrigger = null;
let steamGames = [];
let steamLoading = false;
let steamLoaded = false;
let outputEditing = false;
let outputPending = false;
function setDisabled(control, disabled) {
  if (control.disabled !== disabled) control.disabled = disabled;
}
function controlsReady(ready) {
  document.querySelectorAll('[data-action], [data-power], #power-confirm').forEach(control => { setDisabled(control, !ready); });
  if (ready) {
    mediaEnabled(Boolean(lastMedia.has_media));
    audioEnabled(Boolean(lastAudio.available));

  } else {
    byId('seek').disabled = true;
    audioEnabled(false);
  }
}
function audioEnabled(enabled) {
  ['volume', 'audio-mute'].forEach(id => { setDisabled(byId(id), !enabled); });
  setDisabled(byId('audio-output'), !enabled || outputPending);
  if (!enabled) closeOutputs();
}
function renderOutputs() {
  if (outputEditing || outputPending) return;
  const trigger = byId('audio-output');
  const list = byId('audio-output-list');
  if (!lastAudio.available) {
    if (lastAudio.available === false) byId('audio-output-name').textContent = 'No audio output';
    return;
  }
  const devices = [...lastAudio.devices].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
  const selected = devices.find(device => device.id === lastAudio.output);
  byId('audio-output-name').textContent = selected?.name || 'Choose audio output';
  trigger.title = selected?.name || 'Choose audio output';
  const signature = JSON.stringify(devices);
  if (list.dataset.devices !== signature) {
    list.replaceChildren(...devices.map(device => {
      const option = document.createElement('button');
      option.type = 'button';
      option.className = 'output-option';
      option.setAttribute('role', 'option');
      option.dataset.device = device.id;
      option.textContent = device.name;
      option.addEventListener('click', () => chooseOutput(device.id, device.name));
      return option;
    }));
    list.dataset.devices = signature;
  }
  list.querySelectorAll('[role="option"]').forEach(option => {
    const selected = option.dataset.device === lastAudio.output;
    option.setAttribute('aria-selected', String(selected));
    option.tabIndex = selected ? 0 : -1;
  });
}
function closeOutputs(focus = false) {
  outputEditing = false;
  byId('audio-output-list').hidden = true;
  byId('audio-output').setAttribute('aria-expanded', 'false');
  renderOutputs();
  if (focus && !byId('audio-output').disabled) byId('audio-output').focus();
}
function openOutputs() {
  if (byId('audio-output').disabled) return;
  renderOutputs();
  const list = byId('audio-output-list');
  if (!list.children.length) return;
  outputEditing = true;
  list.hidden = false;
  byId('audio-output').setAttribute('aria-expanded', 'true');
  const selected = list.querySelector('[aria-selected="true"]') || list.firstElementChild;
  selected.focus({preventScroll:true});
}
async function chooseOutput(device, name) {
  if (outputPending || !socket?.connected) return;
  closeOutputs();
  if (device === lastAudio.output) { byId('audio-output').focus(); return; }
  outputPending = true;
  byId('audio-output-name').textContent = name;
  byId('audio-output').setAttribute('aria-busy', 'true');
  audioEnabled(Boolean(lastAudio.available));
  try {
    const result = await sendCommand('audio_output', {device});
    if (result?.audio) lastAudio = result.audio;
  } finally {
    outputPending = false;
    byId('audio-output').removeAttribute('aria-busy');
    renderOutputs();
    audioEnabled(Boolean(lastAudio.available) && Boolean(socket?.connected) && Date.now() - lastUpdate < 10000);
    if (socket?.connected) socket.emit('sync_state');
  }
}
async function checkSession() {
  if (checkingSession) return;
  checkingSession = true;
  try {
    const response = await fetch('/api/session', {cache:'no-store', credentials:'same-origin'});
    if (response.ok && !(await response.json()).paired) location.replace('/');
  } catch (_) { /* Retry when the PC is reachable again. */ }
  finally { checkingSession = false; }
}
function recoverConnection() {
  if (!socket || !navigator.onLine || document.hidden) return;
  if (Date.now() - lastReconnect < 5000) return;
  lastReconnect = Date.now();
  checkSession();
  if (!socket.connected) socket.connect();
  else if (lastUpdate && Date.now() - lastUpdate > 10000) {
    socket.disconnect();
    socket.connect();
  } else socket.emit('sync_state');
}
controlsReady(false);
function sendCommand(action, extra = {}, quiet = false) {
  if (!socket?.connected || Date.now() - lastUpdate > 10000) { recoverConnection(); return Promise.resolve(null); }
  // Never queue commands for replay after reconnecting.
  return new Promise(resolve => socket.timeout(6000).emit('button_pressed', {action, ...extra}, (error, result) => {
    if (!quiet && error) feedback('No response from the PC. Check the connection.', true);
    else if (!quiet && !result?.ok) feedback(result?.message || 'Command failed.', true);
    else if (!quiet) feedback('');
    resolve(!error && result?.ok ? result : null);
  }));
}
function closePower(cancel = true) {
  powerRequest++;
  powerToken = null;
  const wasOpen = !byId('power-confirmation').hidden;
  byId('power-confirmation').hidden = true;
  if (cancel && wasOpen) sendCommand('power_cancel');
  if (wasOpen) powerTrigger?.focus();
}
document.querySelectorAll('[data-power]').forEach(button => button.addEventListener('click', async () => {
  const version = ++powerRequest;
  const result = await sendCommand('power_prepare', {operation:button.dataset.power});
  if (!result || version !== powerRequest) return;
  powerToken = result.token;
  powerTrigger = button;
  byId('power-title').textContent = result.title;
  byId('power-message').textContent = result.message;
  byId('power-confirm').textContent = result.title;
  byId('power-confirm').dataset.powerAction = button.dataset.power;
  byId('power-confirmation').hidden = false;
  byId('power-cancel').focus();
}));
byId('power-cancel').addEventListener('click', () => closePower());
byId('power-confirmation').addEventListener('click', event => { if (event.target === byId('power-confirmation')) closePower(); });
byId('power-confirm').addEventListener('click', () => {
  if (!powerToken) return;
  const token = powerToken;
  closePower(false);
  sendCommand('power_execute', {token});
});
document.addEventListener('keydown', event => {
  if (byId('power-confirmation').hidden) return;
  if (event.key === 'Escape') { event.preventDefault(); closePower(); }
  if (event.key === 'Tab') {
    event.preventDefault();
    const next = document.activeElement === byId('power-cancel') ? byId('power-confirm') : byId('power-cancel');
    next.focus();
  }
});
function formatTime(seconds) {
  seconds = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
function mediaEnabled(enabled) {
  document.querySelectorAll('[data-action^="media_"]').forEach(button => { button.disabled = !enabled; });
  byId('seek').disabled = !enabled || !lastMedia.can_seek || !lastMedia.track_dur;
}
document.querySelectorAll('[data-action]').forEach(button => button.addEventListener('click', () => sendCommand(button.dataset.action)));
document.querySelectorAll('[data-page]').forEach(button => button.addEventListener('click', () => {
  closePower();
  closeOutputs();
  document.querySelectorAll('[data-page]').forEach(tab => {
    const active = tab === button;
    tab.classList.toggle('active', active);
    tab.setAttribute('aria-pressed', String(active));
    byId(tab.dataset.page).hidden = !active;
    byId(tab.dataset.page).classList.toggle('active', active);
  });
  if (button.dataset.page === 'steam') loadSteam();
  if (button.dataset.page === 'obs') updateObs();
}));
let obsBusy = false;
async function updateObs(action = 'obs_status', extra = {}) {
  if (obsBusy || byId('obs').hidden || document.hidden) return;
  obsBusy = true;
  try {
    const result = await sendCommand(action, extra, action === 'obs_status');
    const state = result?.obs;
    const status = byId('obs-status');
    status.dataset.recording = String(Boolean(state?.active && !state.paused));
    status.textContent = !state ? 'OBS unavailable. Launch OBS from Apps to reconnect.'
      : !state.active ? 'Ready to record'
      : `${state.paused ? 'Paused' : 'Recording'} ? ${state.time}`;
    document.querySelectorAll('[data-obs]').forEach(button => {
      const command = button.dataset.obs;
      button.disabled = !state || (command === 'obs_start' ? state.active :
        !state.active || (command === 'obs_pause' && state.paused) ||
        (command === 'obs_resume' && !state.paused));
    });
    const scenes = byId('obs-scenes');
    byId('obs-scenes-panel').hidden = !state?.scenes.length;
    const sceneKey = JSON.stringify([state?.scene, state?.scenes]);
    if (scenes.dataset.state !== sceneKey) {
      scenes.dataset.state = sceneKey;
      scenes.replaceChildren(...(state?.scenes || []).map(name => {
        const button = document.createElement('button');
        button.className = 'button disc-btn';
        const label = document.createElement('strong');
        label.textContent = name;
        button.append(label);
        button.setAttribute('aria-pressed', String(name === state.scene));
        button.addEventListener('click', () => updateObs('obs_scene', { scene: name }));
        return button;
      }));
    }
  } finally {
    obsBusy = false;
  }
}
document.querySelectorAll('[data-obs]').forEach(button => {
  button.addEventListener('click', () => {
    if (button.dataset.obs === 'obs_stop' && !window.confirm('Stop and save this recording?')) return;
    updateObs(button.dataset.obs);
  });
});
setInterval(updateObs, 3000);
function renderSteam() {
  const query = byId('steam-search').value.trim().toLocaleLowerCase();
  const games = steamGames.filter(game => game.name.toLocaleLowerCase().includes(query));
  byId('steam-count').textContent = `${games.length} / ${steamGames.length} installed`;
  byId('steam-games').replaceChildren(...games.map(game => {
    const card = document.createElement('article'); card.className = 'steam-card';
    const cover = document.createElement('div'); cover.className = 'steam-cover';
    const image = document.createElement('img'); image.src = game.art; image.alt = ''; image.loading = 'lazy';
    if (game.art.startsWith('/static/')) cover.classList.add('placeholder');
    image.addEventListener('error', () => { if (!cover.classList.contains('placeholder')) { cover.classList.add('placeholder'); image.src = '/static/icons/steam.png'; } });
    cover.append(image);
    const name = document.createElement('h3'); name.textContent = game.name;
    const launch = document.createElement('button'); launch.className = 'button play'; launch.textContent = 'Play';
    launch.dataset.action = 'steam_launch'; launch.setAttribute('aria-label', `Play ${game.name}`);
    launch.disabled = !socket?.connected || Date.now() - lastUpdate > 10000;
    launch.addEventListener('click', async () => {
      launch.disabled = true;
      await sendCommand('steam_launch', {appid:game.appid});
      launch.disabled = !socket?.connected;
    });
    card.append(cover, name, launch); return card;
  }));
  byId('steam-status').hidden = games.length > 0;
  if (!games.length) byId('steam-status').textContent = steamGames.length ? 'No games match your search.' : 'No installed Steam games found. Install a game in Steam, then refresh.';
}
async function loadSteam() {
  if (steamLoading) return;
  steamLoading = true;
  if (!steamLoaded) { byId('steam-status').textContent = 'Loading installed games...'; byId('steam-status').hidden = false; }
  try {
    const response = await fetch('/api/steam/games', {cache:'no-store', credentials:'same-origin'});
    if (response.status === 401) { location.replace('/'); return; }
    if (!response.ok) throw new Error('Steam library could not be loaded. Try Refresh.');
    const data = await response.json(); steamGames = data.games; steamLoaded = true; renderSteam();
    if (!data.installed) { byId('steam-status').hidden = false; byId('steam-status').textContent = 'Steam was not found on this PC.'; }
  } catch (error) {
    byId('steam-status').hidden = false;
    byId('steam-status').textContent = 'Cannot reach the Steam library. Check the PC connection and try Refresh.';
  } finally { steamLoading = false; }
}
byId('steam-search').addEventListener('input', renderSteam);
byId('seek').addEventListener('input', () => { dragging = true; byId('time-current').textContent = formatTime(byId('seek').value); });
byId('seek').addEventListener('change', () => { sendCommand('media_seek', {position: Number(byId('seek').value)}); dragging = false; });
byId('seek').addEventListener('pointercancel', () => { dragging = false; });
document.addEventListener('visibilitychange', () => { if (document.hidden) { closePower(); closeOutputs(); } });
document.addEventListener('visibilitychange', () => { if (!document.hidden) recoverConnection(); });
window.addEventListener('online', recoverConnection);
window.addEventListener('pageshow', recoverConnection);
window.addEventListener('offline', () => {
  closePower(false);
  controlsReady(false);
  byId('connection').textContent = 'Offline';
  byId('connection').classList.remove('connected');
});
byId('volume').addEventListener('input', () => {
  volumeDragging = true;
  byId('volume-value').textContent = `${byId('volume').value}%`;
});
byId('volume').addEventListener('change', () => {
  sendCommand('audio_volume', {volume:Number(byId('volume').value)});
  volumeDragging = false;
});
byId('volume').addEventListener('pointercancel', () => { volumeDragging = false; });
byId('audio-mute').addEventListener('click', () => sendCommand('audio_mute', {muted:!lastAudio.muted}));
byId('audio-output').addEventListener('click', () => {
  if (outputEditing) closeOutputs(); else openOutputs();
});
byId('audio-output').addEventListener('keydown', event => {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); openOutputs(); }
});
byId('audio-output-control').addEventListener('keydown', event => {
  if (!outputEditing) return;
  if (event.key === 'Escape') { event.preventDefault(); closeOutputs(true); }
  if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
    event.preventDefault();
    const options = [...byId('audio-output-list').children];
    const current = options.indexOf(document.activeElement);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1 : (current + (event.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
    options[next]?.focus();
  }
});
document.addEventListener('pointerdown', event => {
  if (outputEditing && !byId('audio-output-control').contains(event.target)) closeOutputs();
});
byId('audio-output-control').addEventListener('focusout', event => {
  if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) closeOutputs();
});
function clock() {
  const now = new Date();
  byId('clock').textContent = now.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
  byId('date').textContent = now.toLocaleDateString([], {weekday:'short', month:'short', day:'numeric'});
}
clock(); setInterval(clock, 1000);
if (typeof io === 'undefined') feedback('The connection library could not load. Refresh the page.', true);
else {
  socket = io({reconnection:true, reconnectionAttempts:Infinity, reconnectionDelay:1000, reconnectionDelayMax:10000, randomizationFactor:0.5, timeout:8000});
  socket.on('connect', () => {
    socket.sendBuffer = [];
    lastUpdate = Date.now();
    byId('connection').textContent = 'Syncing…';
    socket.emit('sync_state');
    if (!byId('steam').hidden) loadSteam();
    feedback('');
  });
  socket.on('disconnect', () => {
    closeOutputs();
    socket.sendBuffer = [];
    closePower(false);
    byId('connection').textContent = 'Reconnecting…';
    byId('connection').classList.remove('connected');
    controlsReady(false);
  });
  socket.on('connect_error', () => {
    controlsReady(false);
    byId('connection').textContent = 'Reconnecting…';
    byId('connection').classList.remove('connected');
    checkSession();
  });
  socket.on('command_error', result => feedback(result.message, true));
  socket.on('audio', data => {
    lastAudio = data;
    audioEnabled(Boolean(data.available) && socket.connected && Date.now() - lastUpdate < 10000);
    byId('audio-status').textContent = data.available ? '' : 'No audio output available';
    if (!data.available) return;
    if (!volumeDragging) {
      byId('volume').value = data.volume;
      byId('volume-value').textContent = `${data.volume}%`;
    }
    const mute = byId('audio-mute');
    mute.querySelector('use').setAttribute('href', data.muted ? '#icon-volume-muted' : '#icon-volume');
    mute.setAttribute('aria-pressed', String(data.muted));
    mute.setAttribute('aria-label', data.muted ? 'Unmute PC audio' : 'Mute PC audio');
    mute.title = data.muted ? 'Unmute PC audio' : 'Mute PC audio';
    renderOutputs();
  });
  socket.on('weather', data => {
    const available = typeof data.temp === 'number' && Number.isFinite(data.temp);
    const temp = byId('temp');
    if (!temp) return;
    temp.textContent = available ? `${data.temp} ?C${data.stale ? ' ? cached' : ''}` : 'Weather unavailable';
    temp.title = available ? `Forecast estimate from ${data.source}` : '';
  });
  socket.on('update_ui', data => {
    lastUpdate = Date.now(); lastMedia = data;
    byId('connection').textContent = 'Connected';
    byId('connection').classList.add('connected');
    controlsReady(true);
    for (const key of ['cpu', 'ram', 'gpu']) {
      byId(key).textContent = data[key] == null ? 'N/A' : `${Math.round(data[key])}%`;
      byId(`${key}-meter`).value = data[key] || 0;
    }
    byId('track-title').textContent = data.title;
    byId('track-artist').textContent = data.artist || (data.has_media ? 'Windows media session' : 'Play music or a video on your PC');
    const img = byId('cover-img');
    img.hidden = !data.cover_art;
    if (data.cover_art && img.getAttribute('src') !== data.cover_art) img.src = data.cover_art;
    if (!data.cover_art) img.removeAttribute('src');
    byId('play').querySelector('use').setAttribute('href', data.playing ? '#icon-pause' : '#icon-play');
    byId('play').setAttribute('aria-label', data.playing ? 'Pause' : 'Play');
    byId('play').title = data.playing ? 'Pause' : 'Play';
    byId('time-total').textContent = formatTime(data.track_dur);
    if (!dragging) {
      byId('seek').max = data.track_dur || 100;
      byId('seek').value = data.track_pos || 0;
      byId('time-current').textContent = formatTime(data.track_pos);
    }
    mediaEnabled(data.has_media);
  });
  setInterval(() => {
    if (socket.connected && lastUpdate && Date.now() - lastUpdate > 10000) {
      controlsReady(false);
      byId('connection').textContent = 'Reconnecting…';
      byId('connection').classList.remove('connected');
      recoverConnection();
    }
    if (!socket.connected) recoverConnection();
  }, 5000);
}
