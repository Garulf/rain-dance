import { startStream, stopStream } from "./stream.js";
import {
  createIcons,
  createElement,
  Cast,
  ChevronDown,
  CircleHelp,
  Layers,
  Plus,
  Minus,
  LocateFixed,
  House,
  RotateCcw,
  CloudLightning,
  Moon,
  SkipBack,
  Play,
  Repeat,
  Volume2,
  X,
  Wind,
  CloudRain,
  Zap,
  Gauge,
  CloudDrizzle,
  CloudRainWind,
  CloudMoon,
  Pause,
  VolumeX,
  Speaker,
  Monitor,
  LoaderCircle,
} from "lucide";
import { initMap, colors } from "./map.js";

const $ = (selector) => document.querySelector(selector);
const sliders = [
  ["speed", "Storm speed", Gauge, " mph"],
  ["rain", "Rain intensity", CloudRain, "%"],
  ["thunder", "Thunder", Zap, "%"],
  ["wind", "Wind", Wind, "%"],
];
const presets = [
  ["Rolling Thunder", CloudLightning, 30, 75, 60, 35],
  ["Gentle Drizzle", CloudDrizzle, 15, 32, 0, 12],
  ["Steady Rain", CloudRain, 20, 60, 0, 20],
  ["Summer Downpour", CloudRainWind, 45, 96, 75, 55],
  ["Midnight Storm", CloudMoon, 10, 68, 30, 46],
];
const defaults = () => ({
  start: { x: 0.25, y: 0.72 },
  end: { x: 0.75, y: 0.28 },
  position: 0,
  volume: 65,
  repeat: false,
  outside: false,
  sleep: 0,
  speed: 30,
  rain: 75,
  thunder: 60,
  wind: 35,
});
const storm = defaults();
const audio = $("audio");
const prefs = $("#presets");
const dialog = $("#dialog");
const content = $("#content");
let speaker = null,
  key = null,
  playing = false,
  busy = false,
  deadline = 0,
  anchor = 0,
  muted = 65,
  updateTimer,
  toastTimer;
const time = () => Date.now() / 1000;
const duration = () =>
  Math.max(
    60,
    Math.round(
      (3600 *
        Math.hypot(
          26 * (storm.end.x - storm.start.x),
          17 * (storm.end.y - storm.start.y),
        )) /
        storm.speed,
    ),
  );
function stamp(seconds) {
  const s = Math.floor(seconds);
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
    .slice(s >= 3600 ? 0 : 1)
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
function message(msg) {
  clearTimeout(toastTimer);
  $("#toast").textContent = msg;
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 4500);
}
function button(id, icon, title) {
  const el = $(id);
  el.replaceChildren(createElement(icon));
  el.setAttribute("aria-label", title);
  el.title = title;
}
createIcons({
  icons: {
    Cast,
    ChevronDown,
    CircleHelp,
    Layers,
    Plus,
    Minus,
    LocateFixed,
    House,
    RotateCcw,
    CloudLightning,
    Moon,
    SkipBack,
    Play,
    Repeat,
    Volume2,
    X,
  },
});
for (const [id, label, icon] of sliders) {
  const group = document.createElement("div");
  group.innerHTML =
    '<label for="' +
    id +
    '">' +
    label +
    '<output for="' +
    id +
    '"></output></label><input type="range" id="' +
    id +
    '">';
  group.querySelector("label").prepend(createElement(icon));
  $("#controls").append(group);
  const input = $("#" + id);
  input.min = id === "speed" ? 5 : 0;
  input.max = id === "speed" ? 80 : 100;
  input.oninput = () => {
    storm[id] = +input.value;
    change();
  };
}
for (const [name, icon, ...values] of presets) {
  const btn = document.createElement("button");
  btn.append(createElement(icon), name);
  btn.onclick = () => {
    sliders.forEach(([id], i) => (storm[id] = values[i]));
    change();
    closeMenus();
    $("#preset").focus();
  };
  prefs.append(btn);
}
function closeMenus() {
  prefs.hidden = true;
  $("#preset").setAttribute("aria-expanded", "false");
  $("#layer-options").hidden = true;
}
$("#preset").onclick = () => {
  const open = prefs.hidden;
  closeMenus();
  prefs.hidden = !open;
  $("#preset").setAttribute("aria-expanded", open);
};
$("#layers").onclick = () => {
  const open = $("#layer-options").hidden;
  closeMenus();
  $("#layer-options").hidden = !open;
};
document.addEventListener("click", (e) => {
  if (!e.target.closest(".chooser,#layers,#layer-options")) closeMenus();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeMenus();
});
for (const c of colors) {
  const cell = document.createElement("i");
  cell.style.background = c;
  $(".legend span").append(cell);
}
const map = initMap(storm, change);
for (const input of document.querySelectorAll("[data-layer]")) {
  input.onchange = () => {
    $("#map").classList.toggle("hide-" + input.dataset.layer, !input.checked);
    map.paintBase();
  };
}
function waveform() {
  const canvas = $(".wave canvas");
  const ctx = canvas.getContext("2d");
  const w = (canvas.width = canvas.clientWidth * 2),
    h = (canvas.height = canvas.clientHeight * 2);
  const cursor = Math.max(2, Math.min(w - 2, w * storm.position));
  for (let i = 3; i < w; i += 9) {
    const t = i / w;
    const x = (storm.start.x + (storm.end.x - storm.start.x) * t - 0.5) / 0.21;
    const y = (storm.start.y + (storm.end.y - storm.start.y) * t - 0.5) / 0.3;
    const strength = Math.exp(-x * x - y * y);
    const flicker = Math.abs(Math.sin(i * 18.334) * Math.cos(i * 0.053));
    const length =
      h *
      (0.11 + (0.18 + strength * 0.68) * (0.35 + flicker * 0.65)) *
      (0.6 + storm.rain / 180);
    ctx.fillStyle = i < cursor ? "#68e3c6" : "#657788";
    ctx.beginPath();
    ctx.roundRect(i, (h - length) / 2, 4.5, length, 2);
    ctx.fill();
  }
  ctx.fillStyle = "#68e3c6";
  ctx.fillRect(cursor - 2, 2, 4, h - 4);
}
new ResizeObserver(waveform).observe($(".wave"));
let recentStrikes = [];
let strikeTimer;
async function lightning(id) {
  clearTimeout(strikeTimer);
  if (key !== id || !playing) return;
  let delay = 4;
  try {
    const data = await api("play/" + id + "/lightning");
    if (key !== id) return;
    recentStrikes = data.strikes;
    map.showLightning(recentStrikes);
    delay = data.next;
  } catch (e) {
    if (e.message === "Playback has ended" && key === id) {
      pause();
      return;
    }
  }
  if (key === id) strikeTimer = setTimeout(() => lightning(id), delay * 1000);
}
function progress() {
  if (!playing) map.showLightning(null);
  $("#seek").value = storm.position * 10000;
  $("#current").textContent = stamp(storm.position * duration());
  $("#duration").textContent = stamp(duration());
  $("#seek").setAttribute("aria-valuetext", $("#current").textContent);
  waveform();
  map.draw(
    playing && !matchMedia("(prefers-reduced-motion: reduce)").matches
      ? (time() - anchor) * 0.003
      : undefined,
  );
}
function render() {
  for (const [id, , , unit] of sliders) {
    const v = storm[id] + unit;
    $("output[for=" + id + "]").textContent = v;
    $("#" + id).setAttribute("aria-valuetext", v);
  }
  for (const id of [...sliders.map((s) => s[0]), "volume"]) {
    const input = $("#" + id);
    input.value = storm[id];
    input.style.setProperty(
      "--fill",
      (100 * (input.value - input.min)) / (input.max - input.min) + "%",
    );
  }
  const preset = presets.find((row) =>
    sliders.every(([id], i) => storm[id] === row[i + 2]),
  );
  $("#preset span").textContent = preset?.[0] ?? "Custom storm";
  $("#preset svg").replaceWith(createElement(preset?.[1] ?? CloudLightning));
  for (const el of prefs.children)
    el.classList.toggle("selected", el.textContent === preset?.[0]);
  $("#play").disabled = busy;
  button(
    "#play",
    busy ? LoaderCircle : playing ? Pause : Play,
    busy ? "Connecting" : playing ? "Pause storm" : "Play storm",
  );
  button(
    "#mute",
    storm.volume ? Volume2 : VolumeX,
    storm.volume ? "Mute" : "Unmute",
  );
  $("#repeat").setAttribute("aria-pressed", storm.repeat);
  $("#outside").checked = storm.outside;
  $("#sleep").value = storm.sleep;
  $("#cast span").textContent = speaker?.name ?? "Cast to speaker";
  $("#cast").classList.toggle("selected", !!speaker);
  progress();
}
async function api(url, method = "GET", data) {
  const response = await fetch("/api/" + url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(
      typeof err.detail === "string"
        ? err.detail
        : "Playback unavailable. Check your connection.",
    );
  }
  return response.json();
}
const settings = () => ({
  ...storm,
  sleep: deadline ? Math.max(0.1, deadline - time()) : 0,
});
let updates = Promise.resolve();
function change() {
  anchor = time() - duration() * storm.position;
  render();
  clearTimeout(updateTimer);
  if (playing) {
    if (speaker) {
      localStorage.setItem(
        "cast",
        JSON.stringify({ key, speaker, sleep: storm.sleep }),
      );
    }
    if (!storm.thunder) recentStrikes = [];
    map.showLightning(recentStrikes);
    const id = key;
    updateTimer = setTimeout(() => {
      updates = updates.then(async () => {
        if (!playing || key !== id) return;
        try {
          await api("play/" + id, "PUT", settings());
        } catch (e) {
          message(e.message);
        }
      });
    }, 160);
  }
}
function pause() {
  clearTimeout(strikeTimer);
  recentStrikes = [];
  const old = key;
  key = null;
  playing = false;
  stopStream();
  if (old) api("play/" + old, "DELETE").catch(() => {});
  localStorage.removeItem("cast");
  render();
}
async function play() {
  if (busy) return;
  if (storm.position >= 1) storm.position = 0;
  busy = true;
  render();
  if (!deadline && storm.sleep) deadline = time() + storm.sleep;
  try {
    const data = await api("play", "POST", {
      storm: settings(),
      speaker: speaker?.id,
    });
    key = data.id;
    if (!speaker) {
      await startStream(key, (e) => {
        pause();
        message(e.message);
      });
    }
    playing = true;
    map.showLightning([]);
    lightning(key);
    change();
  } catch (e) {
    pause();
    message(e.message);
  } finally {
    busy = false;
    render();
  }
}
$("#play").onclick = () => (playing ? pause() : play());
$("#restart").onclick = () => {
  storm.position = 0;
  change();
};
$("#seek").oninput = (e) => {
  storm.position = e.target.value / 10000;
  change();
};
$("#volume").oninput = (e) => {
  storm.volume = +e.target.value;
  change();
};
$("#mute").onclick = () => {
  if (storm.volume) {
    muted = storm.volume;
    storm.volume = 0;
  } else storm.volume = muted;
  change();
};
$("#repeat").onclick = () => {
  storm.repeat = !storm.repeat;
  change();
};
$("#outside").onchange = (e) => {
  storm.outside = e.target.checked;
  change();
};
$("#sleep").onchange = (e) => {
  storm.sleep = +e.target.value;
  deadline = playing && storm.sleep ? time() + storm.sleep : 0;
  if (storm.sleep > duration() * (1 - storm.position)) storm.repeat = true;
  change();
  if (storm.sleep)
    message(
      "Sleep timer set for " +
        e.target.selectedOptions[0].textContent +
        (storm.repeat ? " with repeat on" : ""),
    );
};
$("#reset").onclick = () => {
  Object.assign(storm, defaults(), { volume: storm.volume });
  deadline = 0;
  $("#center").click();
  change();
  message("Storm settings reset");
};
audio.onerror = () => {
  if (playing && !speaker) {
    pause();
    message("Audio disconnected. Press play to reconnect.");
  }
};
audio.onended = () => {
  if (playing && !speaker) pause();
};
setInterval(() => {
  if (deadline && time() >= deadline) {
    deadline = storm.sleep = 0;
    pause();
    return;
  }
  if (!playing) return;
  const pos = (time() - anchor) / duration();
  if (pos >= 1 && !storm.repeat) {
    storm.position = 1;
    pause();
    return;
  }
  storm.position = Math.max(0, pos % 1);
  if (!document.hidden) progress();
}, 250);
function modal(title) {
  $("#dialog h2").textContent = title;
  content.replaceChildren();
  dialog.showModal();
}
$("#dialog button").onclick = () => dialog.close();
dialog.onclick = (e) => {
  if (e.target === dialog) dialog.close();
};
$("#help").onclick = () => {
  modal("How to use Rain Dance");
  content.innerHTML =
    "<p><strong>Choose a path.</strong> Drag Start and End, or focus a point and use the arrow keys. The closer the storm passes to Home, the louder it gets.</p><p><strong>Shape the sound.</strong> Choose a preset or adjust the sliders. Turn on Outside filter to hear the storm through a closed window. Press play and scrub the waveform to preview any part of the storm.</p><p><strong>Watch for lightning.</strong> Bolts preview the storm while paused. During playback they mark recent strikes. Thunder arrives later for strikes farther from Home.</p><p><strong>Listen overnight.</strong> Repeat loops the route. A sleep timer longer than the remaining trip turns repeat on and fades the sound out at the end.</p><p><strong>Cast to speaker.</strong> Choose a Google Home speaker on the server’s network. The server streams directly to the speaker.</p>";
};
function output(device) {
  const el = document.createElement("button");
  el.append(
    createElement(device ? Speaker : Monitor),
    device?.name ?? "This device",
  );
  el.classList.toggle("selected", speaker?.id === device?.id);
  el.onclick = async () => {
    dialog.close();
    if (device?.id === speaker?.id) return;
    const resume = playing;
    if (resume) pause();
    speaker = device;
    render();
    if (resume) await play();
    else if (device) message("Press Play to start on " + device.name + ".");
  };
  content.append(el);
}
$("#cast").onclick = async () => {
  if (busy) return;
  modal("Cast to speaker");
  output(null);
  const note = document.createElement("p");
  note.textContent = "Looking for speakers on your network…";
  content.append(note);
  try {
    const devices = await api("speakers");
    if (!note.isConnected) return;
    devices.forEach(output);
    note.textContent =
      "No speakers found. Check that your Google Home and Rain Dance server are on the same network.";
    if (devices.length) note.remove();
  } catch (e) {
    note.textContent = e.message;
  }
  if (note.isConnected) {
    const retry = document.createElement("button");
    retry.append(createElement(RotateCcw), "Search again");
    retry.onclick = () => $("#cast").click();
    content.append(retry);
  }
};
async function restore() {
  const saved = JSON.parse(localStorage.getItem("cast") || "null");
  if (!saved) return;
  busy = true;
  render();
  try {
    const state = await api("play/" + saved.key);
    key = saved.key;
    speaker = saved.speaker;
    Object.assign(storm, state, { sleep: saved.sleep });
    deadline = state.sleep ? time() + state.sleep : 0;
    playing = true;
    map.showLightning([]);
    lightning(key);
    anchor = time() - duration() * storm.position;
  } catch {
    localStorage.removeItem("cast");
  } finally {
    busy = false;
    render();
  }
}
render();
restore();
