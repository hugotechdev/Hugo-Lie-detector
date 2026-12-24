/* Camera measurements made on this device. No picture is sent anywhere to produce them.
   They describe movement only; they say nothing about truth, intent or emotion. */
const FACE_FILES = '/assets/face/0.4.1633559619/';
const FACE_LINES = [
  [70, 63, 105, 66, 107],
  [336, 296, 334, 293, 300],
  [33, 160, 158, 133, 153, 144, 33],
  [362, 385, 387, 263, 373, 380, 362],
  [168, 197, 5, 1, 2],
  [168, 98, 2, 327, 168],
  [61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91, 61],
  [61, 81, 13, 311, 291, 402, 14, 178, 61],
  [127, 93, 58, 172, 150, 152, 379, 397, 288, 323, 356]
];
// Brows, cheeks and mouth: the points whose own movement is measured.
const FACE_MOVING = [70, 105, 107, 336, 334, 300, 50, 280, 61, 0, 291, 17, 13, 14, 152];
let faceModel = null,
  faceListener = null;
function loadFaceModel() {
  faceModel ||= (async () => {
    if (!window.FaceMesh)
      await new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = FACE_FILES + 'face_mesh.js';
        s.onload = resolve;
        s.onerror = () => reject(Error('Face tracker missing'));
        document.head.append(s);
      });
    const mesh = new window.FaceMesh({ locateFile: name => FACE_FILES + name });
    mesh.setOptions({ maxNumFaces: 1, minDetectionConfidence: 0.5, minTrackingConfidence: 0.5 });
    mesh.onResults(r => faceListener?.(r.multiFaceLandmarks?.[0] || null));
    await mesh.initialize();
    return mesh;
  })().catch(e => {
    faceModel = null;
    throw e;
  });
  return faceModel;
}
/* Watches a playing <video>. read() gives the values of this moment, sample() the averages since the last sample. */
function cameraMeter(video, overlay, available) {
  const W = 96,
    small = document.createElement('canvas'),
    pen = small.getContext('2d', { willReadFrequently: true });
  let on = false,
    held = false,
    mesh = null,
    state = available ? 'loading' : 'missing',
    points = null,
    shape = null,
    shapeAt = 0,
    grey = null,
    greyAt = 0,
    face = null,
    eyes = null,
    ratio = null,
    body = null,
    shaking = false,
    open = [],
    closedAt = 0,
    blinks = [],
    seenMs = 0,
    seenAt = 0,
    sums = {};
  const keep = (key, value) => {
    const x = (sums[key] ||= [0, 0]);
    x[0] += value;
    x[1]++;
  };
  function forgetFace() {
    points = shape = face = eyes = ratio = null;
    closedAt = seenAt = 0;
  }
  function onFace(found) {
    if (!on || held) return;
    const now = performance.now();
    if (!found) {
      forgetFace();
      return draw();
    }
    const tall = video.videoHeight / video.videoWidth,
      at = i => [found[i].x, found[i].y * tall],
      gap = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    const left = at(33),
      right = at(263),
      size = gap(left, right);
    if (size < 0.01) return;
    points = found;
    if (seenAt) seenMs += Math.min(1000, now - seenAt);
    seenAt = now;
    // Take out where the head is, how far away it is and how it is tilted; what is left is the face itself.
    const mid = [(left[0] + right[0]) / 2, (left[1] + right[1]) / 2],
      cos = (right[0] - left[0]) / size,
      sin = (right[1] - left[1]) / size;
    const next = FACE_MOVING.map(i => {
      const [x, y] = at(i),
        dx = (x - mid[0]) / size,
        dy = (y - mid[1]) / size;
      return [dx * cos + dy * sin, dy * cos - dx * sin];
    });
    if (shape) {
      const seconds = Math.max(0.03, (now - shapeAt) / 1000),
        moved = (100 * next.reduce((s, q, i) => s + gap(q, shape[i]), 0)) / next.length / seconds;
      face = face === null ? moved : face * 0.6 + moved * 0.4;
      keep('face_movement', moved);
    }
    shape = next;
    shapeAt = now;
    const lid = (top, bottom, a, b) => gap(at(top), at(bottom)) / Math.max(0.001, gap(at(a), at(b)));
    ratio = (lid(159, 145, 33, 133) + lid(386, 374, 362, 263)) / 2;
    keep('eye_open_ratio', ratio);
    open.push(ratio);
    if (open.length > 150) open.shift();
    const usual = [...open].sort((a, b) => a - b)[Math.floor(open.length * 0.8)];
    if (!closedAt && open.length > 10 && ratio < usual * 0.6) closedAt = now;
    else if (closedAt && ratio > usual * 0.75) {
      if (now - closedAt < 800) blinks.push(now);
      closedAt = 0;
    }
    eyes = closedAt ? 0 : 1;
    blinks = blinks.filter(t => now - t < 60000);
    draw();
  }
  function draw() {
    if (!video.videoWidth) return;
    if (overlay.width !== video.videoWidth || overlay.height !== video.videoHeight) {
      overlay.width = video.videoWidth;
      overlay.height = video.videoHeight;
    }
    const o = overlay.getContext('2d'),
      w = overlay.width,
      h = overlay.height,
      unit = Math.max(w, h) / 640;
    o.clearRect(0, 0, w, h);
    if (!points) return;
    o.strokeStyle = 'rgba(63, 224, 240, 0.65)';
    o.fillStyle = '#3fe0f0';
    o.lineWidth = unit;
    for (const line of FACE_LINES) {
      o.beginPath();
      line.forEach((i, n) => o[n ? 'lineTo' : 'moveTo'](points[i].x * w, points[i].y * h));
      o.stroke();
      for (const i of line) {
        o.beginPath();
        o.arc(points[i].x * w, points[i].y * h, 2 * unit, 0, 2 * Math.PI);
        o.fill();
      }
    }
  }
  // Body: how much of the picture below the chin changed. When the edges of the picture change too, the phone moved.
  function watchBody(now) {
    if (now - greyAt < 200) return;
    small.width = W;
    small.height = Math.max(1, Math.round((W * video.videoHeight) / video.videoWidth));
    const H = small.height;
    pen.drawImage(video, 0, 0, W, H);
    const rgba = pen.getImageData(0, 0, W, H).data,
      next = new Uint8Array(W * H);
    for (let i = 0; i < next.length; i++) next[i] = (rgba[i * 4] + rgba[i * 4 + 1] + rgba[i * 4 + 2]) / 3;
    if (grey?.length === next.length && now - greyAt < 1000) {
      const chin = points ? Math.min(H * 0.85, points[152].y * H) : H * 0.55,
        edge = W * 0.12;
      let low = 0,
        lowAll = 0,
        rim = 0,
        rimAll = 0;
      for (let i = 0; i < next.length; i++) {
        const y = Math.floor(i / W),
          x = i % W,
          changed = Math.abs(next[i] - grey[i]) > 14;
        if (y > chin) {
          lowAll++;
          low += changed;
        } else if (y < H * 0.5 && (x < edge || x > W - edge)) {
          rimAll++;
          rim += changed;
        }
      }
      shaking = rimAll > 0 && rim / rimAll > 0.2;
      if (shaking || !lowAll) body = null;
      else {
        const moved = (100 * low) / lowAll;
        body = body === null ? moved : body * 0.5 + moved * 0.5;
        keep('body_movement', moved);
      }
    }
    grey = next;
    greyAt = now;
  }
  async function run() {
    while (on) {
      const began = performance.now();
      if (!held && video.videoWidth && !document.hidden) {
        watchBody(began);
        if (mesh)
          try {
            await mesh.send({ image: video });
          } catch (_) {
            mesh = null;
            state = 'missing';
            forgetFace();
            draw();
          }
      }
      // Leave the phone at least half of its time for the recording itself.
      const spent = performance.now() - began;
      await new Promise(r => setTimeout(r, Math.max(20, 60 - spent, spent)));
    }
  }
  return {
    prepare() {
      if (state === 'missing') return;
      loadFaceModel().then(
        x => {
          mesh = x;
          state = 'ready';
        },
        () => (state = 'missing')
      );
    },
    start() {
      if (on) return;
      on = true;
      forgetFace();
      grey = body = null;
      blinks = [];
      open = [];
      sums = {};
      seenMs = 0;
      faceListener = onFace;
      this.prepare();
      run();
    },
    hold(value) {
      held = value;
      grey = null;
      forgetFace();
      if (value) draw();
    },
    stop() {
      on = held = false;
      if (faceListener === onFace) faceListener = null;
      forgetFace();
      if (overlay.width) overlay.getContext('2d').clearRect(0, 0, overlay.width, overlay.height);
    },
    // Blinks per minute need some time with the face in view before they mean anything.
    read: () => ({
      state,
      face,
      eyes,
      body,
      shaking,
      visible: !!points,
      blinks: seenMs > 20000 ? Math.round((blinks.length * 60000) / Math.min(60000, seenMs)) : null
    }),
    sample() {
      const out = Object.fromEntries(Object.entries(sums).map(([k, [total, n]]) => [k, total / n])),
        rate = this.read().blinks;
      if (rate !== null) out.blinks_per_minute = rate;
      sums = {};
      return out;
    }
  };
}
/* One labelled trace: bars for sound, an area for movement, a step line for eyes open or closed. */
function signalRow(kind, label, floor = 1) {
  const canvas = el('canvas', 'signal-trace'),
    note = h('small', ''),
    values = [];
  canvas.width = 600;
  canvas.height = 80;
  const row = box('signal-row', box('signal-name', h('span', label), note), canvas);
  row.dataset.kind = kind;
  function draw() {
    const g = canvas.getContext('2d');
    if (!g) return;
    const w = canvas.width,
      t = canvas.height,
      count = 100,
      step = w / (count - 1),
      top = kind === 'voice' || kind === 'eyes' ? 1 : Math.max(floor, ...values.filter(v => v !== null)),
      x = i => (count - values.length + i) * step,
      y = v => (kind === 'eyes' ? (v ? t * 0.3 : t * 0.75) : t - 6 - (v / top) * (t - 14));
    g.clearRect(0, 0, w, t);
    g.strokeStyle = g.fillStyle = getComputedStyle(canvas).color;
    g.lineWidth = 3;
    g.lineCap = g.lineJoin = 'round';
    if (kind === 'voice') {
      g.beginPath();
      values.forEach((v, i) => {
        const half = v === null ? 0 : Math.max(1, v * (t / 2 - 4));
        g.moveTo(x(i), t / 2 - half);
        g.lineTo(x(i), t / 2 + half);
      });
      return g.stroke();
    }
    let from = null;
    for (let i = 0; i <= values.length; i++) {
      const v = values[i] ?? null;
      if (v !== null && from === null) from = i;
      if (v !== null || from === null) continue;
      g.beginPath();
      for (let n = from; n < i; n++) g[n === from ? 'moveTo' : 'lineTo'](x(n), y(values[n]));
      g.stroke();
      if (kind !== 'eyes') {
        g.lineTo(x(i - 1), t);
        g.lineTo(x(from), t);
        g.globalAlpha = 0.18;
        g.fill();
        g.globalAlpha = 1;
      }
      from = null;
    }
  }
  row.push = (value, text = '') => {
    values.push(value);
    if (values.length > 100) values.shift();
    if (note.textContent !== text) note.textContent = text;
    draw();
  };
  row.clear = () => {
    values.length = 0;
    note.textContent = '';
    draw();
  };
  return row;
}
