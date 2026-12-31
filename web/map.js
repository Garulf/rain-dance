const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
function randomSource(seed) {
  return () =>
    (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
}
const rng = randomSource(135);
const grid = Float32Array.from({ length: 65536 }, () => rng() * 2 - 1);
function noise(x, y) {
  const a = Math.floor(x),
    b = Math.floor(y);
  const i = (a + 256 * b) & 65535;
  let u = x - a,
    v = y - b;
  u *= u * (3 - 2 * u);
  v *= v * (3 - 2 * v);
  return (
    (grid[i] * (1 - u) + grid[(i + 1) & 65535] * u) * (1 - v) +
    (grid[(i + 256) & 65535] * (1 - u) + grid[(i + 257) & 65535] * u) * v
  );
}
function fbm(x, y, n, falloff = 0.54) {
  let z = 0,
    amplitude = 1;
  for (let i = 0; i < n; i++) {
    z += amplitude * noise(x, y);
    amplitude *= falloff;
    const t = x;
    x = x * 1.83 - 0.91 * y + 17;
    y = y * 1.83 + 0.91 * t + 23;
  }
  return z;
}

const towns = [
  [164, 149, "Pinecrest"],
  [432, 81, "Millbrook"],
  [676, 139, "Fairview"],
  [872, 342, "Oakridge"],
  [631, 479, "Brookfield"],
  [401, 602, "Westfield"],
  [819, 596, "Riverside"],
  [101, 382, "Cedar Grove"],
  [362, 271, "Ashford"],
  [66, 584, "Elmwood"],
  [919, 113, "Eaton"],
];
const roads = [
  [-20, 180, 164, 149, 250, 169, 372, 113, 432, 81, 544, 41, 575, -10],
  [
    109, -10, 164, 149, 172, 218, 137, 304, 101, 382, 70, 459, 66, 584, 121,
    710,
  ],
  [
    277, -10, 293, 94, 250, 169, 275, 226, 362, 271, 428, 322, 500, 350, 584,
    441, 631, 479, 670, 550, 691, 650, 756, 710,
  ],
  [
    379, -10, 432, 81, 408, 152, 396, 220, 362, 271, 304, 376, 303, 442, 260,
    552, 249, 710,
  ],
  [
    -5, 265, 101, 382, 229, 407, 303, 442, 420, 408, 500, 350, 565, 319, 600,
    231, 676, 139, 719, 85, 813, -10,
  ],
  [610, -10, 623, 89, 676, 139, 788, 149, 919, 113, 1020, 54],
  [
    919, 113, 915, 227, 872, 342, 773, 420, 748, 538, 819, 596, 917, 618, 1020,
    672,
  ],
  [
    410, 710, 401, 602, 435, 549, 503, 511, 631, 479, 773, 420, 851, 437, 1020,
    445,
  ],
  [991, 710, 968, 588, 925, 482, 872, 342, 841, 279, 788, 149, 756, -10],
  [
    -10, 638, 66, 584, 133, 562, 260, 552, 401, 602, 568, 655, 691, 650, 819,
    596, 881, 520, 1020, 512,
  ],
  [
    340, 710, 401, 602, 420, 408, 397, 356, 362, 271, 266, 317, 137, 304, -10,
    335,
  ],
  [1010, 268, 841, 279, 738, 292, 655, 346, 565, 319, 507, 207, 432, 81],
  [528, 710, 568, 655, 631, 479, 655, 346, 676, 139],
];
function trace(ctx, points, amount, seed) {
  ctx.beginPath();
  ctx.moveTo(points[0], points[1]);
  for (let j = 2; j < points.length; j += 2) {
    const x = points[j - 2],
      y = points[j - 1],
      dx = points[j] - x,
      dy = points[j + 1] - y;
    const d = Math.hypot(dx, dy);
    for (let k = 1; k <= Math.ceil(d); k++) {
      const t = k / Math.ceil(d);
      const r = (Math.sin(Math.PI * t) * amount * fbm(k / 24, seed + j, 5)) / d;
      ctx.lineTo(x + dx * t + dy * r, y + dy * t - dx * r);
    }
  }
}
function terrain() {
  const canvas = document.createElement("canvas");
  const w = (canvas.width = 1600),
    h = (canvas.height = 1120);
  const ctx = canvas.getContext("2d");
  const pixels = ctx.createImageData(w, h),
    prev = new Float32Array(w);
  for (let y = 0; y < h; y++) {
    let last = 0;
    for (let x = 0; x < w; x++) {
      const a = x / 162,
        b = y / 162;
      const elevation = fbm(a + b * 0.35, b * 0.82, 7, 0.6);
      const ridge = Math.abs(elevation);
      const slope = clamp((ridge - prev[x] + ridge - last) * 110, -21, 21);
      last = prev[x] = ridge;
      const trees = fbm(a * 1.8 - 8, b * 1.8, 5, 0.6) > 0.06;
      const light =
        slope * (0.37 + 0.55 * ridge) + Math.min(6, ridge * 5) + rng() * 3;
      const i = (y * w + x) * 4;
      pixels.data[i] = (trees ? 18 : 27) + light * 0.8;
      pixels.data[i + 1] = (trees ? 44 : 43) + light;
      pixels.data[i + 2] = (trees ? 48 : 56) + light;
      pixels.data[i + 3] = 255;
    }
  }
  ctx.putImageData(pixels, 0, 0);
  ctx.scale(1.6, 1.6);
  ctx.lineJoin = "round";
  const random = randomSource(35);
  for (const [x, y] of towns) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(random() * 1.1 - 0.55);
    for (let i = -11; i <= 11; i++) {
      const span = 10 + (11 - Math.abs(i)) * random() * 6;
      ctx.strokeStyle = "#8598af32";
      ctx.lineWidth = 0.85;
      ctx.beginPath();
      ctx.moveTo(-span * 0.7, i * 4);
      ctx.lineTo(span * 0.8, i * 4);
      ctx.moveTo(i * 4, -span * 0.7);
      ctx.lineTo(i * 4, span * 0.9);
      ctx.stroke();
    }
    ctx.restore();
  }
  roads.forEach((p, i) => {
    trace(ctx, p, 6, i + 81);
    ctx.strokeStyle = "#0f202b96";
    ctx.lineWidth = 3.8;
    ctx.stroke();
    ctx.strokeStyle = i % 3 === 1 ? "#7081919c" : "#64778188";
    ctx.lineWidth = i % 3 === 1 ? 1.8 : 1.25;
    ctx.stroke();
  });
  const rivers = [
    [
      496, -10, 515, 83, 562, 170, 529, 247, 597, 300, 619, 399, 689, 463, 733,
      527, 767, 589, 741, 648, 800, 710,
    ],
    [1010, 375, 941, 386, 881, 443, 803, 422, 689, 463],
    [324, 710, 355, 621, 483, 569, 542, 548, 640, 553, 733, 527],
    [733, -10, 693, 70, 606, 92, 562, 170],
    [83, -10, 55, 109, 26, 173, 64, 244, -20, 346],
    [982, -10, 945, 80, 984, 151, 949, 197, 1010, 217],
    [19, 710, 145, 633, 192, 636, 267, 587, 355, 621],
  ];
  rivers.forEach((p, i) => {
    trace(ctx, p, 16, i + 46);
    ctx.lineWidth = i === 0 ? 6 : 2.4;
    ctx.strokeStyle = "#315674";
    ctx.stroke();
  });
  for (const [x, y, r, angle] of [
    [773, 554, 39, -0.7],
    [730, 520, 19, -0.3],
    [560, 126, 22, 0.3],
    [111, 41, 18, -0.3],
    [29, 122, 12, 1],
    [934, 506, 14, 0],
    [248, 307, 12, 1],
    [241, 328, 7, 1],
    [931, 527, 6, 0],
    [699, 630, 10, 1],
  ]) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    ctx.beginPath();
    for (let i = 0; i < 301; i++) {
      const a = (i * Math.PI) / 150,
        u = Math.cos(a),
        v = Math.sin(a);
      const d = r * (1 + fbm(u * 3 + 11, v * 3, 5) * 0.42);
      ctx.lineTo(u * d * 0.67, v * d * 1.75);
    }
    ctx.fillStyle = "#294d6b";
    ctx.fill();
    ctx.restore();
  }
  return canvas;
}

export const colors = [
  "#365dcd",
  "#278af0",
  "#15b7ee",
  "#0bcfa5",
  "#0dd479",
  "#47dc53",
  "#b6e234",
  "#ffe533",
  "#ffad25",
  "#fc6826",
  "#f83432",
  "#c72040",
];
function radar(rain, time) {
  const tile = document.createElement("canvas");
  const size = (tile.width = tile.height = 384);
  const ctx = tile.getContext("2d");
  const img = ctx.createImageData(size, size);
  const palette = colors.map((hex) =>
    hex
      .slice(1)
      .match(/../g)
      .map((c) => parseInt(c, 16)),
  );
  for (let j = 0; j < size; j++) {
    for (let i = 0; i < size; i++) {
      const x = (i - 192) / 148,
        y = (j - 192) / 148;
      const u = x - 0.46 * y,
        v = y + 0.46 * x;
      const a = fbm(x * 3.6 + 4 + time, y * 3.6 + 27, 6, 0.63);
      const b = fbm(x * 9 + 32, y * 9 + time - 15, 5, 0.68);
      const d = Math.hypot(u * 1.28, v * 0.89);
      const core = Math.max(
        0,
        1 - Math.hypot((u - 0.05) * 2.3, (v + 0.06) * 1.2),
      );
      const value =
        1.03 - d + 0.245 * a + 0.12 * b + core * 0.24 + (rain - 75) / 440;
      if (value < 0.025) continue;
      const idx = clamp(Math.floor(value * (5.7 + rain * 0.052)), 0, 11);
      const k = (j * size + i) * 4;
      img.data.set(palette[idx], k);
      img.data[k + 3] = clamp(value * 460 + 50, 0, 222) + Math.floor(20 * b);
    }
  }
  ctx.putImageData(img, 0, 0);
  return tile;
}
export function initMap(storm, change) {
  const map = document.querySelector("#map");
  const viewport = document.querySelector("#world");
  const base = document.querySelector("#terrain");
  const ctx = base.getContext("2d");
  const cloud = document.querySelector("#storm");
  const route = document.querySelector("#route");
  const handles = ["start", "end"].map((id) => document.getElementById(id));
  const backdrop = terrain();
  let zoom = 1,
    offset = { x: 0, y: 0 },
    lastRain,
    lastTime = 0,
    drag;
  function paintBase() {
    const w = map.clientWidth,
      h = map.clientHeight;
    base.width = w * 2;
    base.height = h * 2;
    ctx.drawImage(backdrop, 0, 0, base.width, base.height);
    if (!map.classList.contains("hide-labels")) {
      ctx.scale(2, 2);
      ctx.font =
        "500 " + clamp(w / 67, 11, 15) + 'px "Inter Variable",sans-serif';
      ctx.textAlign = "center";
      ctx.strokeStyle = "#10202b";
      ctx.lineWidth = 3;
      ctx.fillStyle = "#a0b1bf";
      for (const [x, y, label] of towns) {
        if (w < 580 && [919, 101, 362, 66, 401, 432].includes(x)) continue;
        const a = (x * w) / 1000,
          b = (y * h) / 700;
        ctx.beginPath();
        ctx.arc(a, b, 2.4, 0, 2 * Math.PI);
        ctx.fill();
        ctx.strokeText(label, a, b - 8);
        ctx.fillText(label, a, b - 8);
      }
    }
    draw();
  }
  function draw(time = lastTime) {
    const { start, end, position, rain } = storm;
    viewport.style.transform =
      "translate(" + offset.x + "px," + offset.y + "px) scale(" + zoom + ")";
    viewport.style.setProperty("--unzoom", 1 / zoom);
    const w = map.clientWidth,
      h = map.clientHeight;
    const dx = (end.x - start.x) * w,
      dy = (end.y - start.y) * h;
    for (const handle of handles) {
      const p = storm[handle.id];
      handle.style.left = p.x * 100 + "%";
      handle.style.top = p.y * 100 + "%";
    }
    route.style.left = start.x * 100 + "%";
    route.style.top = start.y * 100 + "%";
    route.style.width = Math.hypot(dx, dy) + "px";
    route.style.transform = "rotate(" + Math.atan2(dy, dx) + "rad)";
    cloud.style.left = (start.x + (end.x - start.x) * position) * 100 + "%";
    cloud.style.top = (start.y + (end.y - start.y) * position) * 100 + "%";
    cloud.style.opacity = Math.min(1, rain / 30);
    if (lastRain !== rain || Math.abs(time - lastTime) > 0.012) {
      cloud.getContext("2d").clearRect(0, 0, 384, 384);
      cloud.getContext("2d").drawImage(radar(rain, time), 0, 0);
      lastRain = rain;
      lastTime = time;
    }
  }
  function setZoom(z) {
    zoom = clamp(z, 1, 3);
    const dx = ((zoom - 1) * map.clientWidth) / 2,
      dy = ((zoom - 1) * map.clientHeight) / 2;
    offset.x = clamp(offset.x, -dx, dx);
    offset.y = clamp(offset.y, -dy, dy);
    document.querySelector("#plus").disabled = zoom >= 3;
    document.querySelector("#minus").disabled = zoom <= 1;
    map.classList.toggle("zoomed", zoom > 1);
    draw();
  }
  function move(id, x, y) {
    const p = storm[id];
    p.x = clamp(x, 0.075, 0.925);
    p.y = clamp(y, 0.16, 0.88);
    draw();
    change();
  }
  for (const btn of handles) {
    btn.onkeydown = (e) => {
      const dir = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
      }[e.key];
      if (!dir) return;
      e.preventDefault();
      const p = storm[btn.id];
      move(btn.id, p.x + dir[0] * 0.02, p.y + dir[1] * 0.02);
    };
  }
  viewport.onpointerdown = (e) => {
    const handle = e.target.closest(".handle");
    if (e.button !== 0 || (!handle && zoom === 1)) return;
    drag = { id: handle?.id, ...(handle ? storm[handle.id] : offset) };
    drag.mx = e.clientX;
    drag.my = e.clientY;
    viewport.setPointerCapture(e.pointerId);
  };
  viewport.onpointermove = (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.mx,
      dy = e.clientY - drag.my;
    if (drag.id)
      move(
        drag.id,
        drag.x + dx / zoom / map.clientWidth,
        drag.y + dy / zoom / map.clientHeight,
      );
    else {
      offset = { x: drag.x + dx, y: drag.y + dy };
      setZoom(zoom);
    }
  };
  viewport.onlostpointercapture = () => (drag = null);
  document.querySelector("#plus").onclick = () => setZoom(zoom + 0.5);
  document.querySelector("#minus").onclick = () => setZoom(zoom - 0.5);
  document.querySelector("#center").onclick = () => setZoom(1);
  new ResizeObserver(paintBase).observe(map);
  document.fonts.ready.then(paintBase);
  setZoom(1);
  const bolts = document.querySelector("#lightning");
  function showLightning(strikes) {
    const { start, end, position, thunder } = storm;
    const centerX = start.x + (end.x - start.x) * position;
    const centerY = start.y + (end.y - start.y) * position;
    const preview = [
      [-0.088, -0.125],
      [0.062, 0.103],
      [0.08, -0.163],
      [-0.091, 0.054],
    ];
    const points =
      strikes ??
      preview
        .slice(0, Math.ceil(thunder / 25))
        .map(([x, y]) => ({ x: centerX + x, y: centerY + y }));
    bolts.hidden = !thunder;
    if (!thunder) {
      bolts.replaceChildren();
      return;
    }
    const ids = new Set();
    for (const { x, y, age } of points) {
      const id =
        age === undefined ? "preview" + ids.size : "bolt" + x + "_" + y;
      ids.add(id);
      let marker = Array.from(bolts.children).find((b) => b.id === id);
      if (!marker) {
        marker = document.createElement("span");
        marker.id = id;
        marker.className = age === undefined ? "strike" : "strike live";
        marker.innerHTML =
          '<svg viewBox="0 0 20 28" aria-hidden="true"><path d="M13 1 1 16h7L6 27l13-16h-8z"/></svg>';
        if (age !== undefined) marker.style.animationDelay = -age + "s";
        bolts.append(marker);
      }
      marker.style.left = x * 100 + "%";
      marker.style.top = y * 100 + "%";
    }
    for (const child of [...bolts.children])
      if (!ids.has(child.id)) child.remove();
  }
  return { draw, paintBase, showLightning };
}
