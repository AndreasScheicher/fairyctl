// fairyctl in the browser: Python (Pyodide) draws the scenes and builds every packet;
// this file shows the previews and writes the packets with Web Bluetooth.
//
// Two kinds of things to show. Loops (up to 8 frames) are uploaded once and the light
// plays them on its own. Live scenes are drawn here frame by frame and streamed while
// the page stays open; Python decides which packets each frame needs and when.
"use strict";

const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";
const NAME_PREFIX = "Hello Fairy";
// Microchip's serial ("transparent UART") service, which the write and notify
// characteristics belong to. Web Bluetooth only opens services named up front.
const SERVICE = "49535343-fe7d-4ae5-8fa9-9fafd205e455";
const SIZE = 20;
const HEX_PREVIEW = 16; // log at most this many bytes of a long packet
const QUICK_COLOURS = [
  [0, 100], [30, 100], [55, 100], [120, 100], [185, 100], [230, 100], [280, 100], [320, 100], [0, 0],
];

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const CARD_FPS = 8; // live previews in the gallery run at most this fast
const VIEWS = ["Latest", "Top", "Live", "Games", "Remote", "Draw", "Loops", "Colour"];
const VIEW_NOTES = {
  Latest: "New or reworked since the last update.",
  Top: "A first look at the best of it, live scenes and loops. Tap one to see it big, read the science behind it and send it to your light.",
  Loops: "Loops are uploaded once, up to 8 frames, and the light plays them on its own. You can close the page afterwards.",
  Live: "Live scenes are real simulations and live data, drawn here and streamed to the light frame by frame, as fast as it can take them. They never repeat, but this page has to stay open and in front. When you stop, the light keeps the last frame. Scenes marked knobs let you turn their settings while they run.",
  Games: "Games played here and streamed live to the light: arrows on a keyboard, the touch pad on a phone, or a gamepad. Keep this page open and in front.",
  Remote: "The menu for the light's own remote, tried out here before it runs on the light.",
  Draw: "Draw your own pictures and loops of up to 8 frames.",
  Colour: "One colour for the whole light, or one of its built-in presets.",
};
const GALLERIES = ["Latest", "Top", "Live", "Loops"]; // the views that show cards

let bridge = null;
let settings = null;
let items = []; // loops: the catalog, the live weather and your drawings
let liveItems = []; // live scenes
let latest = { date: "", ids: [] }; // what's new since the last push (latest.json)
let view = "Top";
const groupTab = { Loops: "All", Live: "All" };
let selected = null;
let busy = false;
const streaming = { item: null, stop: false, speed: 1 };
const MAX_FPS = 30; // frames a second at most when streaming, however fast the light

// Small helpers ----------------------------------------------------------------

function load(key, fallback) {
  try {
    const value = localStorage.getItem(`fairyctl.${key}`);
    return value === null ? fallback : JSON.parse(value);
  } catch {
    return fallback;
  }
}

function save(key, value) {
  try {
    localStorage.setItem(`fairyctl.${key}`, JSON.stringify(value));
  } catch {
    // private window or blocked storage: settings just aren't remembered
  }
}

function toHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join(" ");
}

function fromHex(hex) {
  return new Uint8Array(hex.match(/../g).map((pair) => parseInt(pair, 16)));
}

function shortHex(bytes) {
  if (bytes.length <= HEX_PREVIEW) return toHex(bytes);
  return `${toHex(bytes.slice(0, HEX_PREVIEW))} ... (${bytes.length} bytes)`;
}

function clock() {
  return performance.now() / 1000; // seconds, for the stream's pacing
}

function today() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// The light's speed setting has no documented unit; this is a rough match by eye.
// A live scene's speed slider runs from -4 to 4: a quarter to four times its pace.
function liveSpeed(value) {
  return 2 ** (Number(value) / 2);
}

function frameInterval(speed) {
  return 1000 - 8.5 * speed;
}

function hsvToRgb(hue, saturation, value) {
  const s = saturation / 100;
  const v = value / 100;
  const f = (n) => {
    const k = (n + hue / 60) % 6;
    return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1))));
  };
  return [f(5), f(3), f(1)];
}

function hsvToCss(hue, saturation, value) {
  return `rgb(${hsvToRgb(hue, saturation, value).join(", ")})`;
}

let toastTimer = 0;
function toast(message, error = false) {
  const el = $("toast");
  el.textContent = message;
  el.classList.toggle("error", error);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), error ? 6000 : 2500);
}

function log(line) {
  const el = $("log");
  const time = new Date().toLocaleTimeString([], { hour12: false });
  el.textContent = `${time} ${line}\n${el.textContent}`.slice(0, 20000);
}

function errorText(error) {
  // Python errors arrive with a whole traceback; the last line says what went wrong.
  const text = String(error && error.message ? error.message : error).trim();
  return text.split("\n").pop();
}

// Bluetooth ----------------------------------------------------------------------

const light = {
  device: null,
  write: null,

  get connected() {
    return Boolean(this.device && this.device.gatt.connected && this.write);
  },

  // Must run straight from a click: the browser only shows its chooser for a user gesture.
  // Android only matches what the light advertises right now, which may lack the name,
  // so the service also counts, and `all` lists every device as a last resort.
  async choose(all = false) {
    const filter = all
      ? { acceptAllDevices: true }
      : { filters: [{ namePrefix: NAME_PREFIX }, { services: [SERVICE] }] };
    this.device = await navigator.bluetooth.requestDevice({ ...filter, optionalServices: [SERVICE] });
    this.device.addEventListener("gattserverdisconnected", () => {
      this.write = null;
      log(`disconnected from ${this.device.name}`);
      updateStatus();
    });
    await this.open();
  },

  async open() {
    setStatus("busy", `Connecting to ${this.device.name}…`);
    const server = await this.device.gatt.connect();
    const service = await server.getPrimaryService(SERVICE);
    this.write = await service.getCharacteristic(settings.write);
    try {
      const notify = await service.getCharacteristic(settings.notify);
      notify.addEventListener("characteristicvaluechanged", (event) => {
        const hex = toHex(new Uint8Array(event.target.value.buffer)).replaceAll(" ", "");
        if (streaming.item && streaming.item.menu) remote.notes.push(hex);
        else if (streaming.item) bridge.stream_notified(hex, clock());
        else log(`<- ${bridge.describe(hex)}`);
      });
      await notify.startNotifications();
    } catch (error) {
      log(`no notifications: ${errorText(error)}`);
    }
    log(`connected to ${this.device.name}`);
    updateStatus();
  },

  async ensure() {
    if (this.connected) return;
    if (this.device) await this.open();
    else await this.choose();
  },

  async send(packet, quiet = false) {
    if (!quiet) log(`-> ${shortHex(packet)}`);
    // Prefer write-without-response when the light supports it; it is faster.
    if (this.write.properties.writeWithoutResponse) {
      await this.write.writeValueWithoutResponse(packet);
    } else {
      await this.write.writeValueWithResponse(packet);
    }
  },

  // steps: [[hex, pause in seconds], ...] as built by fairyctl
  async run(steps, onProgress = () => {}) {
    const total = steps.reduce((sum, [, pause]) => sum + pause, 0) || 1;
    let done = 0;
    for (const [hex, pause] of steps) {
      await this.send(fromHex(hex));
      await sleep(pause * 1000);
      done += pause;
      onProgress(done / total);
    }
  },
};

function setStatus(state, text) {
  const el = $("status");
  el.dataset.state = state;
  el.querySelector("span").textContent = text;
}

function updateStatus() {
  if (streaming.item) {
    setStatus("live", `Streaming ${streaming.item.name}`);
    return;
  }
  if (busy) return;
  if (light.connected) setStatus("on", light.device.name);
  else if (light.device) setStatus("off", `${light.device.name} (disconnected)`);
  else setStatus("off", "Not connected");
  $("connect").textContent = light.connected ? "Disconnect" : light.device ? "Reconnect" : "Connect";
  $("search-all").hidden = light.connected;
}

function setBusy(value) {
  busy = value;
  const usable = Boolean(navigator.bluetooth) && bridge !== null;
  // While a stream runs, everything stays usable: starting something else stops it.
  document
    .querySelectorAll(".needs-light, .power .button, #connect, #search-all")
    .forEach((el) => (el.disabled = !usable || (busy && !streaming.item)));
  $("stop-stream").hidden = !streaming.item;
  updateStatus();
}

let running = Promise.resolve(); // the action that has the light now

// Run an action that talks to the light: connect if needed, one at a time, errors shown.
// A stream (a live scene or a game) gives way: it stops, then the new action runs.
async function withLight(action, connect = () => light.ensure()) {
  if (streaming.item) {
    streaming.stop = true;
    await running;
  }
  if (busy) return; // an upload or a connection still going: let it finish
  setBusy(true);
  running = (async () => {
    try {
      await connect();
      await action();
    } catch (error) {
      if (error && error.name === "NotFoundError") {
        // chooser cancelled, often because the light wasn't in it
        if (!light.device) toast("Light not listed? Try “All devices”.");
        return;
      }
      let message = errorText(error);
      if (/GATT|length|size|mtu/i.test(message)) {
        message += ". The connection may be too small for picture packets (they need an MTU of 245).";
      }
      log(`error: ${message}`);
      toast(message, true);
    } finally {
      setBusy(false);
    }
  })();
  await running;
}

// Previews -----------------------------------------------------------------------

function decode(item) {
  item.pixels = item.frames.map(fromHex);
  item.cache = new Map(); // size -> canvas per frame
  return item;
}

function drawFrame(ctx, pixels, size, dim = false) {
  const cell = size / SIZE;
  ctx.fillStyle = "#050608";
  ctx.fillRect(0, 0, size, size);
  for (let y = 0; y < SIZE; y++) {
    for (let x = 0; x < SIZE; x++) {
      const i = (y * SIZE + x) * 3;
      const [r, g, b] = [pixels[i], pixels[i + 1], pixels[i + 2]];
      const cx = (x + 0.5) * cell;
      const cy = (y + 0.5) * cell;
      if (r || g || b) {
        dot(ctx, cx, cy, cell * 0.5, `rgba(${r},${g},${b},0.22)`);
        dot(ctx, cx, cy, cell * 0.3, `rgb(${r},${g},${b})`);
      } else if (!dim) {
        dot(ctx, cx, cy, cell * 0.16, "#161a22");
      }
    }
  }
}

function dot(ctx, x, y, radius, colour) {
  ctx.fillStyle = colour;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
}

function frameImage(item, index, size) {
  if (!item.cache.has(size)) item.cache.set(size, []);
  const frames = item.cache.get(size);
  if (!frames[index]) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    drawFrame(canvas.getContext("2d"), item.pixels[index], size);
    frames[index] = canvas;
  }
  return frames[index];
}

// Everything that animates: thumbnails while visible, and the big preview.
const players = new Set();

function player(canvas, item, speedOf) {
  return { canvas, item, speedOf, frame: 0, last: 0, visible: true, drawn: -1 };
}

// Live scenes have no frames to keep: Python draws each one when it's due. At most
// one a display frame, the most overdue first, so scrolling stays smooth; and the
// gallery pauses while the detail sheet is open or a stream runs.
const livePlayers = new Set();
const BLANK = new Uint8Array(SIZE * SIZE * 3);

function livePlayer(canvas, item, key, fpsOf) {
  return { canvas, item, key, fpsOf, last: 0, visible: true, opened: false };
}

function liveOpen(key, item) {
  const place = load("place", null); // the weather's place, if set: home on the day-night map
  const home = place ? JSON.stringify([place.lat, place.lon]) : "";
  const seed = Math.floor(Math.random() * 2 ** 31);
  bridge.live_open(key, item.name, seed, home, -new Date().getTimezoneOffset());
  freshenFeed(item, key !== "detail" && key !== "stream");
}

// The live weather draws whatever the page fetched last: fetch it when it is first
// shown, and again whenever it is older than this while a live weather runs.
const WEATHER_REFRESH = 15 * 60 * 1000;
let weatherFetched = 0;

// The sea levels nearest the weather's place, for two days: fetched again every
// six hours while the tide runs. It sends the service only that place.
const TIDE_REFRESH = 6 * 60 * 60 * 1000;
let tideFetched = 0;

async function freshenTide(quiet) {
  if (Date.now() - tideFetched < TIDE_REFRESH) return;
  const place = load("place", null);
  if (!place) {
    if (!quiet) toast("This scene needs a place: set one below the picture.", true);
    return;
  }
  tideFetched = Date.now();
  try {
    const response = await fetch(bridge.tide_request(place.lat, place.lon));
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    bridge.tide_update(await response.text());
  } catch (error) {
    tideFetched = Date.now() - TIDE_REFRESH + 60000; // try again in a minute
    toast(`Could not get the tide: ${errorText(error)}`, true);
  }
}

// The weather at every pixel of the world map, yesterday to tomorrow: one request
// for 280 places, which Open-Meteo counts as 280 calls, so only every three hours.
const GLOBE_REFRESH = 3 * 60 * 60 * 1000;
let globeFetched = 0;

async function freshenGlobe() {
  if (Date.now() - globeFetched < GLOBE_REFRESH) return;
  globeFetched = Date.now();
  try {
    const response = await fetch(bridge.globe_request());
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    bridge.globe_update(await response.text());
  } catch (error) {
    globeFetched = Date.now() - GLOBE_REFRESH + 5 * 60000; // try again in five minutes
    toast(`Could not get the world's weather: ${errorText(error)}`, true);
  }
}

// The last month's earthquakes, from the USGS: a list it updates every minute.
const QUAKES_REFRESH = 30 * 60 * 1000;
let quakesFetched = 0;

async function freshenQuakes() {
  if (Date.now() - quakesFetched < QUAKES_REFRESH) return;
  quakesFetched = Date.now();
  try {
    const response = await fetch(bridge.quakes_request());
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    bridge.quakes_update(await response.text());
  } catch (error) {
    quakesFetched = Date.now() - QUAKES_REFRESH + 60000; // try again in a minute
    toast(`Could not get the earthquakes: ${errorText(error)}`, true);
  }
}

// The ocean currents, a week's average at every sea pixel: 204 calls to Open-Meteo.
const CURRENTS_REFRESH = 6 * 60 * 60 * 1000;
let currentsFetched = 0;

async function freshenCurrents() {
  if (Date.now() - currentsFetched < CURRENTS_REFRESH) return;
  currentsFetched = Date.now();
  try {
    const response = await fetch(bridge.currents_request());
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    bridge.currents_update(await response.text());
  } catch (error) {
    currentsFetched = Date.now() - CURRENTS_REFRESH + 5 * 60000; // try again in five minutes
    toast(`Could not get the ocean currents: ${errorText(error)}`, true);
  }
}

// The satellites' orbits from CelesTrak, which serves each group to an address only
// once every two hours: fetch twice a day. The orbits stay good for days, so the
// small groups (the space stations, GPS) are kept in the browser too, and the next
// visit shows them at once; Starlink's thousands are too big to keep.
const SATELLITES_REFRESH = 12 * 60 * 60 * 1000;
const SATELLITES_KEPT = 200000; // characters: a reply up to this size is kept
const satellitesFetched = {}; // by group

async function freshenSatellites(only = null) {
  for (const [group, url] of JSON.parse(bridge.satellites_requests())) {
    if (only && !only.includes(group)) continue;
    if (!(group in satellitesFetched)) {
      const kept = load(`orbits.${group}`, null);
      if (kept && Date.now() - kept.at < SATELLITES_REFRESH) {
        try {
          bridge.satellites_update(group, kept.text);
          satellitesFetched[group] = kept.at;
        } catch {
          // a reply kept by an older version: fetch it again
        }
      }
    }
    if (Date.now() - (satellitesFetched[group] || 0) < SATELLITES_REFRESH) continue;
    satellitesFetched[group] = Date.now();
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const text = await response.text();
      bridge.satellites_update(group, text);
      if (text.length <= SATELLITES_KEPT) save(`orbits.${group}`, { at: Date.now(), text });
    } catch (error) {
      // CelesTrak serves a group again only after two hours
      satellitesFetched[group] = Date.now() - SATELLITES_REFRESH + 2 * 60 * 60000;
      toast(`Could not get the ${group} orbits: ${errorText(error)}`, true);
    }
  }
}

// `quiet`: a gallery card's preview, which shouldn't nag about a missing place (the
// detail sheet asks for one where it's needed).
function freshenFeed(item, quiet = false) {
  for (const feed of (item.feed || "").split("+")) {  // a scene may need several
    if (feed === "weather") freshenWeather(quiet);
    if (feed === "tide") freshenTide(quiet);
    if (feed === "globe") freshenGlobe();
    if (feed === "quakes") freshenQuakes();
    if (feed === "currents") freshenCurrents();
    if (feed === "satellites") freshenSatellites();
    if (feed === "stations") freshenSatellites(["stations"]);
  }
}

function freshenWeather(quiet) {
  if (Date.now() - weatherFetched < WEATHER_REFRESH) return;
  if (!load("place", null)) {
    if (!quiet) toast("This scene needs a place: set one below the picture.", true);
    return;
  }
  fetchWeather();
}

// Scenes that show a place's data: the detail sheet asks for the place if it has none.
const PLACE_FEEDS = new Set(["weather", "tide"]);

function showPlace(item) {
  const box = $("detail-place");
  const needed = item.live && PLACE_FEEDS.has(item.feed);
  box.hidden = !needed;
  if (!needed) return;
  const place = load("place", null);
  const text = document.createElement("span");
  if (place) {
    text.textContent = `For ${place.lat}, ${place.lon}. `;
    const change = actionButton("Change place", () => {
      closeDetail();
      groupTab.Loops = "Weather";
      showView("Loops");
      $("lat").focus();
    });
    change.classList.add("subtle");
    box.replaceChildren(text, change);
    return;
  }
  text.textContent = "This scene shows a place's data, and no place is set yet. ";
  const here = actionButton("Use my location", () =>
    locate(() => {
      tideFetched = 0; // the tide is for the place: fetch it for the new one
      freshenFeed(item);
      showPlace(item);
    }),
  );
  here.classList.add("primary");
  box.replaceChildren(text, here);
}

function tickLive(now) {
  let next = null;
  let lateness = 0;
  const focused = streaming.item || !$("detail").hidden; // then the gallery waits
  for (const p of livePlayers) {
    if (!p.visible || (p.key !== "detail" && focused)) continue;
    if (p.key === "detail" && streaming.item === p.item) continue; // the stream draws it
    const late = now - p.last - 1000 / p.fpsOf();
    if (late >= 0 && (!next || late > lateness)) [next, lateness] = [p, late];
  }
  if (!next) return;
  if (!next.opened) {
    liveOpen(next.key, next.item);
    next.opened = true;
  }
  drawFrame(next.canvas.getContext("2d"), fromHex(bridge.live_next(next.key)), next.canvas.width);
  next.last = now;
}

function tick(now) {
  tickLive(now);
  for (const p of players) {
    if (!p.visible || !p.item.pixels) continue; // a loop not drawn yet: see loadLoops
    if (p.item.pixels.length > 1 && now - p.last >= frameInterval(p.speedOf())) {
      p.frame = (p.frame + 1) % p.item.pixels.length;
      p.last = now;
    }
    if (p.drawn !== p.frame) {
      const ctx = p.canvas.getContext("2d");
      ctx.drawImage(frameImage(p.item, p.frame, p.canvas.width), 0, 0);
      p.drawn = p.frame;
    }
  }
  requestAnimationFrame(tick);
}

const watcher = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    const p = entry.target.player;
    if (p) p.visible = entry.isIntersecting;
  }
  loadLoops();
});

// Loops are drawn when first needed, as drawing all of them would hold the page up for
// seconds: the ones on screen straight away, the rest one at a time while it's idle.
const whenIdle = window.requestIdleCallback || ((fn) => setTimeout(fn, 200));
let loading = 0;

function framesOf(item) {
  if (item.pixels) return item;
  try {
    item.frames = JSON.parse(bridge.item_frames(item.id, today()));
  } catch (error) {
    log(`could not draw ${item.id}: ${errorText(error)}`);
    item.frames = [toHex(BLANK).replaceAll(" ", "")];
  }
  decode(item);
  const el = cards.get(item.id);
  if (el) el.querySelector(".card-meta span").textContent = kindOf(item);
  return item;
}

function loadLoops() {
  if (loading || !bridge) return;
  const onScreen = [...players].find((p) => p.visible && !p.item.pixels);
  const next = onScreen ? onScreen.item : items.find((i) => !i.pixels);
  if (!next) return;
  const draw = () => {
    loading = 0;
    framesOf(next);
    loadLoops();
  };
  loading = onScreen ? setTimeout(draw, 0) : whenIdle(draw, { timeout: 3000 });
}

function kindOf(item) {
  if (item.live) return "live";
  if (!item.pixels) return "loop";
  return item.pixels.length === 1 ? "picture" : `${item.pixels.length} frames`;
}

// Gallery ------------------------------------------------------------------------

const cards = new Map(); // item id -> card element

function viewItems() {
  if (view === "Latest") return pick(latest.ids);
  if (view === "Top") return pick(settings.top);
  return view === "Live" ? liveItems : items;
}

function pick(ids) {
  const all = new Map([...liveItems, ...items].map((item) => [item.id, item]));
  return ids.map((id) => all.get(id)).filter(Boolean);
}

function viewNames() {
  return VIEWS.filter((name) => name !== "Latest" || pick(latest.ids).length);
}

function viewNote(name) {
  if (name !== "Latest" || !latest.date) return VIEW_NOTES[name];
  const day = new Date(`${latest.date}T12:00`).toLocaleDateString([], { day: "numeric", month: "long" });
  return `New or reworked in the update of ${day}.`;
}

function groups(list = viewItems()) {
  const names = [];
  for (const item of list) if (!names.includes(item.group)) names.push(item.group);
  return names;
}

function tabButton(label, selected, onClick, count = null) {
  const button = document.createElement("button");
  button.className = "tab";
  button.setAttribute("role", "tab");
  button.setAttribute("aria-selected", String(selected));
  button.textContent = label;
  if (count !== null) {
    const small = document.createElement("span");
    small.className = "count";
    small.textContent = count;
    button.append(small);
  }
  button.addEventListener("click", onClick);
  return button;
}

function renderTabs() {
  const views = $("views");
  views.setAttribute("role", "tablist");
  views.replaceChildren(
    ...viewNames().map((name) => {
      const button = tabButton(name, name === view, () => showView(name));
      button.className = `view-tab view-${name.toLowerCase()}`;
      return button;
    }),
  );
  $("view-note").textContent = viewNote(view);
  const nav = $("tabs");
  nav.hidden = !(view in groupTab);
  if (nav.hidden) return;
  nav.setAttribute("role", "tablist");
  const list = viewItems();
  const tabs = [["All", list.length], ...groups(list).map((g) => [g, list.filter((i) => i.group === g).length])];
  const turnable = list.filter((i) => i.knobs && i.knobs.length).length;
  if (view === "Live" && turnable) tabs.splice(1, 0, [KNOBS_TAB, turnable]);
  nav.replaceChildren(...tabs.map(([name, count]) => tabButton(name, name === groupTab[view], () => showTab(name), count)));
}

function showView(name) {
  view = name;
  renderTabs();
  $("colour").hidden = name !== "Colour";
  $("draw").hidden = name !== "Draw";
  $("games").hidden = name !== "Games";
  if (name !== "Games") stopGame();
  else if (!game.running) showGame(load("game", null));
  $("remote").hidden = name !== "Remote";
  if (name === "Remote") showRemote();
  $("gallery").hidden = !GALLERIES.includes(name);
  const weatherTab = name === "Loops" && groupTab.Loops === "Weather";
  $("weather-live").hidden = !weatherTab;
  if (weatherTab && !weatherFetched && load("place", null)) fetchWeather(); // the saved place's
  if (name === "Draw") showEditor();
  else if (GALLERIES.includes(name)) renderGallery();
}

function showTab(name) {
  groupTab[view] = name;
  save("tabs", groupTab);
  showView(view);
}

function card(item) {
  if (cards.has(item.id)) return cards.get(item.id);
  const el = document.createElement("button");
  el.className = "card";
  el.classList.toggle("fresh", item.name === "live"); // the live weather
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = Math.round(170 * Math.min(window.devicePixelRatio || 1, 2));
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", `${item.name} preview`);
  const name = document.createElement("span");
  name.className = "card-name";
  name.textContent = item.name;
  const meta = document.createElement("span");
  meta.className = "card-meta";
  const kind = document.createElement("span");
  const group = document.createElement("span");
  group.textContent = item.group;
  meta.append(kind, group);
  el.append(canvas, name, meta);
  el.addEventListener("click", () => openDetail(item));
  if (item.live) {
    el.classList.add("streamed");
    kind.textContent = item.knobs.length ? "live · knobs" : "live";
    el.title = item.about;
    el.player = livePlayer(canvas, item, `card:${item.id}`, () => Math.min(item.fps, CARD_FPS));
    el.player.visible = false;
    drawFrame(canvas.getContext("2d"), BLANK, canvas.width);
    livePlayers.add(el.player);
    watcher.observe(el);
    cards.set(item.id, el);
    return el;
  }
  kind.textContent = kindOf(item);
  el.player = player(canvas, item, () => item.speed);
  el.player.visible = false; // animates once the observer sees it; until then, frame one
  if (item.pixels) {
    canvas.getContext("2d").drawImage(frameImage(item, 0, canvas.width), 0, 0);
    el.player.drawn = 0;
  } else {
    drawFrame(canvas.getContext("2d"), BLANK, canvas.width); // until loadLoops draws it
  }
  players.add(el.player);
  watcher.observe(el);
  cards.set(item.id, el);
  return el;
}

function renderGallery() {
  const tab = groupTab[view] || "All";
  const list = viewItems();
  const shown =
    tab === "All" ? list : tab === KNOBS_TAB ? list.filter((i) => i.knobs && i.knobs.length) : list.filter((i) => i.group === tab);
  $("gallery").replaceChildren(...shown.map(card));
}

function forgetCard(id) {
  const old = cards.get(id);
  if (!old) return;
  players.delete(old.player);
  livePlayers.delete(old.player);
  watcher.unobserve(old);
  cards.delete(id);
}

function addItem(item) {
  forgetCard(item.id);
  const old = items.findIndex((i) => i.id === item.id);
  if (old >= 0) {
    items[old] = item;
    return;
  }
  const first = items.findIndex((i) => i.group === item.group); // new ones go first in their group
  items.splice(first < 0 ? 0 : first, 0, item);
}

function removeItem(id) {
  forgetCard(id);
  items = items.filter((i) => i.id !== id);
}

// Detail sheet -------------------------------------------------------------------

const big = { player: null };

function openDetail(item) {
  stopBigPlayer();
  if (!item.live) framesOf(item);
  selected = item;
  const still = !item.live && item.pixels.length === 1;
  const speed = $("speed");
  $("detail-group").textContent = item.live ? `Live · ${item.group}` : item.group;
  $("detail-title").textContent = item.name;
  $("bri").value = item.brightness;
  [speed.min, speed.max] = item.live ? [-4, 4] : [0, 100];
  speed.value = item.live ? (streaming.item === item ? 2 * Math.log2(streaming.speed) : 0) : item.speed;
  $("effect").value = "still";
  $("effect-row").hidden = !still;
  $("speed-label").textContent = item.live ? "Speed" : still ? "Effect speed" : "Frame speed";
  $("send").textContent = item.live ? "Stream to light" : "Send to light";
  $("progress").hidden = true;
  $("send-note").textContent = "";
  $("detail-learn").textContent = item.learn || "";
  showKnobs(item);
  showPlace(item);
  $("detail-actions").replaceChildren(...detailActions(item));
  updateDetail();

  if (item.live) {
    const fps = () => Math.min(item.fps * liveSpeed($("speed").value), MAX_FPS);
    big.player = livePlayer($("big"), item, "detail", fps);
    if (streaming.item !== item) drawFrame($("big").getContext("2d"), BLANK, $("big").width);
    livePlayers.add(big.player);
  } else {
    big.player = player($("big"), item, () => Number($("speed").value));
    players.add(big.player);
  }
  $("detail").hidden = false;
  $("close").focus();
}

function stopBigPlayer() {
  if (!big.player) return;
  players.delete(big.player);
  livePlayers.delete(big.player);
  if (big.player.item.live) bridge.live_close("detail");
  big.player = null;
}

function updateDetail() {
  const item = selected;
  if (!item) return;
  const mine = streaming.item === item;
  $("bri-out").textContent = `${$("bri").value}%`;
  $("big").style.filter = `brightness(${0.35 + 0.65 * (Number($("bri").value) / 100)})`;
  $("send").hidden = mine;
  $("stop").hidden = !mine;
  $("bri").disabled = mine; // brightness is set when the stream starts
  $("switch-note").textContent =
    streaming.item && !mine ? `This stops ${streaming.item.name}, which is streaming now.` : "";
  if (item.live) {
    const speed = liveSpeed($("speed").value);
    $("speed-out").textContent = `${Number(speed.toFixed(speed < 1 ? 2 : 1))}×`;
    if (mine) streaming.speed = speed;
    $("detail-meta").textContent = `${item.about}.`;
    return;
  }
  $("speed-out").textContent = `${$("speed").value}%`;
  const steps = uploadSteps();
  const seconds = steps.reduce((sum, [, pause]) => sum + pause, 0);
  const frames = item.pixels.length;
  $("detail-meta").textContent =
    `${frames === 1 ? "A still picture" : `${frames} frames, played in a loop by the light`}. ` +
    `Sending takes about ${Math.ceil(seconds)} s (${steps.length} packets).`;
}

function uploadSteps() {
  return JSON.parse(
    bridge.upload(selected.id, Number($("bri").value), Number($("speed").value), $("effect").value),
  );
}

// Knobs: a live scene's settings, turned while it runs. Python keeps them per scene, so
// the card, this sheet and a stream all follow; the page shows the values as they go.

const KNOBS_TAB = "Knobs";
const knobView = { item: null, timer: 0, rows: new Map() };

function knobText(knob, value) {
  if (value === undefined) return "";
  if (knob.log) return `${Number((10 ** value).toPrecision(1))}${knob.unit}`;
  const decimals = (String(knob.step).split(".")[1] || "").length;
  return `${Number(value).toFixed(decimals)}${knob.unit}`;
}

function showKnobs(item) {
  clearInterval(knobView.timer);
  const knobs = (item.live && item.knobs) || [];
  Object.assign(knobView, { item, rows: new Map() });
  const box = $("knobs");
  box.hidden = !knobs.length;
  if (!knobs.length) {
    box.replaceChildren();
    return;
  }
  const head = document.createElement("div");
  head.className = "knobs-head";
  const title = document.createElement("h3");
  title.textContent = "Knobs";
  const reset = actionButton("Reset", () => {
    for (const knob of knobs) bridge.live_knob(item.name, knob.name, null);
    updateKnobs();
  });
  reset.classList.add("subtle");
  head.append(title, reset);
  knobView.reset = reset;
  box.replaceChildren(head);
  const toggles = document.createElement("div"); // a map's layers: checkboxes in a row
  toggles.className = "toggles";
  for (const knob of knobs.filter((k) => k.toggle)) {
    const label = document.createElement("label");
    label.className = "check";
    label.title = knob.hint;
    const input = document.createElement("input");
    input.type = "checkbox";
    input.addEventListener("change", () => {
      bridge.live_knob(item.name, knob.name, input.checked ? 1 : 0);
      updateKnobs();
    });
    label.append(input, knob.label);
    toggles.append(label);
    knobView.rows.set(knob.name, { input });
  }
  for (const knob of knobs.filter((k) => !k.toggle)) {
    const row = document.createElement("div");
    row.className = "knob";
    const label = document.createElement("label");
    label.className = "slider";
    const out = document.createElement("output");
    const input = document.createElement("input");
    Object.assign(input, { type: "range", min: knob.low, max: knob.high, step: knob.step });
    input.addEventListener("input", () => {
      bridge.live_knob(item.name, knob.name, Number(input.value));
      updateKnobs();
    });
    label.append(knob.label, out, input);
    const hint = document.createElement("p");
    hint.className = "hint";
    hint.textContent = knob.auto ? `${knob.hint} Auto: ${knob.auto}.` : knob.hint;
    row.append(label, hint);
    box.append(row);
    knobView.rows.set(knob.name, { input, out });
  }
  if (toggles.childElementCount) box.append(toggles);
  updateKnobs();
  knobView.timer = setInterval(updateKnobs, 250); // an untouched knob may move on its own
}

function updateKnobs() {
  const { item } = knobView;
  if (!item || !knobView.rows.size || $("detail").hidden) return;
  const { chosen, used } = JSON.parse(bridge.live_knobs(item.name));
  for (const knob of item.knobs) {
    const { input, out } = knobView.rows.get(knob.name);
    const turned = knob.name in chosen;
    const value = turned ? chosen[knob.name] : used[knob.name];
    if (knob.toggle) {
      if (value !== undefined) input.checked = value >= 0.5;
      continue;
    }
    if (!turned && value !== undefined) input.value = value; // a turned one stays put
    out.textContent = knobText(knob, value) + (!turned && knob.auto ? " · auto" : "");
  }
  knobView.reset.disabled = !Object.keys(chosen).length;
}

function closeDetail() {
  $("detail").hidden = true;
  clearInterval(knobView.timer);
  stopBigPlayer();
}

// Streaming: Python draws each frame and says which packets to send now (none while
// the light is still busy with earlier ones), timing the light's replies to set the pace.
async function streamSelected() {
  const item = selected;
  await withLight(async () => {
    const brightness = Number($("bri").value);
    const key = "stream";
    liveOpen(key, item);
    await light.run(JSON.parse(bridge.stream_begin(brightness, clock())));
    Object.assign(streaming, { item, stop: false, speed: liveSpeed($("speed").value) });
    setBusy(true);
    updateDetail();
    log(`streaming ${item.name}`);
    toast(`Streaming ${item.name}`);
    // A frame whenever the light can take one (at most MAX_FPS a second), showing the
    // moment the scene has reached: steps at its own pace times the speed chosen.
    let due = performance.now();
    let before = due;
    let step = 0;
    let frames = 0;
    try {
      while (!streaming.stop && light.connected) {
        freshenFeed(item, true); // asked for a place, if needed, when it started
        const now = performance.now();
        step += ((now - before) / 1000) * item.fps * streaming.speed;
        before = now;
        const frame = JSON.parse(bridge.stream_frame(key, clock(), step));
        if (frame.pixels) {
          if (big.player && big.player.item === item) {
            drawFrame($("big").getContext("2d"), fromHex(frame.pixels), $("big").width);
          }
          frames += 1;
        }
        for (const hex of frame.packets) await light.send(fromHex(hex), true);
        due = Math.max(due + 1000 / MAX_FPS, performance.now()); // don't race to catch up
        await sleep(due - performance.now());
      }
    } finally {
      const end = JSON.parse(bridge.stream_end(brightness));
      bridge.live_close(key);
      streaming.item = null;
      if (light.connected) await light.run(end);
      log(`stopped streaming ${item.name} after ${frames} frames`);
      updateDetail();
    }
  });
}

function stopStream() {
  streaming.stop = true;
}

async function sendSelected() {
  const item = selected;
  if (item.live) return streamSelected();
  await withLight(async () => {
    const steps = uploadSteps();
    $("progress").hidden = false;
    $("send-note").textContent = "Sending… keep this page open.";
    await light.run(steps, (share) => {
      const percent = Math.round(share * 100);
      $("progress").firstElementChild.style.width = `${percent}%`;
      setStatus("busy", `Sending ${item.name} ${percent}%`);
    });
    $("send-note").textContent = `${item.name} is on the light.`;
    toast(`Sent ${item.name}`);
  });
}

// Colour and presets ----------------------------------------------------------------

function updateColour() {
  const [hue, sat, bri] = ["hue", "sat", "col-bri"].map((id) => Number($(id).value));
  $("hue-out").textContent = `${hue}°`;
  $("sat-out").textContent = `${sat}%`;
  $("col-bri-out").textContent = `${bri}%`;
  $("pre-bri-out").textContent = `${$("pre-bri").value}%`;
  $("swatch").style.background = hsvToCss(hue, sat, 30 + 0.7 * bri);
}

function sendCommand(name, ...values) {
  return withLight(() => light.run(JSON.parse(bridge.command(name, ...values))));
}

function sendColour() {
  const [hue, sat, bri] = ["hue", "sat", "col-bri"].map((id) => Number($(id).value));
  save("colour", [hue, sat, bri]);
  return sendCommand("color", hue, sat, bri);
}

function presetNumber(change = 0) {
  const [low, high] = settings.presets;
  const value = Math.min(high, Math.max(low, (parseInt($("preset").value, 10) || low) + change));
  $("preset").value = value;
  return value;
}

// Live weather -------------------------------------------------------------------------

async function fetchWeather() {
  const lat = parseFloat($("lat").value);
  const lon = parseFloat($("lon").value);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
    toast("Enter a latitude and longitude, or use your location.", true);
    return;
  }
  save("place", { lat, lon, flag: $("flag").value });
  weatherFetched = Date.now();
  const button = $("fetch-weather");
  button.disabled = true;
  try {
    const query = { ...settings.weather_query, latitude: lat, longitude: lon };
    const response = await fetch(`${settings.weather_url}?${new URLSearchParams(query)}`);
    if (!response.ok) throw new Error(`Open-Meteo returned HTTP ${response.status}`);
    const item = decode(JSON.parse(bridge.live_weather(await response.text(), $("flag").value)));
    addItem(item);
    renderTabs();
    renderGallery();
    toast("Weather updated");
  } catch (error) {
    toast(`Could not get the weather: ${errorText(error)}`, true);
  } finally {
    button.disabled = false;
  }
}

function locate(then = () => {}) {
  if (!navigator.geolocation) {
    toast("This browser can't share its location.", true);
    return;
  }
  navigator.geolocation.getCurrentPosition(
    (position) => {
      // two decimals (about 1 km) are plenty for the weather
      $("lat").value = position.coords.latitude.toFixed(2);
      $("lon").value = position.coords.longitude.toFixed(2);
      fetchWeather().then(then);
    },
    (error) => toast(`No location: ${error.message}`, true),
    { maximumAge: 600000, timeout: 15000 },
  );
}

// Drawings: the editor, saving in this browser, files, links and suggestions ---------------
//
// A pixel is stored as the light stores it: a hue byte (degrees / 2), white or off.
// Python turns pixels into the drawing format (fairyctl/drawing.py) and checks it.

const PIXEL_OFF = 0xfe;
const PIXEL_WHITE = 0xff;
const MAX_FRAMES = 8;
const UNDO_LIMIT = 50;
const PALETTE = [0, 15, 25, 60, 90, 115, 140, 160, PIXEL_WHITE]; // red ... magenta, white
const REPO = "https://github.com/AndreasScheicher/fairyctl";

const editor = {
  id: null, // this browser's id for a saved drawing; null until saved
  by: "",
  frames: [blankFrame()],
  current: 0,
  colour: 25,
  tool: "pen",
  mirror: false,
  painting: false,
  last: null,
  undo: [],
  playTimer: 0,
};

function blankFrame() {
  return new Uint8Array(SIZE * SIZE).fill(PIXEL_OFF);
}

function pixelRgb(pixel) {
  if (pixel === PIXEL_OFF) return [0, 0, 0];
  if (pixel === PIXEL_WHITE) return [255, 255, 255];
  return hsvToRgb(pixel * 2, 100, 100);
}

function frameRgb(frame) {
  const rgb = new Uint8Array(SIZE * SIZE * 3);
  frame.forEach((pixel, i) => rgb.set(pixelRgb(pixel), i * 3));
  return rgb;
}

// Storage: saved drawings in this browser only ----------------------------------------------

function savedDrawings() {
  return load("drawings", {}); // id -> drawing file text
}

function storeDrawings(drawings) {
  try {
    localStorage.setItem("fairyctl.drawings", JSON.stringify(drawings));
    return true;
  } catch {
    return false;
  }
}

function mineItem(id, text) {
  const item = decode(JSON.parse(bridge.drawing_item(text, `mine/${id}`, "Mine")));
  item.localId = id;
  item.text = text;
  return item;
}

function loadMine() {
  for (const [id, text] of Object.entries(savedDrawings())) {
    try {
      addItem(mineItem(id, text));
    } catch (error) {
      log(`skipped a saved drawing: ${errorText(error)}`);
    }
  }
}

let draftTimer = 0;
function saveDraft() {
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => save("draft", editorState()), 300);
}

function editorState() {
  return {
    id: editor.id,
    by: editor.by,
    name: $("draw-name").value,
    speed: Number($("draw-speed").value),
    frames: editor.frames.map((f) => Array.from(f)),
  };
}

function restoreDraft() {
  const draft = load("draft", null);
  if (!draft || !Array.isArray(draft.frames) || !draft.frames.length) return;
  editor.id = draft.id || null;
  editor.by = draft.by || "";
  editor.frames = draft.frames.slice(0, MAX_FRAMES).map((f) => Uint8Array.from(f));
  $("draw-name").value = draft.name || "";
  $("draw-speed").value = draft.speed ?? 40;
}

// Drawing on the canvas ------------------------------------------------------------------------

function showEditor() {
  const canvas = $("paint");
  const size = Math.round(canvas.clientWidth * Math.min(window.devicePixelRatio || 1, 2));
  if (size > 0 && canvas.width !== size) canvas.width = canvas.height = size;
  $("draw-speed-out").textContent = `${$("draw-speed").value}%`;
  drawEditor();
  renderFrames();
}

function drawEditor() {
  const canvas = $("paint");
  const ctx = canvas.getContext("2d");
  const size = canvas.width;
  const cell = size / SIZE;
  const frame = editor.frames[editor.current];
  const playing = Boolean(editor.playTimer);
  const onion = $("onion").checked && !playing && editor.current > 0 ? editor.frames[editor.current - 1] : null;
  ctx.fillStyle = "#050608";
  ctx.fillRect(0, 0, size, size);
  for (let i = 0; i < SIZE * SIZE; i++) {
    const cx = ((i % SIZE) + 0.5) * cell;
    const cy = (Math.floor(i / SIZE) + 0.5) * cell;
    if (frame[i] !== PIXEL_OFF) {
      const [r, g, b] = pixelRgb(frame[i]);
      dot(ctx, cx, cy, cell * 0.5, `rgba(${r},${g},${b},0.22)`);
      dot(ctx, cx, cy, cell * 0.34, `rgb(${r},${g},${b})`);
    } else if (onion && onion[i] !== PIXEL_OFF) {
      const [r, g, b] = pixelRgb(onion[i]);
      dot(ctx, cx, cy, cell * 0.3, `rgba(${r},${g},${b},0.3)`);
    } else {
      dot(ctx, cx, cy, cell * 0.12, "#262c38");
    }
  }
  if (editor.mirror) {
    ctx.strokeStyle = "rgba(255, 181, 71, 0.45)";
    ctx.lineWidth = Math.max(1, size / 300);
    ctx.beginPath();
    ctx.moveTo(size / 2, 0);
    ctx.lineTo(size / 2, size);
    ctx.stroke();
  }
}

function renderFrames() {
  const strip = $("frames");
  strip.replaceChildren();
  editor.frames.forEach((frame, index) => {
    const button = document.createElement("button");
    button.setAttribute("aria-label", `Frame ${index + 1}`);
    button.setAttribute("aria-current", String(index === editor.current));
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 88;
    drawFrame(canvas.getContext("2d"), frameRgb(frame), 88, true);
    const number = document.createElement("span");
    number.textContent = index + 1;
    button.append(canvas, number);
    button.addEventListener("click", () => {
      stopPlaying();
      editor.current = index;
      showEditor();
    });
    strip.append(button);
  });
  $("frame-add").disabled = editor.frames.length >= MAX_FRAMES;
  $("frame-delete").disabled = editor.frames.length <= 1;
}

function changed() {
  drawEditor();
  const thumb = $("frames").children[editor.current]?.querySelector("canvas");
  if (thumb) drawFrame(thumb.getContext("2d"), frameRgb(editor.frames[editor.current]), thumb.width, true);
  saveDraft();
}

function remember() {
  editor.undo.push({ frames: editor.frames.map((f) => f.slice()), current: editor.current });
  if (editor.undo.length > UNDO_LIMIT) editor.undo.shift();
}

function undo() {
  const last = editor.undo.pop();
  if (!last) return;
  editor.frames = last.frames;
  editor.current = Math.min(last.current, last.frames.length - 1);
  showEditor();
  saveDraft();
}

function cellAt(event) {
  const box = $("paint").getBoundingClientRect();
  const clamp = (v) => Math.min(SIZE - 1, Math.max(0, Math.floor(v * SIZE)));
  return [clamp((event.clientX - box.left) / box.width), clamp((event.clientY - box.top) / box.height)];
}

function paint(x, y) {
  const frame = editor.frames[editor.current];
  const value = editor.tool === "erase" ? PIXEL_OFF : editor.colour;
  frame[y * SIZE + x] = value;
  if (editor.mirror) frame[y * SIZE + (SIZE - 1 - x)] = value;
}

function paintLine([x0, y0], [x1, y1]) {
  const steps = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
  for (let i = 0; i <= steps; i++) {
    paint(Math.round(x0 + ((x1 - x0) * i) / steps), Math.round(y0 + ((y1 - y0) * i) / steps));
  }
}

function fill(x, y) {
  const frame = editor.frames[editor.current];
  const target = frame[y * SIZE + x];
  const value = editor.colour;
  if (target === value) return;
  const stack = [[x, y]];
  while (stack.length) {
    const [cx, cy] = stack.pop();
    if (cx < 0 || cy < 0 || cx >= SIZE || cy >= SIZE || frame[cy * SIZE + cx] !== target) continue;
    frame[cy * SIZE + cx] = value;
    stack.push([cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]);
  }
}

function setTool(tool) {
  editor.tool = tool;
  document.querySelectorAll("[data-tool]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === tool)));
}

function setColour(pixel) {
  editor.colour = pixel;
  if (pixel !== PIXEL_WHITE) $("paint-hue").value = pixel;
  $("paint-hue-out").textContent = pixel === PIXEL_WHITE ? "white" : `${pixel * 2}°`;
  document.querySelectorAll("#palette button").forEach((b) =>
    b.setAttribute("aria-pressed", String(Number(b.dataset.pixel) === pixel)),
  );
  if (editor.tool === "erase" || editor.tool === "pick") setTool("pen");
}

function onPointerDown(event) {
  event.preventDefault();
  stopPlaying();
  try {
    $("paint").setPointerCapture(event.pointerId); // keep drawing when the finger leaves the canvas
  } catch {
    // the pointer is already gone
  }
  const [x, y] = cellAt(event);
  const frame = editor.frames[editor.current];
  if (editor.tool === "pick") {
    if (frame[y * SIZE + x] !== PIXEL_OFF) setColour(frame[y * SIZE + x]);
    setTool("pen");
    return;
  }
  remember();
  if (editor.tool === "fill") {
    fill(x, y);
    if (editor.mirror) fill(SIZE - 1 - x, y);
  } else {
    editor.painting = true;
    editor.last = [x, y];
    paint(x, y);
  }
  changed();
}

function onPointerMove(event) {
  if (!editor.painting) return;
  const cell = cellAt(event);
  if (cell[0] === editor.last[0] && cell[1] === editor.last[1]) return;
  paintLine(editor.last, cell);
  editor.last = cell;
  changed();
}

function stopPainting() {
  editor.painting = false;
}

// Frames and playback ---------------------------------------------------------------------------

function addFrame() {
  if (editor.frames.length >= MAX_FRAMES) return;
  stopPlaying();
  remember();
  editor.frames.splice(editor.current + 1, 0, editor.frames[editor.current].slice());
  editor.current += 1;
  showEditor();
  saveDraft();
}

function deleteFrame() {
  if (editor.frames.length <= 1) return;
  stopPlaying();
  remember();
  editor.frames.splice(editor.current, 1);
  editor.current = Math.min(editor.current, editor.frames.length - 1);
  showEditor();
  saveDraft();
}

function togglePlay() {
  if (editor.playTimer) {
    stopPlaying();
    return;
  }
  if (editor.frames.length < 2) {
    toast("Add a frame to make an animation.");
    return;
  }
  $("play").setAttribute("aria-pressed", "true");
  $("play").textContent = "Stop";
  const step = () => {
    editor.current = (editor.current + 1) % editor.frames.length;
    drawEditor();
    editor.playTimer = setTimeout(step, frameInterval(Number($("draw-speed").value)));
  };
  editor.playTimer = setTimeout(step, 0);
}

function stopPlaying() {
  if (!editor.playTimer) return;
  clearTimeout(editor.playTimer);
  editor.playTimer = 0;
  $("play").setAttribute("aria-pressed", "false");
  $("play").textContent = "Play";
  showEditor();
}

// Saving, opening and sharing -------------------------------------------------------------------

function drawingText() {
  const name = $("draw-name").value.trim() || "Untitled";
  const frames = JSON.stringify(editor.frames.map((f) => Array.from(f)));
  return bridge.save_drawing(name, Number($("draw-speed").value), editor.by, frames);
}

function saveDrawing() {
  let text;
  try {
    text = drawingText();
  } catch (error) {
    toast(errorText(error), true);
    return null;
  }
  editor.id = editor.id || (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
  const drawings = savedDrawings();
  drawings[editor.id] = text;
  if (!storeDrawings(drawings)) {
    toast("This browser won't store drawings here. Export it to keep it.", true);
  }
  const item = mineItem(editor.id, text);
  addItem(item);
  renderTabs();
  saveDraft();
  toast(`Saved ${item.name}`);
  return item;
}

function openInEditor(text, id = null) {
  const opened = JSON.parse(bridge.open_drawing(text)); // throws if it isn't a drawing
  stopPlaying();
  editor.id = id;
  editor.by = opened.drawing.by || "";
  editor.frames = opened.pixels.map((f) => Uint8Array.from(f));
  editor.current = 0;
  editor.undo = [];
  $("draw-name").value = opened.drawing.name;
  $("draw-speed").value = opened.drawing.speed;
  closeDetail();
  showView("Draw");
  saveDraft();
}

function newDrawing() {
  if (editor.frames.some((f) => f.some((p) => p !== PIXEL_OFF)) && !confirm("Start a new drawing? Save this one first if you want to keep it.")) {
    return;
  }
  stopPlaying();
  editor.id = null;
  editor.by = "";
  editor.frames = [blankFrame()];
  editor.current = 0;
  editor.undo = [];
  $("draw-name").value = "";
  showEditor();
  saveDraft();
}

function slug(name) {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "drawing";
}

function exportDrawing(text) {
  const name = JSON.parse(text).name;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  link.download = `${slug(name)}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function importFile(file) {
  try {
    openInEditor(await file.text());
    toast("Opened. Save it to keep it in this browser.");
  } catch (error) {
    toast(`Not a drawing: ${errorText(error)}`, true);
  }
}

// Share links carry the drawing after "#", which browsers never send to the server.
async function packLink(text) {
  const compact = JSON.stringify(JSON.parse(text));
  const stream = new Blob([compact]).stream().pipeThrough(new CompressionStream("deflate-raw"));
  const bytes = new Uint8Array(await new Response(stream).arrayBuffer());
  const base64 = btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
  return `${location.origin}${location.pathname}#draw=${base64}`;
}

async function unpackLink(data) {
  const base64 = data.replaceAll("-", "+").replaceAll("_", "/");
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return new Response(stream).text();
}

async function shareDrawing(text) {
  const url = await packLink(text);
  const title = JSON.parse(text).name;
  if (navigator.share) {
    try {
      await navigator.share({ title, url });
      return;
    } catch (error) {
      if (error.name === "AbortError") return;
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    toast("Link copied");
  } catch {
    prompt("Copy this link:", url);
  }
}

async function openSharedLink() {
  const match = location.hash.match(/^#draw=([\w-]+)$/);
  if (!match) return;
  history.replaceState(null, "", location.pathname + location.search); // a reload won't reopen it
  try {
    openInEditor(await unpackLink(match[1]));
    toast("Opened a shared drawing. Save it to keep it.");
  } catch (error) {
    toast(`That link has no drawing: ${errorText(error)}`, true);
  }
}

function suggestDrawing(text) {
  const ok = confirm(
    "This opens GitHub with your drawing filled in. Nothing is sent until you submit " +
      "the issue there, and then it's public under your GitHub account. Continue?",
  );
  if (!ok) return;
  const name = JSON.parse(text).name;
  const query = new URLSearchParams({ template: "drawing.yml", title: `Drawing: ${name}`, drawing: text });
  window.open(`${REPO}/issues/new?${query}`, "_blank", "noopener");
}

function deleteDrawing(item) {
  if (!confirm(`Delete ${item.name} from this browser?`)) return;
  const drawings = savedDrawings();
  delete drawings[item.localId];
  storeDrawings(drawings);
  if (editor.id === item.localId) editor.id = null;
  removeItem(item.id);
  closeDetail();
  renderTabs();
  renderGallery();
}

function actionButton(label, action) {
  const button = document.createElement("button");
  button.className = "button";
  button.textContent = label;
  button.addEventListener("click", action);
  return button;
}

function detailActions(item) {
  if (item.group === "Mine") {
    return [
      actionButton("Edit", () => openInEditor(item.text, item.localId)),
      actionButton("Share link", () => shareDrawing(item.text)),
      actionButton("Export", () => exportDrawing(item.text)),
      actionButton("Suggest for the library", () => suggestDrawing(item.text)),
      actionButton("Delete", () => deleteDrawing(item)),
    ];
  }
  if (item.group === "Drawings") {
    const text = () => bridge.library_drawing(item.id.split("/")[1]);
    return [
      actionButton("Edit a copy", () => openInEditor(text())),
      actionButton("Export", () => exportDrawing(text())),
    ];
  }
  return [];
}

function wireEditor() {
  const canvas = $("paint");
  canvas.addEventListener("pointerdown", onPointerDown);
  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerup", stopPainting);
  canvas.addEventListener("pointercancel", stopPainting);
  window.addEventListener("resize", () => view === "Draw" && showEditor());

  document.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => setTool(b.dataset.tool)));
  $("mirror").addEventListener("click", () => {
    editor.mirror = !editor.mirror;
    $("mirror").setAttribute("aria-pressed", String(editor.mirror));
    drawEditor();
  });
  $("undo").addEventListener("click", undo);
  for (const pixel of PALETTE) {
    const button = document.createElement("button");
    button.dataset.pixel = pixel;
    button.style.background = `rgb(${pixelRgb(pixel).join(", ")})`;
    button.setAttribute("aria-label", pixel === PIXEL_WHITE ? "White" : `Hue ${pixel * 2}`);
    button.addEventListener("click", () => setColour(pixel));
    $("palette").append(button);
  }
  $("paint-hue").addEventListener("input", () => setColour(Number($("paint-hue").value)));
  $("onion").addEventListener("change", drawEditor);

  $("frame-add").addEventListener("click", addFrame);
  $("frame-delete").addEventListener("click", deleteFrame);
  $("play").addEventListener("click", togglePlay);
  $("draw-name").addEventListener("input", saveDraft);
  $("draw-speed").addEventListener("input", () => {
    $("draw-speed-out").textContent = `${$("draw-speed").value}%`;
    saveDraft();
  });
  $("draw-save").addEventListener("click", saveDrawing);
  $("draw-send").addEventListener("click", () => {
    const item = saveDrawing();
    if (item) openDetail(item);
  });
  $("draw-new").addEventListener("click", newDrawing);
  $("draw-clear").addEventListener("click", () => {
    remember();
    editor.frames[editor.current].fill(PIXEL_OFF);
    changed();
  });
  $("draw-import").addEventListener("click", () => $("import-file").click());
  $("import-file").addEventListener("change", (event) => {
    const [file] = event.target.files;
    if (file) importFile(file);
    event.target.value = "";
  });
  window.addEventListener("hashchange", openSharedLink);
  setColour(editor.colour);
}

// Games: Python plays each tick and, on the light, picks the packets; this page keeps
// the pace and reads the buttons from the keyboard, the touch pad or a gamepad.

const KEYS = {
  ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
  w: "up", s: "down", a: "left", d: "right",
  " ": "a", z: "a", Enter: "a", x: "b",
};
// The standard gamepad layout: d-pad buttons 12 to 15; the face buttons are A and B.
const PAD_BUTTONS = { 12: "up", 13: "down", 14: "left", 15: "right", 0: "a", 3: "a", 1: "b", 2: "b" };
const STICK = 0.5; // how far a stick goes before it counts as a direction

let gameList = [];
const game = { info: null, running: false, stop: false, wakeLock: null };
const buttons = { pressed: [], held: new Set(), gamepad: new Set(), dpad: null };

function press(button) {
  if (buttons.held.has(button)) return;
  buttons.pressed.push(button);
  buttons.held.add(button);
}

function release(button) {
  buttons.held.delete(button);
}

function releaseAll() {
  buttons.held.clear();
  buttons.gamepad.clear();
  setDpad(null);
}

function bests() {
  return load("bests", {});
}

function showGame(name) {
  if (game.running) return;
  game.info = gameList.find((g) => g.name === name) || gameList[0];
  save("game", game.info.name);
  const { info } = game;
  $("game-title").textContent = info.name[0].toUpperCase() + info.name.slice(1);
  $("game-about").textContent = info.about;
  $("game-controls").textContent = info.controls;
  $("games").dataset.touch = info.touch;
  $("touch-hint").textContent = info.touch_help;
  $("game-score").textContent = "0";
  $("game-best").textContent = bests()[info.name] || 0;
  const first = bridge.game_open(info.name, randomSeed());
  drawFrame($("game-canvas").getContext("2d"), fromHex(first), $("game-canvas").width);
  $("game-picker").replaceChildren(
    ...gameList.map((g) => tabButton(g.name, g === info, () => showGame(g.name))),
  );
}

function randomSeed() {
  return Math.floor(Math.random() * 2 ** 31);
}

function updateGameButtons() {
  $("game-play").hidden = $("game-stream").hidden = game.running;
  $("game-stop").hidden = !game.running;
  document.body.classList.toggle("playing", game.running);
}

// Play here, or on the light too (streamed). Each tick: read the buttons, play, draw, send.
async function playGame(onLight) {
  if (game.running) return;
  const { info } = game;
  const run = async () => {
    bridge.game_open(info.name, randomSeed(), bests()[info.name] || 0);
    if (onLight) {
      await light.run(JSON.parse(bridge.stream_begin(100, clock())));
      Object.assign(streaming, { item: { name: info.name }, stop: false });
      setBusy(true);
    }
    Object.assign(game, { running: true, stop: false });
    updateGameButtons();
    releaseAll();
    keepAwake(true);
    log(`playing ${info.name}${onLight ? " on the light" : ""}`);
    const canvas = $("game-canvas");
    let due = performance.now();
    try {
      while (!game.stop && !(onLight && (streaming.stop || !light.connected))) {
        if (!document.hidden) {
          pollGamepad();
          const pressed = JSON.stringify(buttons.pressed);
          buttons.pressed = [];
          const tick = JSON.parse(bridge.game_tick(pressed, JSON.stringify([...buttons.held]), clock()));
          drawFrame(canvas.getContext("2d"), fromHex(tick.pixels), canvas.width);
          showScore(info, tick);
          for (const hex of tick.packets) await light.send(fromHex(hex), true);
        }
        due = Math.max(due + 1000 / info.fps, performance.now()); // don't race to catch up
        await sleep(due - performance.now());
      }
    } finally {
      game.running = false;
      keepAwake(false);
      updateGameButtons();
      if (onLight) {
        const end = JSON.parse(bridge.stream_end(100));
        streaming.item = null;
        if (light.connected) await light.run(end);
      }
      log(`stopped ${info.name}`);
    }
  };
  if (onLight) await withLight(run);
  else await run();
}

function showScore(info, tick) {
  $("game-score").textContent = tick.score;
  const all = bests();
  if (tick.best > (all[info.name] || 0)) {
    all[info.name] = tick.best;
    save("bests", all);
  }
  $("game-best").textContent = all[info.name] || 0;
}

function stopGame() {
  game.stop = true;
}

// Phones dim and sleep without a touch for a while, which would end a stream mid-game.
async function keepAwake(on) {
  try {
    if (on && navigator.wakeLock) game.wakeLock = await navigator.wakeLock.request("screen");
    else if (!on && game.wakeLock) await game.wakeLock.release();
  } catch {
    // not allowed here: the screen may dim, that's all
  }
}

function onKey(event, down) {
  if (view !== "Games" || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.target.closest && event.target.closest("input, select, textarea")) return;
  const button = KEYS[event.key] || KEYS[event.key.toLowerCase()];
  if (!button) return;
  event.preventDefault(); // no scrolling with the arrows or the space bar
  if (!down) release(button);
  else if (!event.repeat) press(button);
}

function pollGamepad() {
  const pads = navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : [];
  if (!pads.length) return;
  const pad = pads[0];
  const now = new Set();
  for (const [index, button] of Object.entries(PAD_BUTTONS)) {
    if (pad.buttons[index] && pad.buttons[index].pressed) now.add(button);
  }
  const [x = 0, y = 0] = pad.axes;
  if (x < -STICK) now.add("left");
  if (x > STICK) now.add("right");
  if (y < -STICK) now.add("up");
  if (y > STICK) now.add("down");
  for (const button of now) if (!buttons.gamepad.has(button)) press(button);
  for (const button of buttons.gamepad) if (!now.has(button)) release(button);
  buttons.gamepad = now;
}

// The touch pad: a round d-pad to slide a thumb around on, and A and B.
function dpadDirection(event) {
  const box = $("dpad").getBoundingClientRect();
  const dx = event.clientX - (box.left + box.width / 2);
  const dy = event.clientY - (box.top + box.height / 2);
  if (Math.hypot(dx, dy) < box.width * 0.14) return null; // the middle is neutral
  if (Math.abs(dx) > Math.abs(dy)) return dx < 0 ? "left" : "right";
  return dy < 0 ? "up" : "down";
}

function setDpad(direction) {
  if (direction === buttons.dpad) return;
  if (buttons.dpad) release(buttons.dpad);
  buttons.dpad = direction;
  if (direction) {
    press(direction);
    if (navigator.vibrate) navigator.vibrate(8);
  }
  $("dpad").querySelectorAll("span").forEach((el) => el.classList.toggle("on", el.dataset.dir === direction));
}

// Touch gestures, for the games that don't use the pad: how each game is played by
// touch comes from Python (GameInfo.touch). Gestures become the same button presses
// as keys, so the games don't know the difference. Drags are relative, so the
// finger can be anywhere: on the screen, or below it, out of the way.
const TAP_MS = 250; // shorter, without moving: a tap, which presses A
const FLICK_MS = 300; // a drag down this quick and long presses B (drop, in Blocks)
const FLICK_CELLS = 3;
const SWIPE_CELLS = 1.5; // how far a finger moves before a swipe counts
const gesture = { id: null };

function touchMode() {
  return game.info ? game.info.touch : "pad";
}

function cellSize() {
  return $("game-canvas").getBoundingClientRect().width / SIZE; // a pixel on screen
}

function step(button) {
  buttons.pressed.push(button); // a press, without holding the button
  gesture.moved = true;
}

function onGestureStart(event) {
  const mode = touchMode();
  if (!game.running || mode === "pad" || event.pointerType === "mouse" || gesture.id !== null) return;
  event.preventDefault();
  event.currentTarget.setPointerCapture(event.pointerId);
  Object.assign(gesture, {
    id: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    startY: event.clientY,
    start: performance.now(),
    moved: false,
    axis: null,
  });
  if (mode !== "swipe") buttons.held.add("a"); // Invaders fires while the finger is down
}

function onGestureMove(event) {
  if (event.pointerId !== gesture.id) return;
  const mode = touchMode();
  const cell = cellSize();
  const dx = event.clientX - gesture.x;
  const dy = event.clientY - gesture.y;
  if (mode === "swipe") {
    if (Math.max(Math.abs(dx), Math.abs(dy)) < cell * SWIPE_CELLS) return;
    step(Math.abs(dx) > Math.abs(dy) ? (dx < 0 ? "left" : "right") : dy < 0 ? "up" : "down");
    [gesture.x, gesture.y] = [event.clientX, event.clientY]; // keep going: another turn
    return;
  }
  if (mode === "drag-y") {
    gesture.y = drag(gesture.y, event.clientY, cell, "up", "down");
    return;
  }
  // drag-x: sideways moves; down lowers (Blocks). Each drag sticks to the way it
  // set off, so moving sideways doesn't lower a shape by accident.
  if (!gesture.axis && Math.max(Math.abs(dx), Math.abs(dy)) >= cell) {
    gesture.axis = Math.abs(dx) >= Math.abs(dy) ? "x" : "y";
  }
  if (gesture.axis === "x") gesture.x = drag(gesture.x, event.clientX, cell, "left", "right");
  if (gesture.axis === "y") gesture.y = drag(gesture.y, event.clientY, cell, null, "down");
}

// Press `back` or `forth` once for each cell the finger moved; returns the new anchor.
function drag(anchor, position, cell, back, forth) {
  while (position - anchor >= cell) {
    step(forth);
    anchor += cell;
  }
  while (anchor - position >= cell) {
    if (back) step(back);
    anchor -= cell;
  }
  return anchor;
}

function onGestureEnd(event) {
  if (event.pointerId !== gesture.id) return;
  const quick = performance.now() - gesture.start;
  const down = event.clientY - gesture.startY;
  if (touchMode() === "drag-x" && quick < FLICK_MS && down > cellSize() * FLICK_CELLS) step("b");
  else if (!gesture.moved && quick < TAP_MS) step("a");
  buttons.held.delete("a");
  gesture.id = null;
}

function wireGestures() {
  const area = document.querySelector(".game-main");
  area.addEventListener("pointerdown", onGestureStart);
  area.addEventListener("pointermove", onGestureMove);
  for (const type of ["pointerup", "pointercancel"]) area.addEventListener(type, onGestureEnd);
}

// Remote: the menu the light's own remote steers (fairyctl.menu), tried out here.
// Python draws each picture; this page keeps the pace and turns clicks and keys into
// the remote's three clean buttons, plus its shortcut buttons.

const REMOTE_FPS = 30;
const REMOTE_KEYS = { ArrowLeft: "left", ArrowRight: "right", Enter: "ok", " ": "ok" };
// The remote's shortcut buttons, by their picture, and the category each opens.
const SHORTCUTS = [
  ["❤️", "Favourites"], ["🎅", "Christmas"], ["🐾", "Life"], ["🔲", "Computing"],
  ["🎆", "Ambient"], ["T", "Maths"], ["🏪", "Machines"], ["🎃", "Space"],
  ["🎨", "Physics"], ["🎵", "Quantum"], ["⬇️", "Earth"],
];
const remote = { opened: false, last: 0, notes: [] }; // notes: notifications while streaming

function showRemote() {
  if (!remote.opened) {
    const place = load("place", null);
    const home = place ? JSON.stringify([place.lat, place.lon]) : "";
    bridge.menu_open(randomSeed(), home, -new Date().getTimezoneOffset(), clock());
    remote.opened = true;
    setCorners();
  }
  requestAnimationFrame(remoteTick);
}

function remoteTick(time) {
  if (view !== "Remote") return;
  const streamingMenu = streaming.item && streaming.item.menu; // the stream draws then
  if (!streamingMenu && !document.hidden && time - remote.last >= 1000 / REMOTE_FPS) {
    remote.last = time;
    showRemoteFrame(JSON.parse(bridge.menu_frame(clock())));
  }
  requestAnimationFrame(remoteTick);
}

function showRemoteFrame(frame) {
  const canvas = $("remote-canvas");
  drawFrame(canvas.getContext("2d"), fromHex(frame.pixels), canvas.width);
  $("remote-label").textContent = frame.browsing ? `Menu · ${frame.label}` : frame.label;
  // The menu's own settings may have switched a corner: keep the boxes in step.
  $("corner-weather").checked = frame.corners.weather;
  $("corner-tram").checked = frame.corners.tram;
}

// Stream the menu: Python draws it and picks the packets, as for a live scene, and the
// light's notifications come back to Python, where its remote's presses steer the menu.
async function streamRemote() {
  await withLight(async () => {
    if (!remote.opened) showRemote();
    remote.notes = [];
    await light.run(JSON.parse(bridge.menu_stream_begin(clock())));
    Object.assign(streaming, { item: { name: "the menu", menu: true }, stop: false });
    setBusy(true);
    updateRemoteButtons();
    log("streaming the menu");
    let due = performance.now();
    let paused = false; // the light was switched off with its remote
    try {
      while (!streaming.stop && light.connected) {
        for (const hex of remote.notes.splice(0)) {
          const note = JSON.parse(bridge.menu_notified(hex, clock()));
          if (note.status) log(`remote: ${note.pressed || "-"} (${note.status})`);
          paused = note.action === "stop" || (paused && note.action !== "restart");
          if (note.action === "restart") await light.run(JSON.parse(bridge.menu_stream_begin(clock())));
          for (const packet of note.packets || []) await light.send(fromHex(packet), true);
        }
        const frame = JSON.parse(bridge.menu_stream_frame(clock(), !paused));
        if (!document.hidden) showRemoteFrame(frame);
        for (const hex of frame.packets) await light.send(fromHex(hex), true);
        due = Math.max(due + 1000 / MAX_FPS, performance.now()); // don't race to catch up
        await sleep(due - performance.now());
      }
    } finally {
      const end = JSON.parse(bridge.stream_end(settings.menu_brightness));
      streaming.item = null;
      if (light.connected && !paused) await light.run(end);
      updateRemoteButtons();
      log("stopped streaming the menu");
    }
  });
}

function updateRemoteButtons() {
  const on = Boolean(streaming.item && streaming.item.menu);
  $("remote-stream").hidden = on;
  $("remote-stop").hidden = !on;
}

function remotePress(button) {
  if (!remote.opened) return;
  bridge.menu_press(button, clock());
  const el = document.querySelector(`[data-menu="${button}"]`);
  el.classList.add("on");
  setTimeout(() => el.classList.remove("on"), 150);
}

function setCorners() {
  const corners = { weather: $("corner-weather").checked, tram: $("corner-tram").checked };
  save("menu-corners", corners);
  if (remote.opened) bridge.menu_corners(corners.weather, corners.tram);
}

function wireRemote() {
  $("remote-stream").addEventListener("click", streamRemote);
  $("remote-stop").addEventListener("click", stopStream);
  document.querySelectorAll("[data-menu]").forEach((button) =>
    button.addEventListener("click", () => remotePress(button.dataset.menu)),
  );
  $("remote-shortcuts").replaceChildren(
    ...SHORTCUTS.map(([picture, group]) => {
      const button = document.createElement("button");
      button.textContent = picture;
      button.title = button.ariaLabel = `${group}`;
      button.addEventListener("click", () => remote.opened && bridge.menu_jump(group, clock()));
      return button;
    }),
  );
  const corners = load("menu-corners", { weather: false, tram: false });
  $("corner-weather").checked = corners.weather;
  $("corner-tram").checked = corners.tram;
  for (const id of ["corner-weather", "corner-tram"]) $(id).addEventListener("change", setCorners);
  document.addEventListener("keydown", (event) => {
    if (view !== "Remote" || event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
    if (event.target.closest && event.target.closest("input, select, textarea")) return;
    const button = REMOTE_KEYS[event.key];
    if (!button) return;
    event.preventDefault();
    remotePress(button);
  });
}

function wireGames() {
  wireGestures();
  document.addEventListener("keydown", (event) => onKey(event, true));
  document.addEventListener("keyup", (event) => onKey(event, false));
  window.addEventListener("blur", releaseAll);
  $("game-play").addEventListener("click", () => playGame(false));
  $("game-stream").addEventListener("click", () => playGame(true));
  $("game-stop").addEventListener("click", stopGame);

  const dpad = $("dpad");
  dpad.addEventListener("pointerdown", (event) => {
    dpad.setPointerCapture(event.pointerId);
    setDpad(dpadDirection(event));
  });
  dpad.addEventListener("pointermove", (event) => {
    if (dpad.hasPointerCapture(event.pointerId)) setDpad(dpadDirection(event));
  });
  for (const type of ["pointerup", "pointercancel"]) dpad.addEventListener(type, () => setDpad(null));
  document.querySelectorAll(".pad-button").forEach((el) => {
    el.addEventListener("pointerdown", (event) => {
      el.setPointerCapture(event.pointerId);
      el.classList.add("on");
      press(el.dataset.button);
      if (navigator.vibrate) navigator.vibrate(8);
    });
    for (const type of ["pointerup", "pointercancel"]) {
      el.addEventListener(type, () => {
        el.classList.remove("on");
        release(el.dataset.button);
      });
    }
  });
  document.querySelector(".game-main").addEventListener("contextmenu", (event) => event.preventDefault());
}

// Start ----------------------------------------------------------------------------------

function wire() {
  $("connect").addEventListener("click", () => {
    if (light.connected) {
      light.device.gatt.disconnect();
      return;
    }
    withLight(async () => {});
  });
  $("search-all").addEventListener("click", () =>
    withLight(async () => {}, () => light.choose(true)),
  );
  document.querySelectorAll("[data-command]").forEach((button) =>
    button.addEventListener("click", () => sendCommand(button.dataset.command)),
  );

  $("close").addEventListener("click", closeDetail);
  $("detail").addEventListener("click", (event) => {
    if (event.target === $("detail")) closeDetail();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("detail").hidden) closeDetail();
  });
  for (const id of ["bri", "speed", "effect"]) $(id).addEventListener("input", updateDetail);
  $("send").addEventListener("click", sendSelected);
  $("stop").addEventListener("click", stopStream);
  $("stop-stream").addEventListener("click", stopStream);

  for (const id of ["hue", "sat", "col-bri", "pre-bri"]) $(id).addEventListener("input", updateColour);
  $("send-colour").addEventListener("click", sendColour);
  for (const [hue, sat] of QUICK_COLOURS) {
    const button = document.createElement("button");
    button.style.background = hsvToCss(hue, sat, 100);
    button.setAttribute("aria-label", sat ? `Hue ${hue}` : "White");
    button.addEventListener("click", () => {
      $("hue").value = hue;
      $("sat").value = sat;
      updateColour();
      sendColour();
    });
    $("quick").append(button);
  }
  $("preset-down").addEventListener("click", () => presetNumber(-1));
  $("preset-up").addEventListener("click", () => presetNumber(1));
  $("send-preset").addEventListener("click", () =>
    sendCommand("preset", presetNumber(), 100, Number($("pre-bri").value)),
  );

  $("locate").addEventListener("click", () => locate());
  $("fetch-weather").addEventListener("click", fetchWeather);
}

async function boot() {
  const text = $("boot-text");
  if (!navigator.bluetooth) $("unsupported").hidden = false;
  wire();
  wireEditor();
  wireGames();
  wireRemote();
  // Fetched while Python loads. latest.json only exists on the published site.
  const archive = fetch("fairyctl.zip").then((response) => {
    if (!response.ok) throw new Error(`fairyctl.zip: HTTP ${response.status}`);
    return response.arrayBuffer();
  });
  archive.catch(() => {}); // reported below, once Python is there to wait for it
  const news = fetch("latest.json")
    .then((response) => (response.ok ? response.json() : null))
    .catch(() => null);
  try {
    const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
    text.textContent = "Loading fairyctl…";
    pyodide.unpackArchive(await archive, "zip", { extractDir: "/fairyctl-src" });
    pyodide.runPython("import sys; sys.path.insert(0, '/fairyctl-src')");
    bridge = pyodide.pyimport("fairyctl.app.bridge");
    settings = JSON.parse(bridge.light_settings());
    items = JSON.parse(bridge.items()); // their frames are drawn when needed: loadLoops
    liveItems = JSON.parse(bridge.live_scenes()).map((scene) => ({ ...scene, live: true }));
    latest = (await news) || latest;
    gameList = JSON.parse(bridge.game_list());
    loadMine();
    restoreDraft();
  } catch (error) {
    $("boot").querySelector(".spinner").hidden = true;
    text.textContent = `Could not start: ${errorText(error)}`;
    return;
  }

  for (const effect of settings.effects) $("effect").add(new Option(effect.replace("_", " "), effect));
  for (const code of settings.flags) $("flag").add(new Option(code.toUpperCase(), code));
  const place = load("place", null);
  if (place) {
    $("lat").value = place.lat;
    $("lon").value = place.lon;
    $("flag").value = place.flag || "";
  }
  const [hue, sat, bri] = load("colour", [30, 100, 100]);
  Object.entries({ hue, sat, "col-bri": bri }).forEach(([id, value]) => ($(id).value = value));
  updateColour();

  const savedTabs = load("tabs", {});
  for (const [name, list] of [["Loops", items], ["Live", liveItems]]) {
    if (groups(list).includes(savedTabs[name])) groupTab[name] = savedTabs[name];
  }
  setBusy(false);
  $("boot").hidden = true;
  showView(viewNames()[0]); // Latest if there's anything new, else Top
  requestAnimationFrame(tick);
  loadLoops();
  openSharedLink();
}

boot();
