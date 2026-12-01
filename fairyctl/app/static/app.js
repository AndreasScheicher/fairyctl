// fairyctl in the browser: Python (Pyodide) draws the scenes and builds every packet;
// this file shows the previews and writes the packets with Web Bluetooth.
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

let bridge = null;
let settings = null;
let items = [];
let currentTab = "All";
let selected = null;
let busy = false;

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

function today() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// The light's speed setting has no documented unit; this is a rough match by eye.
function frameInterval(speed) {
  return 1000 - 8.5 * speed;
}

function hsvToCss(hue, saturation, value) {
  const s = saturation / 100;
  const v = value / 100;
  const f = (n) => {
    const k = (n + hue / 60) % 6;
    return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1))));
  };
  return `rgb(${f(5)}, ${f(3)}, ${f(1)})`;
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
        const bytes = new Uint8Array(event.target.value.buffer);
        log(`<- ${bridge.describe(toHex(bytes).replaceAll(" ", ""))}`);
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

  async send(packet) {
    log(`-> ${shortHex(packet)}`);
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
  document
    .querySelectorAll(".needs-light, .power .button, #connect, #search-all")
    .forEach((el) => (el.disabled = !usable || busy));
  updateStatus();
}

// Run an action that talks to the light: connect if needed, one at a time, errors shown.
async function withLight(action, connect = () => light.ensure()) {
  if (busy) return;
  setBusy(true);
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

function tick(now) {
  for (const p of players) {
    if (!p.visible) continue;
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
});

// Gallery ------------------------------------------------------------------------

const cards = new Map(); // item id -> card element

function groups() {
  const names = [];
  for (const item of items) if (!names.includes(item.group)) names.push(item.group);
  return names;
}

function renderTabs() {
  const nav = $("tabs");
  nav.replaceChildren();
  nav.setAttribute("role", "tablist");
  const tabs = [["All", items.length], ...groups().map((g) => [g, items.filter((i) => i.group === g).length]), ["Colour", null]];
  for (const [name, count] of tabs) {
    const button = document.createElement("button");
    button.className = "tab";
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(name === currentTab));
    button.textContent = name;
    if (count !== null) {
      const small = document.createElement("span");
      small.className = "count";
      small.textContent = count;
      button.append(small);
    }
    button.addEventListener("click", () => showTab(name));
    nav.append(button);
  }
}

function showTab(name) {
  currentTab = name;
  save("tab", name);
  renderTabs();
  const colour = name === "Colour";
  $("colour").hidden = !colour;
  $("gallery").hidden = colour;
  $("weather-live").hidden = name !== "Weather";
  if (!colour) renderGallery();
}

function card(item) {
  if (cards.has(item.id)) return cards.get(item.id);
  const el = document.createElement("button");
  el.className = "card";
  el.classList.toggle("live", item.name === "live");
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = Math.round(170 * Math.min(window.devicePixelRatio || 1, 2));
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", `${item.name} preview`);
  const name = document.createElement("span");
  name.className = "card-name";
  name.textContent = item.name;
  const meta = document.createElement("span");
  meta.className = "card-meta";
  const frames = item.pixels.length;
  meta.innerHTML = `<span>${frames === 1 ? "picture" : `${frames} frames`}</span><span>${item.group}</span>`;
  el.append(canvas, name, meta);
  el.addEventListener("click", () => openDetail(item));
  el.player = player(canvas, item, () => item.speed);
  el.player.visible = false; // animates once the observer sees it; until then, frame one
  canvas.getContext("2d").drawImage(frameImage(item, 0, canvas.width), 0, 0);
  el.player.drawn = 0;
  players.add(el.player);
  watcher.observe(el);
  cards.set(item.id, el);
  return el;
}

function renderGallery() {
  const shown = currentTab === "All" ? items : items.filter((i) => i.group === currentTab);
  $("gallery").replaceChildren(...shown.map(card));
}

function addItem(item) {
  const old = items.findIndex((i) => i.id === item.id);
  const oldCard = cards.get(item.id);
  if (oldCard) {
    players.delete(oldCard.player);
    watcher.unobserve(oldCard);
    cards.delete(item.id);
  }
  if (old >= 0) items[old] = item;
  else items.splice(items.findIndex((i) => i.group === item.group), 0, item); // first in its group
}

// Detail sheet -------------------------------------------------------------------

const big = { player: null };

function openDetail(item) {
  selected = item;
  const still = item.pixels.length === 1;
  $("detail-group").textContent = item.group;
  $("detail-title").textContent = item.name;
  $("bri").value = item.brightness;
  $("speed").value = item.speed;
  $("effect").value = "still";
  $("effect-row").hidden = !still;
  $("speed-label").textContent = still ? "Effect speed" : "Frame speed";
  $("progress").hidden = true;
  $("send-note").textContent = "";
  updateDetail();

  if (big.player) players.delete(big.player);
  big.player = player($("big"), item, () => Number($("speed").value));
  players.add(big.player);
  $("detail").hidden = false;
  $("close").focus();
}

function updateDetail() {
  const item = selected;
  if (!item) return;
  $("bri-out").textContent = `${$("bri").value}%`;
  $("speed-out").textContent = `${$("speed").value}%`;
  $("big").style.filter = `brightness(${0.35 + 0.65 * (Number($("bri").value) / 100)})`;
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

function closeDetail() {
  $("detail").hidden = true;
  if (big.player) players.delete(big.player);
  big.player = null;
}

async function sendSelected() {
  const item = selected;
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

function locate() {
  if (!navigator.geolocation) {
    toast("This browser can't share its location.", true);
    return;
  }
  navigator.geolocation.getCurrentPosition(
    (position) => {
      // two decimals (about 1 km) are plenty for the weather
      $("lat").value = position.coords.latitude.toFixed(2);
      $("lon").value = position.coords.longitude.toFixed(2);
      fetchWeather();
    },
    (error) => toast(`No location: ${error.message}`, true),
    { maximumAge: 600000, timeout: 15000 },
  );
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

  $("locate").addEventListener("click", locate);
  $("fetch-weather").addEventListener("click", fetchWeather);
}

async function boot() {
  const text = $("boot-text");
  if (!navigator.bluetooth) $("unsupported").hidden = false;
  wire();
  try {
    const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
    text.textContent = "Loading fairyctl…";
    const archive = await fetch("fairyctl.zip");
    if (!archive.ok) throw new Error(`fairyctl.zip: HTTP ${archive.status}`);
    pyodide.unpackArchive(await archive.arrayBuffer(), "zip", { extractDir: "/fairyctl-src" });
    pyodide.runPython("import sys; sys.path.insert(0, '/fairyctl-src')");
    bridge = pyodide.pyimport("fairyctl.app.bridge");
    settings = JSON.parse(bridge.light_settings());

    text.textContent = "Drawing every scene…";
    await sleep(20); // let the text paint before the busy work
    items = JSON.parse(bridge.items(today())).map(decode);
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

  const saved = load("tab", "All");
  showTab(saved === "Colour" || groups().includes(saved) ? saved : "All");
  setBusy(false);
  $("boot").hidden = true;
  requestAnimationFrame(tick);
  if (place && saved === "Weather") fetchWeather();
}

boot();
