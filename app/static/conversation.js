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
      const data = new FormData();
      data.append('file', new File(parts, clipName(mime, false), { type: mime }));
      try {
        onSaved(await api(path + '/participants/' + person.id + '/voice', 'POST', data));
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
          'The voice is compared on this system only, for this interview only. It is not sent to an AI company for speaker matching.',
          'Sauti inalinganishwa ndani ya mfumo huu tu, kwa mahojiano haya tu. Haitumwi kwa kampuni ya AI kwa ajili ya kumtambua msemaji.'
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
      form(
        [field('name', L('Name', 'Jina'), 'text', { required: true, max: 100, value: person?.name || '' })],
        L('Save', 'Hifadhi'),
        async data => {
          update(await send(data.name));
          closeModal();
        }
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
          box('person-name', h('strong', x.name), muted(roleLabel(x.role))),
          cap.speakers
            ? tag(
                x.introduced ? L('Voice saved', 'Sauti ipo') : L('No voice yet', 'Bado sauti'),
                x.introduced ? 'ok' : 'warn'
              )
            : null,
          box(
            'row',
            cap.speakers
              ? btn(
                  x.introduced ? L('Record again', 'Rekodi tena') : L('Record voice', 'Rekodi sauti'),
                  () => recordIntro(path, x, update),
                  x.introduced ? 'outline' : 'primary'
                )
              : null,
            btn(
              L('Edit', 'Hariri'),
              () =>
                nameForm(L('Edit name', 'Hariri jina'), x, name =>
                  api(path + '/participants/' + x.id, 'PATCH', { name })
                ),
              'text-button'
            ),
            btn(
              L('Remove', 'Ondoa'),
              async () => {
                if (confirm(L('Remove this person?', 'Ondoa mtu huyu?')))
                  update(await api(path + '/participants/' + x.id, 'DELETE'));
              },
              'text-button'
            )
          )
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
    player = null;
  const alive = () => root.isConnected;
  const busy = () => ['queued', 'working'].includes(data?.state);
  const person = id => data.participants.find(x => x.id === id);
  async function load() {
    clearTimeout(timer);
    data = await api(path + '/transcript');
    draw();
    if (busy())
      timer = setTimeout(() => {
        if (alive()) load().catch(e => toast(e.message, true));
      }, 2500);
  }
  async function prepare(again = false) {
    if (
      again &&
      !confirm(
        L(
          'Separate the speakers again? Corrections made here will be lost.',
          'Tenganisha wasemaji upya? Marekebisho uliyofanya hapa yatapotea.'
        )
      )
    )
      return;
    await api(path + '/transcript', 'POST', { again });
    await load();
  }
  function progress() {
    const [stage, count] = (data.note || '').split(' ');
    return data.state === 'queued'
      ? L('Waiting to start…', 'Inasubiri kuanza…')
      : stage === 'text'
        ? L('Writing the words… ', 'Inaandika maneno… ') + count
        : L('Working out who is speaking… ', 'Inatambua nani anaongea… ') + (count || '');
  }
  function play(u, button) {
    player?.stop();
    const media = new Audio('/cases/' + cid + '/evidence/' + u.evidence_id + '/play');
    const label = button.textContent;
    const stop = () => {
      media.pause();
      media.removeAttribute('src');
      button.textContent = label;
      if (player?.media === media) player = null;
    };
    player = { id: u.id, media, stop };
    button.textContent = L('Stop', 'Simamisha');
    media.addEventListener('loadedmetadata', () => (media.currentTime = Math.max(0, u.start_s - 0.2)), { once: true });
    media.addEventListener('timeupdate', () => {
      if (media.currentTime >= u.end_s + 0.2 || !alive()) stop();
    });
    media.addEventListener('ended', stop);
    media.play().catch(() => {
      stop();
      toast(L('Could not play this part.', 'Sehemu hii haikuchezeka.'), true);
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
        if (player?.id === u.id) return player.stop();
        play(u, listen);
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
    if (!data.recordings) items.push(empty(L('Record the interview first.', 'Rekodi mahojiano kwanza.')));
    else if (busy())
      items.push(
        box('working', el('span', 'spinner'), p(progress())),
        muted(
          L(
            'You may leave this page. The work continues on the server.',
            'Unaweza kuondoka kwenye ukurasa huu. Kazi inaendelea kwenye server.'
          )
        )
      );
    else {
      if (data.note) items.push(notice(oneLanguage(data.note)));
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
            data.state !== 'confirmed' && (data.new_recordings || data.unwritten || data.state === 'failed')
              ? btn(
                  rows.length ? L('Continue', 'Endelea') : L('Prepare conversation', 'Andaa mazungumzo'),
                  () => prepare(),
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
              ? btn(L('Separate again', 'Tenganisha upya'), () => prepare(true), 'text-button')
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
  root.refresh = load;
  root.prepare = prepare;
  root.append(muted(L('Loading…', 'Inapakia…')));
  load().catch(e => root.replaceChildren(notice(e.message)));
  return root;
}
