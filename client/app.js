// =====================================================================
// Campus Chat client (Student 3)
// Parts: 1 login + chat list, 2 messages + outbox + HTTP polling, 3 WebSocket, 4 new chat / group, 5 avatars + typing
// Matches Rawan's REST API on branch p1-database:
//   POST /api/register, POST /api/login -> { access_token, user: { username } }
//   GET  /api/rooms -> { rooms: [ { room_id, room_name } ] }
// =====================================================================

// ---------- Everything the client knows, in one place ----------
const state = {
  token: localStorage.getItem('token'),          // login token, kept after a page reload
  me: localStorage.getItem('username'),           // my username
  mode: localStorage.getItem('mode') || 'ws',     // 'ws' or 'http'
  rooms: {},       // room_id -> { name, messages: [], lastSeen: 0, unread: 0 }
  current: null,   // room_id of the chat on screen
  seen: new Set(), // server message ids already shown: blocks duplicates
  outbox: JSON.parse(localStorage.getItem('outbox') || '[]'), // sent but not yet confirmed
};

// Short helper: $('#id') finds an element on the page.
const $ = (selector) => document.querySelector(selector);

// ---------- Unique id for every message I send ----------
// crypto.randomUUID() only exists on HTTPS pages, and the phones use plain http://
function makeClientId() {
  if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
}

// ---------- One wrapper for every HTTP call ----------
// Adds the token, and turns server errors into readable messages.
async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(state.token ? { Authorization: 'Bearer ' + state.token } : {}),
    },
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && state.token) logout();          // token expired: back to login
  if (!res.ok) {
    // FastAPI sends "detail" as text, or as a list for invalid input
    const detail = Array.isArray(data.detail) ? data.detail[0].msg : data.detail;
    throw new Error(detail || res.statusText);
  }
  return data;
}

// ---------- Login and register ----------
$('#auth-form').addEventListener('submit', async (event) => {
  event.preventDefault();                       // stop the browser from reloading the page
  const action = event.submitter.value;         // 'login' or 'register': which button was pressed
  const body = JSON.stringify({
    username: $('#username').value.trim(),
    password: $('#password').value,
  });
  try {
    const res = await api('/api/' + action, { method: 'POST', body });
    state.token = res.access_token;
    state.me = res.user.username;
    localStorage.setItem('token', state.token);
    localStorage.setItem('username', state.me);
    startChat($('#mode-select').value);
  } catch (err) {
    $('#auth-error').textContent = err.message; // e.g. "Invalid username or password."
  }
});

// ---------- Logout ----------
function logout() {
  localStorage.clear();      // forget token, username, outbox and mode
  location.reload();         // back to the login screen
}
$('#logout').addEventListener('click', logout);

// ---------- Chat list ----------
async function loadRooms() {
  const res = await api('/api/rooms');
  for (const room of res.rooms) {
    state.rooms[room.room_id] ||= { name: room.room_name, messages: [], lastSeen: 0, unread: 0 };
    if (room.online != null) state.rooms[room.room_id].online = room.online; // members online now (if the server sends it)
  }
  renderRoomList();
  renderOnline();
}

// ---------- Online count of the open chat ----------
// The server counts members with an open WebSocket or who polled in the last 5 s.
function renderOnline() {
  const room = state.rooms[state.current];
  const box = $('#online-count');
  box.textContent = room && room.online != null ? `🟢 ${room.online} online` : '';
}

function renderRoomList() {
  const list = $('#room-list');
  list.replaceChildren();                       // empty the list, then rebuild it
  for (const [id, room] of Object.entries(state.rooms)) {
    const li = document.createElement('li');
    li.append(avatar(displayName(room.name)), displayName(room.name)); // strings are added as text, never as HTML
    if (room.unread) {
      const badge = document.createElement('span');
      badge.className = 'badge';
      badge.textContent = room.unread;
      li.append(badge);
    }
    if (Number(id) === state.current) li.classList.add('active');
    li.addEventListener('click', () => openRoom(Number(id)));
    list.append(li);
  }
}

function openRoom(roomId) {
  state.current = roomId;
  state.rooms[roomId].unread = 0;
  $('#chat-title').textContent = displayName(state.rooms[roomId].name);
  document.body.classList.add('in-chat');       // phone: show the chat, hide the list
  renderRoomList();
  renderMessages();                             // show this chat's messages
  renderTyping();
  renderOnline();
}
$('#back').addEventListener('click', () => document.body.classList.remove('in-chat'));

// ---------- Switch from the login screen to the chat screen ----------
async function startChat(mode) {
  state.mode = mode;
  localStorage.setItem('mode', mode);
  $('#login-view').hidden = true;
  $('#chat-view').hidden = false;
  $('#me').textContent = state.me;
  $('#me').before(avatar(state.me));
  $('#mode').textContent = mode === 'ws' ? '⚡ WebSocket' : '🔁 HTTP polling';
  try {
    await loadRooms();
  } catch (err) {
    $('#status').textContent = 'Server not reachable';
  }
  setMode(mode);                                // start receiving messages
}

// =====================================================================
// Part 2: showing messages, sending with an outbox, sync, HTTP polling
// Rawan's API:
//   POST /api/messages { client_id, room_id, content } -> { message, created }
//   GET  /api/messages?room_id=1&last_seen=0&limit=100 -> { messages: [...] }
// =====================================================================

// ---------- Receive: every message from the server comes through here ----------
function receive(msg) {
  if (state.seen.has(msg.id)) return;         // already shown: ignore the duplicate
  state.seen.add(msg.id);
  removeFromOutbox(msg.client_id);            // my own message came back = it is stored
  stopTyping(msg.room_id, msg.sender);        // they sent it, so they stopped typing
  const room = state.rooms[msg.room_id] ||= { name: 'Room ' + msg.room_id, messages: [], lastSeen: 0, unread: 0 };
  room.messages.push(msg);
  if (msg.room_id === state.current) {
    renderMessages();
  } else if (msg.sender !== state.me) {       // my own message (sent from another device) is not "unread"
    room.unread++;                            // another chat: show a badge instead
    renderRoomList();
  }
}

// ---------- Draw the open chat ----------
const drawn = new Set();       // client_ids already on screen: only NEW bubbles get the pop animation

function renderMessages() {
  const list = $('#messages');
  list.replaceChildren();
  if (!state.current) return;
  const confirmed = [...state.rooms[state.current].messages].sort((a, b) => a.id - b.id);
  const pending = state.outbox.filter((o) => o.room_id === state.current);
  let lastDay = null;
  for (const m of confirmed) {
    const day = dayLabel(m.timestamp);
    if (day !== lastDay) list.append(dayDivider(day));       // "Today", "Yesterday", or a date
    lastDay = day;
    list.append(bubble(m, false));
  }
  for (const m of pending) list.append(bubble(m, true));
  list.scrollTop = list.scrollHeight;         // jump to the newest message
}

function dayLabel(timestamp) {
  const d = new Date(timestamp);
  const today = new Date();
  const yesterday = new Date(Date.now() - 86400000);
  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === yesterday.toDateString()) return 'Yesterday';
  return d.toLocaleDateString();
}

function dayDivider(text) {
  const li = document.createElement('li');
  li.className = 'day';
  const span = document.createElement('span');
  span.textContent = text;
  li.append(span);
  return li;
}

// ---------- Avatars: a coloured circle with the first letter ----------
const COLORS = ['#e17055', '#0984e3', '#00b894', '#fdcb6e', '#e84393', '#6c5ce7', '#00cec9', '#d63031'];
function colorOf(name) {
  let h = 0;
  for (const c of name.toLowerCase()) h = (h * 31 + c.charCodeAt(0)) % 997;
  return COLORS[h % COLORS.length];           // same name -> always the same colour
}
function avatar(name) {
  const span = document.createElement('span');
  span.className = 'avatar';
  span.style.background = colorOf(name);
  span.textContent = [...name][0] || '?';      // [...name] so an emoji or Arabic letter is not cut in half
  return span;
}

function bubble(m, pending) {
  const mine = pending || m.sender === state.me;
  const row = document.createElement('li');
  row.className = 'msg-row' + (mine ? ' mine' : '');

  const box = document.createElement('div');
  box.className = 'msg' + (mine ? ' mine' : '') + (pending ? ' pending' : '');
  if (!drawn.has(m.client_id)) box.classList.add('new');     // pop only the first time
  drawn.add(m.client_id);

  if (!mine) {
    const who = document.createElement('span');
    who.className = 'who';
    who.style.color = colorOf(m.sender);
    who.textContent = m.sender;
    box.append(who);
  }
  const text = document.createElement('div');
  text.className = 'text';
  text.dir = 'auto';                          // Arabic right-to-left, English left-to-right
  text.textContent = m.content;               // NEVER innerHTML: < > " \ show exactly as typed
  const meta = document.createElement('small');
  const time = new Date(m.timestamp).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  meta.textContent = pending ? '🕓 sending...' : time + (mine ? ' ✓' : '');   // ✓ = stored on the server
  box.append(text, meta);

  if (!mine) row.append(avatar(m.sender));
  row.append(box);
  return row;
}

// ---------- Outbox: messages sent but not yet confirmed ----------
function saveOutbox() {
  // "sending" is only a temporary flag, so it is not saved
  localStorage.setItem('outbox', JSON.stringify(state.outbox.map(({ sending, ...item }) => item)));
}

function removeFromOutbox(clientId) {
  state.outbox = state.outbox.filter((o) => o.client_id !== clientId);
  saveOutbox();
}

$('#input').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    $('#send-form').requestSubmit();
  }
});

$('#send-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const content = $('#input').value;
  if (!content.trim() || !state.current) return;   // block empty messages
  const item = { client_id: makeClientId(), room_id: state.current, content };
  state.outbox.push(item);                          // 1. remember it BEFORE sending
  saveOutbox();
  $('#input').value = '';
  renderMessages();                                 // shows it greyed out: "sending..."
  sendOne(item);                                    // 2. try to send it now
});

async function sendOne(item) {
  if (state.mode === 'ws') return sendOneWs(item);  // WebSocket mode sends through the socket instead
  if (item.sending) return;                         // already on its way
  item.sending = true;
  try {
    const res = await api('/api/messages', {
      method: 'POST',
      body: JSON.stringify({ client_id: item.client_id, room_id: item.room_id, content: item.content }),
    });
    receive({ ...res.message, sender: state.me });  // the reply is the acknowledgement
  } catch {
    // offline: it stays in the outbox and is retried later with the SAME client_id
  } finally {
    item.sending = false;
  }
}

// Resend everything not yet confirmed (after reconnecting, and on every poll).
function flushOutbox() {
  for (const item of [...state.outbox]) sendOne(item);
}

// ---------- Sync: fetch every message I have not received yet ----------
async function syncRoom(roomId) {
  const room = state.rooms[roomId];
  while (true) {
    const res = await api(`/api/messages?room_id=${roomId}&last_seen=${room.lastSeen}&limit=100`);
    res.messages.forEach(receive);
    if (res.messages.length) room.lastSeen = res.messages[res.messages.length - 1].id; // only past what we really got
    if (res.messages.length < 100) break;           // last page
  }
}

let syncing = null;
function syncAll() {
  // syncing ||= ... makes sure two syncs never run at the same time
  syncing ||= (async () => {
    try {
      await loadRooms();                            // pick up chats created since last time
      for (const id of Object.keys(state.rooms)) await syncRoom(Number(id)); // EVERY chat, not only the open one
    } finally {
      syncing = null;
    }
  })();
  return syncing;
}

// ---------- Protocol 1: HTTP polling ----------
let polling = false;
function startPolling() {
  polling = true;
  const tick = async () => {
    if (!polling) return;
    try {
      await syncAll();
      flushOutbox();
      setStatus(true);
    } catch {
      setStatus(false);                             // network down: just try again next tick
    }
    setTimeout(tick, 500);                          // every 500 ms, so delivery stays under ~1 s
  };
  tick();
}
function stopPolling() { polling = false; }

function setStatus(online) {
  $('#status').textContent = online ? '🟢 online' : '🔴 offline';
}

// ---------- Protocol 2: WebSocket ----------
// Matches Student 2's server (branch student-2, server/ws_api.py):
//   connect:  /ws/{room_id}?token=...   (one socket per chat)
//   send:     { client_id, content }
//   receive:  { type: 'message', id, client_id, room_id, sender, content, timestamp }
//             { type: 'ack', client_id, id }     -> my message is stored
//             { type: 'error', detail }
//   close code 1008 = bad token or not a member: do not retry
const sockets = {};      // room_id -> WebSocket
let wsOn = false;        // true while WebSocket mode is running
let wsTimer = null;
const RETRY_DELAYS = [1000, 2000, 4000, 5000];   // wait longer after each failed try, at most 5 s
const retries = {};      // room_id -> failed tries in a row
const retryTimers = {};  // room_id -> the waiting reconnect timer (so only one retry is planned at a time)

function connectRoom(roomId) {
  if (!wsOn || sockets[roomId] || retryTimers[roomId]) return; // connected, connecting, or a retry is already planned
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${scheme}://${location.host}/ws/${roomId}?token=${encodeURIComponent(state.token)}`);
  sockets[roomId] = ws;

  ws.onopen = async () => {
    retries[roomId] = 0;                            // connected: next drop starts again at 1 s
    updateWsStatus();
    try { await syncRoom(roomId); } catch {}        // catch up on anything missed while disconnected
    flushOutbox();                                  // resend my unconfirmed messages
  };

  ws.onmessage = (event) => {
    let data;
    try { data = JSON.parse(event.data); } catch { return; }
    if (data.type === 'message') {
      receive(data);                                // same receive() as polling: dedupe + draw
    } else if (data.type === 'ack') {
      removeFromOutbox(data.client_id);             // stored on the server: stop resending
      if (!state.seen.has(data.id)) syncRoom(roomId).catch(() => {}); // fetch it if no broadcast came
      if (roomId === state.current) renderMessages();
    } else if (data.type === 'presence') {
      if (state.rooms[data.room_id]) state.rooms[data.room_id].online = data.online;
      renderOnline();
    } else if (data.type === 'typing') {
      if (data.sender !== state.me) showTyping(roomId, data.sender);
    } else if (data.type === 'error') {
      console.warn('Server error:', data.detail);
    }
  };

  ws.onclose = (event) => {
    if (sockets[roomId] === ws) delete sockets[roomId];
    updateWsStatus();
    if (event.code === 1008) return;                // not allowed: retrying will not help
    if (!wsOn) return;
    const tries = retries[roomId] || 0;
    const delay = RETRY_DELAYS[Math.min(tries, RETRY_DELAYS.length - 1)]; // 1, 2, 4, 5, 5... s
    retries[roomId] = tries + 1;
    retryTimers[roomId] = setTimeout(() => {        // auto-reconnect
      delete retryTimers[roomId];
      connectRoom(roomId);
    }, delay);
  };
}

function sendOneWs(item) {
  const ws = sockets[item.room_id];
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ client_id: item.client_id, content: item.content }));
  }
  // not connected: it stays in the outbox and is resent on reconnect (same client_id, so no duplicate)
}

function updateWsStatus() {
  const open = Object.values(sockets).some((ws) => ws.readyState === WebSocket.OPEN);
  setStatus(open);
}

function startWebSocket() {
  wsOn = true;
  const check = async () => {
    try { await loadRooms(); } catch {}             // new chats appear without a reload
    for (const id of Object.keys(state.rooms)) connectRoom(Number(id));
    flushOutbox();                                  // retry anything still unconfirmed
    updateWsStatus();
  };
  check();
  wsTimer = setInterval(check, 5000);
}

function stopWebSocket() {
  wsOn = false;
  clearInterval(wsTimer);
  for (const ws of Object.values(sockets)) ws.close();
  for (const id of Object.keys(sockets)) delete sockets[id];
  for (const id of Object.keys(retries)) delete retries[id];
  for (const id of Object.keys(retryTimers)) { clearTimeout(retryTimers[id]); delete retryTimers[id]; }
}

// ---------- Mode: choose the protocol ----------
function setMode(mode) {
  stopPolling();
  stopWebSocket();
  state.mode = mode;
  localStorage.setItem('mode', mode);
  $('#mode').textContent = mode === 'ws' ? '⚡ WebSocket' : '🔁 HTTP polling';
  if (mode === 'ws') startWebSocket();
  else startPolling();
}

// Tap the mode button in the chat header to switch protocol without logging out.
// Sync + outbox resend run in the new mode, so nothing is lost or repeated.
$('#mode').addEventListener('click', () => setMode(state.mode === 'ws' ? 'http' : 'ws'));

// Phone came back online: reconnect straight away instead of waiting.
window.addEventListener('online', () => { if (state.token) setMode(state.mode); });

// ---------- Part 4: new 1:1 chat and new group ----------
// Uses the endpoints agreed with Rawan (see api-for-rawan.txt):
//   GET  /api/users                         -> { users: [ { user_id, username } ] }
//   POST /api/dm     { username }            -> { room: { room_id, room_name } }  (returns the old chat if it exists)
//   POST /api/rooms  { room_name, members }   -> { room: { room_id, room_name } }  (I am added automatically)
// A 1:1 chat is stored as a room named "dm:alice:bob", so the list shows the OTHER person's name.

function displayName(roomName) {
  if (!roomName.startsWith('dm:')) return roomName;            // a group: show its name
  const other = roomName.slice(3).split(':').find((u) => u.toLowerCase() !== state.me.toLowerCase());
  return other || roomName.slice(3);                            // a 1:1 chat: show the other person
}

let newKind = null;          // 'dm' or 'group' while the panel is open
let people = [];             // everyone I can chat with
const picked = new Set();    // usernames ticked for a new group

async function openNewPanel(kind) {
  newKind = kind;
  picked.clear();
  $('#new-title').textContent = kind === 'dm' ? 'New chat' : 'New group';
  $('#group-name').hidden = kind !== 'group';                  // only groups need a name
  $('#new-create').hidden = kind !== 'group';                  // 1:1: just tap a person
  $('#group-name').value = '';
  $('#user-search').value = '';
  $('#new-error').textContent = '';
  $('#new-panel').hidden = false;
  try {
    const res = await api('/api/users');
    people = res.users.filter((u) => u.username.toLowerCase() !== state.me.toLowerCase());
  } catch (err) {
    people = [];
    $('#new-error').textContent = err.message;
  }
  renderPeople();
}

function closeNewPanel() {
  $('#new-panel').hidden = true;
  newKind = null;
}

function renderPeople() {
  const list = $('#user-list');
  list.replaceChildren();
  const search = $('#user-search').value.trim().toLowerCase();
  for (const u of people.filter((p) => p.username.toLowerCase().includes(search))) {
    const li = document.createElement('li');
    li.textContent = u.username;                                // textContent: safe for any name
    if (picked.has(u.username)) li.classList.add('picked');
    li.addEventListener('click', () => {
      if (newKind === 'dm') return startDm(u.username);         // 1:1: open the chat straight away
      picked.has(u.username) ? picked.delete(u.username) : picked.add(u.username); // group: tick / untick
      renderPeople();
    });
    list.append(li);
  }
  if (!list.children.length) $('#new-error').textContent ||= 'No people found.';
}

async function startDm(username) {
  try {
    const res = await api('/api/dm', { method: 'POST', body: JSON.stringify({ username }) });
    afterCreate(res.room);
  } catch (err) {
    $('#new-error').textContent = err.message;
  }
}

async function createGroup() {
  const name = $('#group-name').value.trim();
  if (!name) return ($('#new-error').textContent = 'Give the group a name.');
  if (name.toLowerCase().startsWith('dm:')) return ($('#new-error').textContent = 'Group names cannot start with "dm:".');
  if (picked.size < 2) return ($('#new-error').textContent = 'Pick at least 2 people.');
  try {
    const res = await api('/api/rooms', {
      method: 'POST',
      body: JSON.stringify({ room_name: name, members: [...picked] }),
    });
    afterCreate(res.room);
  } catch (err) {
    $('#new-error').textContent = err.message;                  // e.g. "Room name already exists."
  }
}

function afterCreate(room) {
  state.rooms[room.room_id] ||= { name: room.room_name, messages: [], lastSeen: 0, unread: 0 };
  closeNewPanel();
  renderRoomList();
  if (state.mode === 'ws') connectRoom(room.room_id);          // live updates for the new chat at once
  syncRoom(room.room_id).catch(() => {});                       // old messages if the chat already existed
  openRoom(room.room_id);
}

$('#new-dm').addEventListener('click', () => openNewPanel('dm'));
$('#new-group').addEventListener('click', () => openNewPanel('group'));
$('#new-cancel').addEventListener('click', closeNewPanel);
$('#new-create').addEventListener('click', createGroup);
$('#user-search').addEventListener('input', () => { $('#new-error').textContent = ''; renderPeople(); });

// ---------- Part 5: "is typing..." (WebSocket mode only) ----------
// While I type, tell the server at most once every 2 s: { type: 'typing' }.
// Student 2's server forwards it to the room as { type: 'typing', sender }.
// Polling mode has no live connection, so it does not show typing.
const typing = {};           // room_id -> { username: time of their last typing signal }
let lastTypingSent = 0;

$('#input').addEventListener('input', () => {
  if (state.mode !== 'ws' || !state.current) return;
  if (Date.now() - lastTypingSent < 2000) return;           // not more than once every 2 s
  const ws = sockets[state.current];
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: 'typing' }));
    lastTypingSent = Date.now();
  }
});

function showTyping(roomId, username) {
  (typing[roomId] ||= {})[username] = Date.now();
  renderTyping();
}

function stopTyping(roomId, username) {
  if (typing[roomId]) delete typing[roomId][username];
  renderTyping();
}

function renderTyping() {
  const now = Date.now();
  const names = Object.entries(typing[state.current] || {})
    .filter(([, time]) => now - time < 3000)                // forget anyone silent for 3 s
    .map(([name]) => name);
  const box = $('#typing');
  box.hidden = names.length === 0;
  box.replaceChildren();
  if (!names.length) return;
  const text = document.createElement('span');
  text.textContent = names.length === 1 ? `${names[0]} is typing` : `${names.join(', ')} are typing`;
  const dots = document.createElement('span');
  dots.className = 'dots';
  dots.append(...[1, 2, 3].map(() => document.createElement('i')));
  box.append(text, dots);
}
setInterval(renderTyping, 1000);              // hides the indicator when they stop

// Already logged in from before? Go straight to the chat screen.
if (state.token) startChat(state.mode);
