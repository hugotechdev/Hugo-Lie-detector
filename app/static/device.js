'use strict';

/* Recordings live on the device that made them. Loaded after app.js and uses its helpers.
   Three kinds are kept in the app's own storage, written every second so a call or a closed app loses nothing:
   full   the whole recording, video or sound. It is never sent to the server.
   sound  the same interview as sound only, in pieces of a minute. The server works on a piece and drops it.
   intro  a participant's spoken introduction. */
const activeClips = new Set();
const clipStore = (() => {
  let opened = null;
  function open() {
    if (!window.indexedDB) return Promise.reject(Error('No device storage'));
    opened ||= new Promise((resolve, reject) => {
      const q = window.indexedDB.open('hii-recordings', 1);
      q.onupgradeneeded = () => {
        q.result.createObjectStore('clips', { keyPath: 'id' });
        q.result.createObjectStore('parts', { autoIncrement: true }).createIndex('clip', 'clip');
      };
      q.onsuccess = () => resolve(q.result);
      q.onerror = () => {
        opened = null;
        reject(q.error);
      };
    });
    return opened;
  }
  async function run(mode, work) {
    const db = await open();
    return new Promise((resolve, reject) => {
      const t = db.transaction(['clips', 'parts'], mode),
        out = work(t.objectStore('clips'), t.objectStore('parts'));
      t.oncomplete = () => resolve(out?.result);
      t.onerror = t.onabort = () => reject(t.error);
    });
  }
  const parts = async id =>
    (await run('readonly', (_, q) => q.index('clip').getAll(IDBKeyRange.only(id)))).map(x => x.blob);
  return {
    parts,
    begin: clip => run('readwrite', clips => clips.put(clip)),
    part: (id, blob) => run('readwrite', (_, q) => q.add({ clip: id, blob })),
    update: (id, change) =>
      run('readwrite', clips => {
        clips.get(id).onsuccess = e => e.target.result && clips.put({ ...e.target.result, ...change });
      }),
    remove: id =>
      run('readwrite', (clips, q) => {
        clips.delete(id);
        q.index('clip').openKeyCursor(IDBKeyRange.only(id)).onsuccess = e => {
          const cursor = e.target.result;
          if (!cursor) return;
          q.delete(cursor.primaryKey);
          cursor.continue();
        };
      }),
    // Details only; the recordings themselves are read when needed.
    list: async (interview = null) => {
      if (!window.indexedDB) return [];
      const all = await run('readonly', c => c.getAll());
      return all.filter(c => c.user === auth.id && !activeClips.has(c.id) && (!interview || c.interview === interview));
    },
    file: async c => new File(await parts(c.id), c.name, { type: c.mime }),
    // For sending: read into memory first, because browsers can refuse to send files straight from this storage.
    bytes: async c => new File([await new Blob(await parts(c.id)).arrayBuffer()], c.name, { type: c.mime })
  };
})();
function clipName(mime, video) {
  const kind = mime.includes('mp4') ? (video ? 'mp4' : 'm4a') : mime.includes('ogg') ? 'ogg' : 'webm';
  return 'interview-' + Date.now() + '.' + kind;
}
function recordingName(title, mime, video) {
  const now = new Date(),
    two = x => String(x).padStart(2, '0'),
    day = [now.getFullYear(), two(now.getMonth() + 1), two(now.getDate())].join('-');
  const words = title
    .normalize('NFKD')
    .replace(/[^\p{L}\p{N}]+/gu, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return (
    (words || 'mahojiano') +
    '-' +
    day +
    '-' +
    two(now.getHours()) +
    two(now.getMinutes()) +
    two(now.getSeconds()) +
    clipName(mime, video)
      .slice(-5)
      .replace(/^[^.]*/, '')
  );
}
const sizeText = n => (n < 1048576 ? Math.max(1, Math.round(n / 1024)) + ' KB' : (n / 1048576).toFixed(1) + ' MB');

/* SHA-256 read piece by piece, because a long video does not fit in a phone's memory at once. */
const HASH_WORDS = (() => {
  const primes = [];
  for (let n = 2; primes.length < 64; n++) if (primes.every(x => n % x)) primes.push(n);
  const bits = x => ((x - Math.floor(x)) * 4294967296) | 0;
  return { start: primes.slice(0, 8).map(x => bits(Math.sqrt(x))), round: primes.map(x => bits(Math.cbrt(x))) };
})();
function hasher() {
  const state = Int32Array.from(HASH_WORDS.start),
    k = HASH_WORDS.round,
    w = new Int32Array(64),
    rest = new Uint8Array(64);
  let held = 0,
    total = 0;
  function block(data, at) {
    for (let i = 0; i < 16; i++, at += 4)
      w[i] = (data[at] << 24) | (data[at + 1] << 16) | (data[at + 2] << 8) | data[at + 3];
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15],
        y = w[i - 2];
      w[i] =
        (w[i - 16] +
          (((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3)) +
          w[i - 7] +
          (((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10))) |
        0;
    }
    let [a, b, c, d, e, f, g, h8] = state;
    for (let i = 0; i < 64; i++) {
      const one =
        (h8 +
          (((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7))) +
          ((e & f) ^ (~e & g)) +
          k[i] +
          w[i]) |
        0;
      const two =
        ((((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10))) +
          ((a & b) ^ (a & c) ^ (b & c))) |
        0;
      h8 = g;
      g = f;
      f = e;
      e = (d + one) | 0;
      d = c;
      c = b;
      b = a;
      a = (one + two) | 0;
    }
    [a, b, c, d, e, f, g, h8].forEach((x, i) => (state[i] += x));
  }
  function update(data) {
    total += data.length;
    let at = 0;
    if (held) {
      at = Math.min(64 - held, data.length);
      rest.set(data.subarray(0, at), held);
      held += at;
      if (held < 64) return;
      block(rest, 0);
      held = 0;
    }
    for (; at + 64 <= data.length; at += 64) block(data, at);
    rest.set(data.subarray(at));
    held = data.length - at;
  }
  function digest() {
    const length = total,
      tail = new Uint8Array(held < 56 ? 64 - held : 128 - held),
      view = new DataView(tail.buffer);
    tail[0] = 128;
    view.setUint32(tail.length - 8, Math.floor(length / 536870912));
    view.setUint32(tail.length - 4, (length * 8) >>> 0);
    update(tail);
    return [...state].map(x => (x >>> 0).toString(16).padStart(8, '0')).join('');
  }
  return { update, digest };
}
async function fingerprint(blobs) {
  const sum = hasher();
  for (const blob of blobs)
    for (let at = 0; at < blob.size; at += 1048576) {
      sum.update(new Uint8Array(await blob.slice(at, at + 1048576).arrayBuffer()));
      // Let the screen breathe between megabytes.
      await new Promise(r => setTimeout(r));
    }
  return sum.digest();
}

/* Sound: send, and send again when the server asks. */
async function sendSound(c) {
  const f = new FormData();
  f.append('file', await clipStore.bytes(c));
  const at = new URLSearchParams({ at_seconds: c.at || 0, role: c.role || 'answer' });
  await api('/cases/' + c.cid + '/interviews/' + c.interview + '/sound/' + c.id + '?' + at, 'POST', f);
  await clipStore.update(c.id, { kind: 'sound', sent: true });
}
const isSound = c => c.interview && c.kind !== 'full' && c.kind !== 'intro';
// `view` is the server's list. `gaps` also sends pieces whose words are missing.
async function sendMissing(path, interview, view, gaps = false) {
  const here = (await clipStore.list(interview)).filter(isSound).sort((a, b) => a.at - b.at),
    known = new Map(view.clips.map(x => [x.id, x])),
    unwritten = new Set(view.utterances.filter(u => !u.text && u.text_state !== 'done').map(u => u.clip_id));
  const due = here.filter(c => {
    const s = known.get(c.id);
    return (
      !s || s.state === 'needed' || (gaps && s.state !== 'waiting' && (s.state === 'failed' || unwritten.has(c.id)))
    );
  });
  if (due.length) {
    const intros = (await clipStore.list(interview)).filter(c => c.kind === 'intro');
    for (const person of view.participants.filter(x => x.introduced && !x.measured)) {
      const c = intros.filter(x => x.participant === person.id).pop();
      if (!c) continue;
      const f = new FormData();
      f.append('file', await clipStore.bytes(c));
      await api(path + '/participants/' + person.id + '/voice', 'POST', f);
    }
  }
  for (const c of due) await sendSound(c);
  return due.length;
}
async function sendOldClip(c) {
  if (c.interview) return sendSound(c);
  // Evidence recorded with an earlier version and never sent.
  const f = new FormData();
  f.append('file', await clipStore.bytes(c));
  await api('/cases/' + c.cid + '/evidence', 'POST', f);
  await clipStore.remove(c.id);
}
async function recoveryPanel() {
  const waiting = (await clipStore.list().catch(() => [])).filter(
    c => !c.sent && c.kind !== 'full' && c.kind !== 'intro'
  );
  if (!waiting.length) return null;
  const send = async list => {
    for (const c of list) await sendOldClip(c);
    toast(L('Sent', 'Imetumwa'));
    render();
  };
  const groups = new Map();
  for (const c of waiting) groups.set(c.interview || c.id, [...(groups.get(c.interview || c.id) || []), c]);
  return panel(
    L('Sound not yet sent', 'Sauti ambazo hazijatumwa'),
    muted(
      L(
        'The words cannot be written until the sound reaches the server. The recording is safe on this device.',
        'Maandishi hayawezi kuandaliwa hadi sauti ifike kwenye server. Rekodi ipo salama kwenye kifaa hiki.'
      )
    ),
    box(
      'stack',
      [...groups.values()].map(list =>
        listItem(
          list[0].title,
          new Date(list[0].created).toLocaleString() + ' · ' + list.length + ' ' + L('parts', 'sehemu'),
          '',
          [btn(L('Send', 'Tuma'), () => send(list), 'primary')],
          'interviews'
        )
      )
    )
  );
}
let playing = null;
// Play part of the sound from this device, or from the server for recordings made before version 5.4.
async function playSound(cid, clip, stored, from, to, onStop) {
  playing?.stop();
  const local = (await clipStore.list().catch(() => [])).find(c => c.id === clip);
  if (!local && !stored)
    throw Error(
      L('The sound is on the device that recorded it.', 'Sauti ipo kwenye kifaa kilichorekodi mahojiano haya.')
    );
  const url = local
      ? URL.createObjectURL(await clipStore.file(local))
      : '/cases/' + cid + '/evidence/' + clip + '/play',
    media = new Audio(url);
  const stop = () => {
    media.pause();
    media.removeAttribute('src');
    if (local) URL.revokeObjectURL(url);
    if (playing?.media === media) playing = null;
    onStop?.();
  };
  playing = { media, stop, clip, from };
  media.addEventListener('loadedmetadata', () => (media.currentTime = Math.max(0, from)), { once: true });
  media.addEventListener('timeupdate', () => media.currentTime >= to && stop());
  media.addEventListener('ended', stop);
  await media.play().catch(() => {
    stop();
    throw Error(L('Could not play this part.', 'Sehemu hii haikuchezeka.'));
  });
}

/* Full recordings: finish, register the fingerprint, save to the phone's files. */
async function freeSpace() {
  const x = await navigator.storage?.estimate?.().catch(() => null);
  return x?.quota ? x.quota - x.usage : null;
}
async function closeRecording(id, seconds = null) {
  const c = (await clipStore.list()).find(x => x.id === id);
  if (!c) return null;
  const blobs = await clipStore.parts(id);
  if (!blobs.length) {
    await clipStore.remove(id);
    return null;
  }
  const change = {
    seconds: seconds ?? blobs.length, // one part a second, for a recording that was cut off
    size: blobs.reduce((n, x) => n + x.size, 0),
    sha256: await fingerprint(blobs)
  };
  await clipStore.update(id, change);
  return { ...c, ...change };
}
// Finish recordings that were interrupted, and register those the server has not heard of.
async function registerRecordings(interview) {
  const changed = [];
  for (let c of (await clipStore.list(interview)).filter(x => x.kind === 'full' && !x.registered)) {
    if (!c.sha256) c = await closeRecording(c.id);
    if (!c) continue;
    await api('/cases/' + c.cid + '/interviews/' + c.interview + '/device-recordings/' + c.id, 'PUT', {
      name: c.name,
      mime: c.mime.split(';')[0],
      size: c.size,
      seconds: c.seconds,
      at_seconds: c.at || 0,
      sha256: c.sha256
    });
    await clipStore.update(c.id, { registered: true });
    changed.push(c.id);
  }
  return changed.length;
}
/* The phone app writes the file in pieces: one message out, one answer back. */
const phoneFiles = {
  ready: () => !!window.HugoFiles?.postMessage,
  answer: null,
  ask(message) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.reply(false, ''), 60000);
      this.answer = (ok, text) => {
        clearTimeout(timer);
        this.answer = null;
        ok
          ? resolve(text)
          : reject(Error(text || L('The phone could not save the file.', 'Simu imeshindwa kuhifadhi faili.')));
      };
      window.HugoFiles.postMessage(JSON.stringify(message));
    });
  },
  reply(ok, text) {
    this.answer?.(ok, text);
  }
};
window.hugoFilesReply = (ok, text) => phoneFiles.reply(ok, text);
const base64 = async blob => {
  const reader = new FileReader();
  await new Promise((resolve, reject) => {
    reader.onload = resolve;
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
  return reader.result.slice(reader.result.indexOf(',') + 1);
};
let savingFile = false;
async function saveToFiles(c, onProgress) {
  if (savingFile) throw Error(L('Another file is being saved.', 'Faili lingine linahifadhiwa.'));
  savingFile = true;
  let place = 'downloads';
  try {
    const file = await clipStore.file(c);
    if (phoneFiles.ready()) {
      await phoneFiles.ask({ op: 'begin', name: c.name, mime: file.type.split(';')[0] });
      try {
        for (let at = 0; at < file.size; at += 786432) {
          await phoneFiles.ask({ op: 'write', data: await base64(file.slice(at, at + 786432)) });
          onProgress?.(Math.min(100, Math.round((100 * (at + 786432)) / file.size)));
        }
        place = await phoneFiles.ask({ op: 'end' });
      } catch (e) {
        await phoneFiles.ask({ op: 'abort' }).catch(() => {});
        throw e;
      }
    } else if (inApp())
      throw Error(L('Update the app to save files to the phone.', 'Sasisha app ili uhifadhi faili kwenye simu.'));
    else {
      const a = el('a'),
        url = URL.createObjectURL(file);
      a.href = url;
      a.download = c.name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    }
    await clipStore.update(c.id, { saved: true });
    return place;
  } finally {
    savingFile = false;
  }
}
async function playRecording(c) {
  const url = URL.createObjectURL(await clipStore.file(c)),
    player = el(c.mime.startsWith('video/') ? 'video' : 'audio', 'interview-preview');
  player.controls = true;
  player.playsInline = true;
  player.src = url;
  // A file written live has no length in it. Jumping to the end once lets the player find it.
  player.addEventListener(
    'loadedmetadata',
    () => {
      if (Number.isFinite(player.duration)) return;
      player.addEventListener('timeupdate', () => (player.currentTime = 0), { once: true });
      player.currentTime = 1e7;
    },
    { once: true }
  );
  modal(c.title, player);
  $('dialog').addEventListener(
    'close',
    () => {
      player.pause();
      URL.revokeObjectURL(url);
    },
    { once: true }
  );
}
function checkFile(known) {
  const input = el('input'),
    out = box('stack');
  input.type = 'file';
  input.accept = 'video/*,audio/*';
  input.setAttribute('aria-label', L('Recording file', 'Faili la rekodi'));
  input.addEventListener('change', async () => {
    const file = input.files[0];
    if (!file) return;
    out.replaceChildren(muted(L('Checking…', 'Inakagua…')));
    const sum = await fingerprint([file]),
      match = known.find(x => x.sha256 === sum);
    out.replaceChildren(
      match
        ? notice(
            L('This is the original recording: ', 'Hii ndiyo rekodi ya awali: ') +
              new Date(match.created_at || match.created).toLocaleString(),
            true
          )
        : notice(
            L(
              'This file does not match any recording of this interview. It was changed, or it is another file.',
              'Faili hili halilingani na rekodi yoyote ya mahojiano haya. Limebadilishwa, au ni faili lingine.'
            )
          )
    );
  });
  modal(
    L('Check a recording', 'Kagua rekodi'),
    box(
      'stack',
      p(
        L(
          'Choose the file. It is checked on this device and is not sent anywhere.',
          'Chagua faili. Linakaguliwa kwenye kifaa hiki na halitumwi popote.'
        )
      ),
      input,
      out
    )
  );
}
/* Recordings on this device, for one interview or for all of them. */
function devicePanel(interview = null, path = '') {
  const root = box('device-recordings');
  async function load() {
    const here = (await clipStore.list(interview).catch(() => []))
      .filter(c => c.kind === 'full')
      .sort((a, b) => b.created - a.created);
    const known = path ? (await api(path)).device_recordings : [],
      elsewhere = known.filter(x => !here.some(c => c.id === x.id));
    if (!here.length && !elsewhere.length) return root.replaceChildren();
    root.replaceChildren(
      panel(
        L('Recordings on this device', 'Rekodi kwenye kifaa hiki'),
        muted(
          L(
            'Recordings are not kept on the server. Save them to your files so they survive if the app is removed.',
            'Rekodi hazihifadhiwi kwenye server. Zihifadhi kwenye mafaili ili zibaki hata app ikiondolewa.'
          )
        ),
        here.map(row),
        elsewhere.map(x =>
          box(
            'recording',
            box(
              'recording-name',
              h('strong', x.name),
              muted(
                clockText(x.seconds) +
                  ' · ' +
                  sizeText(x.size) +
                  ' · ' +
                  L('on the device of ', 'ipo kwenye kifaa cha ') +
                  (x.recorded_by || '—')
              )
            )
          )
        ),
        known.length
          ? btn(L('Check a recording file', 'Kagua faili la rekodi'), () => checkFile(known), 'text-button')
          : null
      )
    );
  }
  function row(c) {
    const state = muted(
      c.saved ? L('Saved to files', 'Imehifadhiwa kwenye mafaili') : L('Only inside this app', 'Ipo ndani ya app tu')
    );
    return box(
      'recording',
      box(
        'recording-name',
        h('strong', interview ? c.name : c.title),
        muted(
          [new Date(c.created).toLocaleString(), c.seconds ? clockText(c.seconds) : '', c.size ? sizeText(c.size) : '']
            .filter(Boolean)
            .join(' · ')
        ),
        state
      ),
      box(
        'row',
        btn(L('Play', 'Cheza'), () => playRecording(c)),
        btn(
          L('Save to files', 'Hifadhi kwenye mafaili'),
          async () => {
            await saveToFiles(c, n => (state.textContent = L('Saving… ', 'Inahifadhi… ') + n + '%'));
            await load();
          },
          c.saved ? 'outline' : 'primary'
        ),
        btn(
          L('Delete', 'Futa'),
          async () => {
            const sounds = (await clipStore.list(c.interview)).filter(x => x.recording === c.id);
            if (sounds.some(x => !x.sent))
              throw Error(L('Send the sound first.', 'Sauti ya rekodi hii haijatumwa bado. Itume kwanza.'));
            if (
              !confirm(
                c.saved
                  ? L(
                      'Delete the copy inside the app? The file you saved stays.',
                      'Futa nakala iliyo ndani ya app? Faili ulilohifadhi litabaki.'
                    )
                  : L(
                      'This recording is not saved anywhere else. Delete it for good?',
                      'Rekodi hii haijahifadhiwa mahali pengine. Uifute kabisa?'
                    )
              )
            )
              return;
            for (const x of [c, ...sounds]) await clipStore.remove(x.id);
            await load();
          },
          'text-button'
        )
      )
    );
  }
  root.refresh = load;
  load().catch(() => {});
  return root;
}
