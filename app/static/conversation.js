'use strict';

// People in the interview, their spoken introductions, and the conversation built from the recordings.
// Loaded after app.js and uses its helpers.
const clockText = s => {
  const n = Math.max(0, Math.floor(s)),
    two = x => String(x).padStart(2, '0');
  return (n >= 3600 ? Math.floor(n / 3600) + ':' : '') + two(Math.floor((n % 3600) / 60)) + ':' + two(n % 60);
};
const introText = person =>
  person.role === 'interviewee'
    ? L(
        'My name is ' + person.name + '. I am being interviewed, and I agree to be recorded.',
        'Naitwa ' + person.name + ', nahojiwa, na nimeridhia kurekodiwa.'
      )
    : L(
        'My name is ' + person.name + '. I am one of the interviewers.',
        'Naitwa ' + person.name + ', mimi ni mhojaji.'
      );
const roleLabel = role => (role === 'interviewee' ? L('Interviewee', 'Mhojiwa') : L('Interviewer', 'Mhojaji'));

// The introduction stays on this device; the server keeps only the measurement, until the conversation is confirmed.
async function keepIntro(path, person, file) {
  const [, , cid, , interview] = path.split('/'),
    id = crypto.randomUUID();
  try {
    for (const c of await clipStore.list(interview))
      if (c.kind === 'intro' && c.participant === person.id) await clipStore.remove(c.id);
    await clipStore.begin({
      id,
      kind: 'intro',
      user: auth.id,
      cid,
      interview,
      participant: person.id,
      title: person.name,
      name: file.name,
      mime: file.type,
      created: Date.now()
    });
    await clipStore.part(id, file);
  } catch (_) {
    // Without it, separating the voices again later needs a new introduction. Nothing else is lost.
  }
}
function recordIntro(path, person, onSaved) {
  let mic = null,
    taking = null,
    timer = null,
    closed = false;
  const state = p(L('Press the button, then say this sentence:', 'Bonyeza kitufe, kisha asome sentensi hii:'));
  const bar = el('progress', 'intro-progress');
  bar.max = 6;
  bar.value = 0;
  bar.hidden = true;
  const release = () => {
    clearInterval(timer);
    mic?.getTracks().forEach(t => t.stop());
    mic = null;
  };
  const go = btn(
    L('Record voice', 'Rekodi sauti'),
    async () => {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
        throw Error(L('Recording is not available on this device.', 'Kifaa hiki hakiwezi kurekodi.'));
      mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (closed) return release();
      const parts = [];
      taking = new MediaRecorder(mic, { audioBitsPerSecond: 64000 });
      const stopped = new Promise(done => (taking.onstop = done));
      taking.ondataavailable = e => e.data.size && parts.push(e.data);
      taking.start();
      bar.hidden = false;
      state.textContent = L('Recording. Read the sentence now:', 'Inarekodi. Soma sentensi sasa:');
      const began = performance.now();
      timer = setInterval(() => {
        bar.value = (performance.now() - began) / 1000;
        if (bar.value >= bar.max && taking.state !== 'inactive') taking.stop();
      }, 100);
      await stopped;
      const mime = taking.mimeType || 'audio/webm';
      release();
      if (closed) return;
      state.textContent = L('Checking the voice…', 'Inakagua sauti…');
      const data = new FormData(),
        file = new File(parts, clipName(mime, false), { type: mime });
      data.append('file', file);
      try {
        const people = await api(path + '/participants/' + person.id + '/voice', 'POST', data);
        await keepIntro(path, person, file);
        onSaved(people);
        closeModal();
        toast(L('Voice saved', 'Sauti imehifadhiwa'));
      } catch (e) {
        bar.hidden = true;
        state.textContent = e.message;
      }
    },
    'primary'
  );
  $('dialog').addEventListener(
    'close',
    () => {
      closed = true;
      if (taking && taking.state !== 'inactive') taking.stop();
      release();
    },
    { once: true }
  );
  modal(
    person.name,
    box(
      'stack intro',
      state,
      p(introText(person), 'intro-sentence'),
      bar,
      go,
      muted(
        L(
          'The voice is measured by this system only, for this interview only. The sound stays on this device.',
          'Sauti inapimwa na mfumo huu tu, kwa mahojiano haya tu. Rekodi yake inabaki kwenye kifaa hiki.'
        )
      )
    )
  );
}

function participantsPanel(path, detail, cap, onChange) {
  const list = box('people');
  const nameForm = (title, person, send) =>
    modal(
      title,
      box(
        'stack',
        form(
          [field('name', L('Name', 'Jina'), 'text', { required: true, max: 100, value: person?.name || '' })],
          L('Save', 'Hifadhi'),
          async data => {
            update(await send(data.name));
            closeModal();
          }
        ),
        person
          ? btn(
              L('Remove this person', 'Ondoa mtu huyu'),
              async () => {
                if (!confirm(L('Remove this person?', 'Ondoa mtu huyu?'))) return;
                update(await api(path + '/participants/' + person.id, 'DELETE'));
                closeModal();
              },
              'text-button'
            )
          : null
      )
    );
  function update(people) {
    detail.participants = people;
    draw();
    onChange?.();
  }
  function draw() {
    const people = detail.participants,
      count = role => people.filter(x => x.role === role).length;
    const create = role => () =>
      nameForm(roleLabel(role), null, name => api(path + '/participants', 'POST', { name, role }));
    list.replaceChildren(
      ...people.map(x =>
        box(
          'person',
          box(
            'person-name',
            h('strong', x.name),
            muted(
              roleLabel(x.role) +
                (cap.speakers
                  ? ' · ' + (x.introduced ? L('voice saved', 'sauti ipo') : L('no voice yet', 'bado sauti'))
                  : '')
            )
          ),
          btn(
            L('Edit', 'Hariri'),
            () => nameForm(roleLabel(x.role), x, name => api(path + '/participants/' + x.id, 'PATCH', { name })),
            'text-button'
          ),
          cap.speakers
            ? btn(
                x.introduced ? L('Record again', 'Rekodi tena') : L('Record voice', 'Rekodi sauti'),
                () => recordIntro(path, x, update),
                x === people.find(y => !y.introduced) ? 'primary' : 'outline'
              )
            : null
        )
      ),
      box(
        'row',
        count('interviewee') ? null : btn(L('Add interviewee', 'Ongeza mhojiwa'), create('interviewee')),
        count('interviewer') < 3 ? btn(L('Add interviewer', 'Ongeza mhojaji'), create('interviewer')) : null
      )
    );
  }
  draw();
  const card = panel(
    L('Who is in the room', 'Washiriki'),
    cap.speakers
      ? muted(
          L(
            'Each person says one sentence, so the system can tell who is speaking.',
            'Kila mtu aseme sentensi moja, ili mfumo ujue nani anaongea.'
          )
        )
      : null,
    list
  );
  card.classList.add('people-panel');
  return card;
}

function conversationPanel(cid, detail, onStatements) {
  const path = '/cases/' + cid + '/interviews/' + detail.id;
  const root = box('conversation');
  let data = null,
    timer = null,
    sending = false,
    trouble = '';
  const alive = () => root.isConnected;
  const busy = () => sending || data?.state === 'working';
  const person = id => data.participants.find(x => x.id === id);
  async function load(gaps = false) {
    clearTimeout(timer);
    data = await api(path + '/transcript');
    draw();
    if (!sending && !readonly() && data.state !== 'confirmed') await send(gaps);
    if (data.state === 'working')
      timer = setTimeout(() => {
        if (alive()) load().catch(e => toast(e.message, true));
      }, 2500);
  }
  // Give the server the sound it has not had, or has lost. The recording itself stays here.
  async function send(gaps) {
    sending = true;
    trouble = '';
    try {
      if (gaps && data.waiting_on_server) data = await api(path + '/transcript', 'POST', {});
      if (await sendMissing(path, detail.id, data, gaps)) data = await api(path + '/transcript');
    } catch (e) {
      trouble = e.message;
    }
    sending = false;
    draw();
  }
  async function again() {
    const here = new Set((await clipStore.list(detail.id)).map(c => c.id));
    if (data.clips.some(c => c.role === 'answer' && !c.stored && !here.has(c.id)))
      throw Error(
        L(
          'Do this on the device that recorded the interview. The sound is there.',
          'Fanya hivi kwenye kifaa kilichorekodi mahojiano. Sauti ipo huko.'
        )
      );
    if (
      !confirm(
        L(
          'Separate the speakers again? Corrections made here will be lost.',
          'Tenganisha wasemaji upya? Marekebisho uliyofanya hapa yatapotea.'
        )
      )
    )
      return;
    data = await api(path + '/transcript', 'POST', { again: true });
    await load();
  }
  function progress() {
    const own = data.clips.filter(c => c.role === 'answer');
    return (
      L('Preparing the words… ', 'Inaandaa maandishi… ') +
      own.filter(c => c.state === 'done' || c.state === 'failed').length +
      '/' +
      own.length
    );
  }
  function play(u, button) {
    const label = button.textContent;
    button.textContent = L('Stop', 'Simamisha');
    return playSound(
      cid,
      u.clip_id,
      u.stored,
      u.start_s - 0.2,
      u.end_s + 0.2,
      () => (button.textContent = label)
    ).catch(e => {
      button.textContent = label;
      throw e;
    });
  }
  const save = async (u, change) => {
    data = await api(path + '/transcript/' + u.id, 'PATCH', change);
    draw();
  };
  function chooseSpeaker(u) {
    const same = data.utterances.filter(x => x.voice_key === u.voice_key).length;
    const whole = field(
      'whole',
      L('Apply to all ' + same + ' parts with this voice', 'Tumia kwa sehemu zote ' + same + ' za sauti hii'),
      'checkbox',
      { value: !u.participant_id }
    );
    modal(
      L('Who is speaking here?', 'Nani anaongea hapa?'),
      box(
        'stack',
        same > 1 ? whole : null,
        data.participants.length
          ? box(
              'speaker-choice',
              data.participants.map(x =>
                btn(
                  x.name + ' · ' + roleLabel(x.role),
                  async () => {
                    await save(u, {
                      participant_id: x.id,
                      whole_voice: same > 1 && whole.querySelector('input').checked
                    });
                    closeModal();
                  },
                  x.id === u.participant_id ? 'primary' : 'outline'
                )
              )
            )
          : empty(L('Add the participants first.', 'Ongeza washiriki kwanza.'))
      )
    );
  }
  const editText = u =>
    modal(
      L('Correct the words', 'Rekebisha maneno'),
      form(
        [field('text', L('What was said', 'Kilichosemwa'), 'textarea', { value: u.text, max: 5000 })],
        L('Save', 'Hifadhi'),
        async d => {
          await save(u, { text: d.text });
          closeModal();
        }
      )
    );
  function bubble(u) {
    const who = person(u.participant_id),
      fixed = data.state === 'confirmed' || readonly();
    const name = who ? who.name : L('Voice ', 'Sauti ') + u.voice_key.replace('v:', '');
    const listen = btn(
      L('Listen', 'Sikiliza'),
      () => {
        if (listen.textContent === L('Stop', 'Simamisha')) return playing?.stop();
        return play(u, listen);
      },
      'text-button'
    );
    return box(
      'said ' + (who ? who.role : 'unknown'),
      box(
        'said-head',
        fixed ? h('strong', name) : btn(name, () => chooseSpeaker(u), 'speaker-name'),
        muted(clockText(u.clip_at + u.start_s)),
        !u.sure && !fixed ? tag(L('Check speaker', 'Hakiki msemaji'), 'warn') : null
      ),
      p(
        u.text ||
          (u.text_state === 'failed'
            ? L('Not written. Continue to retry.', 'Haijaandikwa. Bonyeza endelea.')
            : L('No words yet', 'Bado hakuna maneno')),
        u.text ? '' : 'muted'
      ),
      box('row', listen, fixed ? null : btn(L('Edit', 'Hariri'), () => editText(u), 'text-button'))
    );
  }
  function draw() {
    const items = [h('h2', L('Conversation', 'Mazungumzo'))];
    const rows = data.utterances,
      write = !readonly();
    const lost = data.clips.filter(c => c.state === 'needed'),
      failed = data.clips.filter(c => c.state === 'failed');
    if (!data.clips.length && !data.waiting_on_server && !sending && !trouble)
      items.push(empty(L('Record the interview first.', 'Rekodi mahojiano kwanza.')));
    else if (busy())
      items.push(
        box('working', el('span', 'spinner'), p(progress())),
        muted(
          L(
            'The sound is removed from the server as soon as its words are ready.',
            'Sauti inafutwa kwenye server mara tu maandishi yake yakiwa tayari.'
          )
        )
      );
    else {
      if (trouble) items.push(notice(trouble));
      else if (lost.length)
        items.push(
          notice(
            L(
              'Some sound is on the device that recorded it. Open this interview there to finish.',
              'Baadhi ya sauti ipo kwenye kifaa kilichorekodi. Fungua mahojiano haya kwenye kifaa hicho ili kumalizia.'
            )
          )
        );
      for (const note of new Set(failed.map(c => c.note))) items.push(notice(oneLanguage(note)));
      if (data.text_ready && data.unwritten && !failed.length && !lost.length)
        items.push(
          notice(
            L(
              'Speakers are separated. Type the words, or allow external AI and press Continue.',
              'Wasemaji wametenganishwa. Andika maneno mwenyewe, au ruhusu AI ya nje kisha ubonyeze Endelea.'
            )
          )
        );
      if (!data.text_ready && data.unwritten)
        items.push(
          notice(
            L(
              'Automatic writing is not set up. Type the words yourself.',
              'Kuandika kwa AI hakujawekwa. Andika maneno mwenyewe.'
            )
          )
        );
      if (!data.speakers_ready && !rows.length)
        items.push(
          notice(
            L(
              'Speaker separation is not installed on this server.',
              'Kutenganisha wasemaji hakujawekwa kwenye server hii.'
            )
          )
        );
      const unsure = rows.filter(u => !u.sure).length;
      if (rows.length && data.state !== 'confirmed')
        items.push(
          muted(
            unsure
              ? L(
                  unsure + ' parts need a speaker check. Tap a name to correct it.',
                  'Sehemu ' + unsure + ' zinahitaji kuhakiki msemaji. Gusa jina kurekebisha.'
                )
              : L(
                  'Read through and correct anything wrong, then confirm.',
                  'Soma na urekebishe palipokosewa, kisha uthibitishe.'
                )
          )
        );
      if (rows.length) items.push(box('talk', rows.map(bubble)));
      if (data.state === 'confirmed')
        items.push(
          notice(
            L(
              "Confirmed. The interviewee's words are now statements in the case.",
              'Imethibitishwa. Maneno ya mhojiwa sasa ni kauli kwenye kesi.'
            ),
            true
          )
        );
      if (write)
        items.push(
          box(
            'row',
            data.state !== 'confirmed' &&
              (data.waiting_on_server || data.unwritten || failed.length || lost.length || trouble)
              ? btn(
                  rows.length ? L('Continue', 'Endelea') : L('Prepare conversation', 'Andaa mazungumzo'),
                  () => load(true),
                  rows.length ? 'outline' : 'primary'
                )
              : null,
            rows.some(u => u.text) && data.state !== 'confirmed'
              ? btn(
                  L('Confirm conversation', 'Thibitisha mazungumzo'),
                  async () => {
                    data = await api(path + '/transcript/confirm', 'POST', {});
                    draw();
                    await onStatements?.();
                  },
                  'primary'
                )
              : null,
            rows.length && data.state !== 'confirmed'
              ? btn(L('Separate again', 'Tenganisha upya'), again, 'text-button')
              : null,
            data.state === 'confirmed'
              ? btn(
                  L('Reopen for changes', 'Fungua kurekebisha'),
                  async () => {
                    data = await api(path + '/transcript/reopen', 'POST', {});
                    draw();
                    await onStatements?.();
                  },
                  'text-button'
                )
              : null
          )
        );
    }
    root.replaceChildren(...items);
  }
  root.refresh = () => load();
  root.append(muted(L('Loading…', 'Inapakia…')));
  load().catch(e => root.replaceChildren(notice(e.message)));
  return root;
}
