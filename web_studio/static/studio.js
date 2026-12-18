'use strict';

const $ = (id) => document.getElementById(id);
const sections = ['coach', 'attempt', 'pending', 'review', 'history', 'progress', 'settings'];
const navigation = ['coach', 'history', 'progress', 'settings'];
const darkSystem = matchMedia('(prefers-color-scheme: dark)');
const phaseLabels = {
  'Phase 1/4 - Foundation': '1/4 · Fondasi',
  'Phase 2/4 - Application': '2/4 · Penerapan',
  'Phase 3/4 - Simulation': '3/4 · Simulasi',
  'Phase 4/4 - Closing': '4/4 · Penutupan (latihan ringan)',
  'Exam day': 'Ujian / program selesai',
};
const practiceStatus = { 'Log evidence': 'Belum ada bukti terkonfirmasi', 'Open': 'Perlu latihan lanjut' };
let state;
let busy = false;
let timer = null;
let draftDebounce, draftDeadline, draftWrite, draftFlight;
let draftDirty = false;
let draftConflict = false;
const flowView = () => ({draft: 'attempt', pending: 'pending', reviewed: 'review'}[state.active?.state] || 'coach');
const retryBlocked = () => ['quota', 'rate_limit', 'billing', 'route_disabled'].includes(state?.active?.evaluation?.reason);

function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function dateText(value) {
  return new Intl.DateTimeFormat('id-ID', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(value + 'T00:00:00Z'));
}

function show(view, focus = true) {
  for (const part of sections) $(part + '-view').hidden = part !== view;
  for (const part of navigation) $('nav-' + part).removeAttribute('aria-current');
  $('nav-' + (navigation.includes(view) ? view : 'coach')).setAttribute('aria-current', 'page');
  if (focus) $(view + '-title').focus();
}

function feedbackInto(target, feedback, original, passage) {
  const status = element('span', feedback.status === 'Minor issue' ? 'Partly correct' : feedback.status, 'tag');
  status.lang = 'en';
  target.replaceChildren(status, element('p', feedback.source + (feedback.model_route ? ` · ${feedback.model_route}` : ''), 'small muted'));
  if (feedback.status === 'Minor issue') target.append(element('p', 'Minor issue', 'small muted'));
  if (feedback.confidence || feedback.reading) {
    const confidence = element('p', 'Kekuatan bukti: ', 'small muted');
    const level = element('span', feedback.confidence || 'Exact key for these items only');
    level.lang = 'en';
    confidence.append(level);
    target.append(confidence);
  }
  if (feedback.quote) {
    if (feedback.issue) target.append(element('h3', 'Kutipan asli', 'feedback-label'));
    const quote = element('blockquote');
    if (feedback.issue) quote.append(element('mark', feedback.quote));
    else quote.textContent = feedback.quote;
    quote.lang = 'en';
    target.append(quote);
  }
  if (feedback.issue && feedback.fix) {
    const explanation = element('dl', undefined, 'feedback-details');
    row(explanation, 'Kategori', feedback.issue.category, 'en');
    row(explanation, 'Koreksi', feedback.fix, 'en');
    row(explanation, 'Mengapa', feedback.issue.explanation, 'en');
    row(explanation, 'Aturan', (feedback.criterion_id === 'subject_verb_agreement' ? 'G-01 · ' : '') + feedback.issue.rule, 'en');
    target.append(explanation);
    const diff = element('p', undefined, 'result-diff');
    diff.lang = 'en';
    diff.append(element('del', feedback.quote), document.createTextNode(' → '), element('ins', feedback.fix));
    target.append(diff);
    if (feedback.issue_count > 1) target.append(element('p', `${feedback.issue_count} kalimat perlu diperbaiki. Mulai dari satu koreksi di atas.`, 'small muted'));
  } else {
    const note = element('p', feedback.note, 'preserve');
    note.lang = 'en';
    target.append(note);
  }
  if (feedback.checklist) {
    const checklist = element('dl');
    for (const [label, present] of Object.entries(feedback.checklist)) row(checklist, label, present ? 'Present' : 'Missing', 'en', 'en');
    target.append(element('h3', 'Cek pilihanmu', 'feedback-label'), checklist);
  }
  if (feedback.corrected_version) {
    const corrected = element('p', feedback.corrected_version, 'preserve');
    corrected.lang = 'en';
    const agreement = feedback.criterion_id === 'subject_verb_agreement';
    target.append(element('h3', agreement ? 'Jawaban setelah koreksi subjek–verba' : 'Jawaban yang benar', 'feedback-label'), corrected);
    if (agreement) target.append(element('p', 'Hanya pola subjek–verba yang diperiksa. Aspek Writing lainnya tidak dinilai.', 'small muted'));
  } else if (feedback.issue && feedback.fix && typeof original === 'string') {
    const start = feedback.issue.start;
    const chars = Array.from(original);
    const end = start + Array.from(feedback.quote).length;
    if (Number.isInteger(start) && start >= 0 && chars.slice(start, end).join('') === feedback.quote) {
      const before = element('p', undefined, 'preserve');
      before.append(chars.slice(0, start).join(''), element('mark', feedback.quote), chars.slice(end).join(''));
      const after = element('p', chars.slice(0, start).join('') + feedback.fix + chars.slice(end).join(''), 'preserve');
      before.lang = after.lang = 'en';
      const context = element('details');
      context.append(element('summary', 'Jawaban dengan sorotan dan satu koreksi'), before, element('h3', 'Versi dengan satu koreksi', 'feedback-label'), after);
      target.append(context);
    }
  }
  if (feedback.checks?.length) {
    const checked = element('details');
    const pairs = element('dl');
    for (const item of feedback.checks) row(pairs, item.quote, item.why, 'en', 'en');
    checked.append(element('summary', 'Bagian yang tepat'), pairs);
    target.append(checked);
  }
  if (feedback.takeaway) {
    const tip = element('div', undefined, 'takeaway');
    const message = element('p', feedback.takeaway);
    message.lang = 'en';
    tip.append(element('h3', 'Ingat satu hal', 'feedback-label'), message);
    target.append(tip);
  }
  if (feedback.reading) {
    const desk = readingDesk(passage, 'Jawaban dan pembahasan');
    const key = element('p', feedback.reading.items.map(item => `${item.id}. ${item.key}`).join(' · '), 'preserve');
    key.lang = 'en';
    desk.work.append(element('h3', 'Kunci jawaban Reading', 'feedback-label'), key);
    const list = element('div', undefined, 'reading-results');
    const outcomes = {'Correct': 'Benar', 'Unanswered': 'Kosong', 'Word limit exceeded': 'Melebihi batas kata', 'Answer mismatch': 'Tidak cocok dengan kunci'};
    const selected = feedback.reading.items.find(item => item.outcome !== 'Correct') || feedback.reading.items[0];
    const legend = element('p', '✓ Benar · × Salah atau salah format · ○ Kosong', 'reading-count small muted');
    desk.numbers.after(legend);
    let current;
    function selectItem(detail) {
      if (current === detail) return;
      if (current) current.open = false;
      current = detail;
      desk.clearMark();
    }
    for (const item of feedback.reading.items) {
      const detail = element('details');
      detail.open = item === selected;
      if (detail.open) current = detail;
      const summary = element('summary', `${item.id}. ${item.kind} — ${outcomes[item.outcome] || item.outcome}`);
      summary.addEventListener('click', () => selectItem(detail));
      const meta = element('dl');
      row(meta, 'Soal', item.prompt, 'en');
      row(meta, 'Jawabanmu', item.answer || 'Belum dijawab', item.answer ? 'en' : 'id');
      row(meta, 'Kunci', item.key, 'en');
      if (item.choice_explanation) row(meta, 'Mengapa pilihanmu bukan yang terbaik', item.choice_explanation, 'en');
      if (item.kind_id === 'heading') row(meta, 'Mengapa heading ini tepat', item.explanation, 'en');
      const excerpt = element('blockquote', item.excerpt);
      excerpt.lang = 'en';
      const explanation = element('p', item.explanation);
      explanation.lang = 'en';
      detail.append(summary, meta, element('p', `${item.context_only ? 'Konteks, bukan bukti langsung' : 'Bukti'} · Paragraf ${item.paragraph}`, 'small muted'), excerpt);
      if (item.kind_id !== 'heading') detail.append(explanation);
      const symbol = {'Correct': '✓', 'Unanswered': '○'}[item.outcome] || '×';
      const jump = readingButton(`${item.id} ${symbol}`, () => {
        desk.select('work');
        selectItem(detail);
        detail.open = true;
        readingJump(summary, desk.work);
      });
      jump.setAttribute('aria-label', `Soal ${item.id}: ${outcomes[item.outcome] || item.outcome}`);
      desk.numbers.append(jump);
      const evidenceButton = readingButton(`${item.context_only ? 'Lihat konteks' : 'Lihat bukti'} · ${item.paragraph}`, () => {
        desk.mark(item.paragraph, item.excerpt);
      });
      if (desk.paragraphs.has(item.paragraph)) detail.append(evidenceButton);
      list.append(detail);
    }
    desk.work.append(list);
    target.append(desk.root);
  }
  if (feedback.essay) {
    const essay = feedback.essay;
    const metrics = element('dl');
    row(metrics, 'Panjang tulisan', `${essay.words} kata · target ${essay.minimum}${essay.under ? ' · di bawah target' : ''}`);
    row(metrics, 'Jumlah paragraf', String(essay.paragraph_count ?? essay.paragraph_words.length));
    row(metrics, 'Kata per paragraf', essay.paragraph_words.join(' / ') || 'Belum ada');
    target.append(metrics);
    if (essay.prompt_checklist?.length) {
      const list = element('ul');
      list.lang = 'en';
      for (const part of essay.prompt_checklist) {
        const item = element('li', `${part.label} — ${part.cue ? 'Cue found; coverage not evaluated' : 'No cue detected; coverage not evaluated'}`);
        if (part.cue) item.append(element('blockquote', part.cue.quote));
        list.append(item);
      }
      const checklist = element('details');
      checklist.append(element('summary', 'Checklist permintaan soal'), list);
      target.append(checklist);
    }
    if (essay.long_sentence_threshold) {
      const surface = element('details');
      const indicators = element('dl');
      row(indicators, `Kalimat > ${essay.long_sentence_threshold} kata (perkiraan batas kalimat)`, String(essay.overlong_count));
      if (essay.longest_sentence) row(indicators, `Contoh · ${essay.longest_sentence.words} kata`, essay.longest_sentence.quote, 'en');
      row(indicators, 'Kemunculan kata berulang (≥4 kali; bukan kesalahan)', essay.repetition.map(r => `${r.term}: ${r.count}×`).join(' · ') || 'Tidak terdeteksi', 'en');
      surface.append(element('summary', 'Panjang kalimat dan pengulangan'), indicators);
      target.append(surface);
    }
    if (essay.data_claims) {
      const table = element('dl');
      const claims = essay.data_claims;
      row(table, 'Klaim tabel yang cocok dengan pola', claims.matched ? `${claims.matched} diperiksa · ${claims.correct} tepat · ${claims.mismatched} tidak cocok` : 'Tidak ada yang dapat diperiksa.');
      row(table, 'Penanda overview (kualitas tidak dinilai)', essay.overview_cue?.quote || 'Tidak terdeteksi; bukan bukti overview hilang.', essay.overview_cue ? 'en' : 'id');
      target.append(table);
    }
    if (essay.data_issue && !feedback.issue) {
      target.append(element('h3', 'Periksa angka pada kutipan ini', 'feedback-label'), element('blockquote', essay.data_issue.quote),
        element('p', essay.data_issue.reason), element('h3', 'Kalimat dengan angka yang benar', 'feedback-label'),
        element('p', essay.data_issue.correction, 'preserve'));
    }
    if (feedback.manual_criterion) target.append(element('p', `Catatan manual: ${feedback.manual_criterion} · bukan band.`, 'small muted'));
    const criteria = element('details');
    const guide = element('dl');
    for (const item of essay.criteria) row(guide, item.label, item.guide, 'en', 'en');
    criteria.append(element('summary', 'Empat kriteria · belum dinilai'), guide);
    const reference = element('a', 'Deskriptor Writing resmi IELTS ↗');
    reference.href = 'https://cdn.ielts.org/Guides/ielts-writing-band-descriptors.pdf';
    reference.target = '_blank';
    reference.rel = 'noopener noreferrer';
    criteria.append(reference);
    target.append(criteria);
    if (essay.not_evaluated) {
      const limits = element('p', essay.not_evaluated.join(' · '), 'small muted');
      limits.lang = 'en';
      target.append(element('h3', 'Tidak dinilai / Not evaluated', 'feedback-label'), limits);
    }
  }
  if (feedback.essay || (!feedback.reading && !feedback.corrected_version && !feedback.fix && feedback.status !== 'Correct')) {
    target.append(element('p', feedback.essay ? 'Versi esai yang benar tidak tersedia dari pemeriksaan lokal ini.' :
      'Tidak ada versi koreksi yang dapat diverifikasi dari jawaban ini.', 'small muted'));
  }
  const scope = element('p', feedback.limitation || (feedback.reading ? 'This short set does not assess a full Reading test or IELTS band.' :
    feedback.essay ? 'No IELTS criterion band or full essay quality assessment.' : 'Overall Writing quality and IELTS band were not assessed.'), 'small muted');
  scope.lang = 'en';
  target.append(scope);
}

function evidenceText(review) {
  if (!review.evidence.length) return 'Tidak ada bukti aturan yang ditambahkan.';
  if (review.evidence.some(e => e.outcome === 'Transfer pass')) return 'G-01 · Jawaban asli pada prompt baru, tanpa bantuan (deklarasi Anda): lolos cek transfer ini. Bukan penguasaan.';
  if (review.evidence.some(e => e.outcome === 'Transfer miss')) return 'G-01 · Jawaban asli pada prompt baru belum lolos. Perbaikan yang ditambahkan bukan transfer.';
  return review.repair_checked ? 'G-01 · Observasi dan perbaikan terverifikasi pada prompt yang sama. Bukan transfer.' : 'G-01 · Observasi pada jawaban asli. Bukan transfer.';
}

function row(target, name, text, lang, labelLang) {
  const label = element('dt', name);
  const value = element('dd', text, 'preserve');
  if (labelLang) label.lang = labelLang;
  if (lang) value.lang = lang;
  target.append(label, value);
}

function draftFields() {
  const reading = state.active?.reading_input;
  const answer = reading ? JSON.stringify(Object.fromEntries(reading.items.map(item => [item.id, $('reading-q-' + item.id).value]))) : $('answer').value;
  return {answer, seconds: $('seconds').value, independent: $('independent').checked};
}

function readingButton(label, activate, cls = 'secondary') {
  const button = element('button', label, cls);
  button.type = 'button';
  button.onclick = activate;
  return button;
}

function readingJump(item, panel, align = item) {
  item.focus({preventScroll: true});
  const content = align.getBoundingClientRect();
  const viewport = panel.getBoundingClientRect();
  if (content.top < viewport.top + 12 || content.bottom > viewport.bottom - 12) {
    panel.scrollTop += content.top - viewport.top - 16;
  }
  if (panel.getBoundingClientRect().bottom > innerHeight || panel.getBoundingClientRect().top < 0) {
    panel.scrollIntoView({block: 'nearest'});
  }
}

function readingDesk(passage, rightTitle) {
  const root = element('div', undefined, 'reading-desk');
  const toolbar = element('div', undefined, 'reading-toolbar');
  const tabs = element('div', undefined, 'reading-switch');
  const numbers = element('div', undefined, 'reading-numbers');
  numbers.setAttribute('role', 'group');
  numbers.setAttribute('aria-label', 'Pilih nomor soal');
  const panels = element('div', undefined, 'reading-panels');
  const left = element('section', undefined, 'reading-panel reading-passage-panel');
  const work = element('section', undefined, 'reading-panel reading-work-panel');
  const paragraphs = new Map();
  left.tabIndex = work.tabIndex = 0;
  left.setAttribute('aria-label', 'Teks bacaan');
  work.setAttribute('aria-label', rightTitle);
  left.lang = 'en';
  left.append(element('h2', passage?.title || 'Passage unavailable'));
  work.append(element('h2', rightTitle));
  for (const [label, text] of passage?.paragraphs || []) {
    const p = element('p', undefined, 'reading-paragraph');
    const body = element('span', text);
    p.tabIndex = -1;
    p.append(element('strong', `${label} `), body);
    paragraphs.set(label, {p, body, text});
    left.append(p);
  }
  const read = readingButton('Bacaan', () => select('passage'));
  const answer = readingButton(rightTitle === 'Soal dan jawaban' ? 'Soal' : 'Pembahasan', () => select('work'));
  const mobile = matchMedia('(max-width: 760px)');
  function select(view) {
    root.dataset.pane = view;
    read.setAttribute('aria-pressed', String(view === 'passage'));
    answer.setAttribute('aria-pressed', String(view === 'work'));
  }
  let marked;
  function clearMark() {
    if (!marked) return;
    marked.body.textContent = marked.text;
    marked = undefined;
  }
  function mark(label, excerpt) {
    const target = paragraphs.get(label);
    if (!target || !excerpt) return;
    const start = target.text.indexOf(excerpt);
    if (start < 0) return;
    clearMark();
    const end = start + excerpt.length;
    const highlight = element('mark', excerpt);
    target.body.replaceChildren(target.text.slice(0, start), highlight, target.text.slice(end));
    marked = target;
    select('passage');
    readingJump(target.p, left, highlight);
  }
  select(mobile.matches && rightTitle === 'Soal dan jawaban' ? 'passage' : 'work');
  tabs.append(read, answer);
  toolbar.append(tabs, numbers);
  panels.append(left, work);
  root.append(toolbar, panels);
  return {root, work, left, numbers, paragraphs, select, mark, clearMark};
}

function readingForm(reading, draft) {
  const host = $('reading-workspace');
  host.hidden = !reading;
  $('attempt-view').classList.toggle('reading-active', !!reading);
  $('writing-input').hidden = $('answer').disabled = !!reading;
  (reading ? $('reading-timer') : $('writing-timer')).append($('session-timer'));
  host.replaceChildren();
  if (!reading) return;
  const desk = readingDesk(reading, 'Soal dan jawaban');
  desk.left.id = 'reading-passage';
  const questions = element('div');
  questions.id = 'reading-input';
  const count = element('p', undefined, 'reading-count small muted');
  count.setAttribute('role', 'status');
  const sheet = element('details');
  const sheetList = element('div', undefined, 'reading-sheet');
  sheet.append(element('summary', 'Cek lembar jawaban sebelum kirim'), sheetList);
  desk.work.append(sheet, questions);
  desk.numbers.after(count);
  host.append(desk.root);
  const flagKey = 'ielts-reading-flags:' + state.active.id;
  let flags = new Set();
  try { flags = new Set(JSON.parse(sessionStorage.getItem(flagKey) || '[]')); } catch { /* tab storage is optional */ }
  let saved;
  try { saved = JSON.parse(draft || '{}'); } catch { saved = {}; }
  const fields = [];
  for (const item of reading.items) {
    const id = 'reading-q-' + item.id;
    const group = element('div', undefined, 'question');
    group.lang = 'en';
    const label = element('label');
    label.htmlFor = id;
    label.append(element('span', `${item.id} · ${item.kind}`), document.createTextNode(item.prompt));
    const input = element(item.choices.length ? 'select' : 'input');
    input.id = id;
    if (item.choices.length) {
      input.add(new Option('—', ''));
      for (const choice of item.choices) input.add(new Option(choice, choice));
    } else {
      input.maxLength = 180;
      input.autocomplete = 'off';
      input.spellcheck = false;
      const hint = element('p', `No more than ${item.limit} ${item.limit === 1 ? 'word' : 'words'} from the passage.`, 'small muted');
      hint.id = id + '-hint';
      input.setAttribute('aria-describedby', hint.id);
      group.append(hint);
    }
    input.value = saved?.[item.id] || '';
    group.prepend(label);
    group.append(input);
    const jumpTo = () => {
      desk.select('work');
      readingJump(input, desk.work);
    };
    const jump = readingButton(item.id, jumpTo);
    const overview = readingButton('', jumpTo, 'plain');
    const flag = readingButton('Tandai untuk dicek', () => {
      if (flags.has(item.id)) flags.delete(item.id);
      else flags.add(item.id);
      try { sessionStorage.setItem(flagKey, JSON.stringify([...flags])); } catch { /* flags stay in memory */ }
      update();
    }, 'plain reading-flag');
    flag.lang = 'id';
    group.append(flag);
    input.addEventListener('input', () => update());
    desk.numbers.append(jump);
    sheetList.append(overview);
    questions.append(group);
    fields.push({item, input, jump, overview, flag});
  }
  function update() {
    let filled = 0;
    let marked = 0;
    for (const {item, input, jump, overview, flag} of fields) {
      const answer = input.value.trim();
      const flagged = flags.has(item.id);
      filled += Number(Boolean(answer));
      marked += Number(flagged);
      const label = `Soal ${item.id}: ${answer ? 'terisi' : 'kosong'}${flagged ? ', ditandai' : ''}`;
      jump.textContent = item.id + (flagged ? ' ⚑' : answer ? ' ✓' : '');
      jump.setAttribute('aria-label', label);
      jump.dataset.filled = String(Boolean(answer));
      overview.textContent = `${item.id}. ${answer || 'Kosong'}${flagged ? ' · ditandai' : ''}`;
      flag.textContent = flagged ? 'Ditandai · hapus tanda' : 'Tandai untuk dicek';
      flag.setAttribute('aria-pressed', String(flagged));
    }
    count.textContent = `${filled}/${fields.length} terisi · ${fields.length - filled} kosong · ${marked} ditandai`;
  }
  update();
}

function essayTable(target, input) {
  target.replaceChildren();
  target.hidden = !input?.data.length;
  if (!input?.data.length) return;
  const table = element('table', undefined, 'essay-table');
  const header = element('tr');
  for (const text of ['District', '2021', '2024']) {
    const th = element('th', text);
    th.scope = 'col';
    header.append(th);
  }
  const head = element('thead');
  head.append(header);
  const body = element('tbody');
  for (const [label, start, end] of input.data) {
    const tr = element('tr');
    const th = element('th', label);
    th.scope = 'row';
    tr.append(th, element('td', String(start)), element('td', String(end)));
    body.append(tr);
  }
  table.append(element('caption', 'Annual library loans per 100 households'), head, body);
  target.append(table);
}

function cache(action, record, fields) {
  const key = 'ielts-draft:' + record.id;
  try {
    if (action === 'read') {
      const data = JSON.parse(sessionStorage.getItem(key));
      const myUnacknowledgedWrite = data?.flight && data.flight === record.draft_receipt && data.rev + 1 === record.rev;
      return data?.rev === record.rev || myUnacknowledgedWrite ? data.fields : null;
    }
    if (action === 'remove') sessionStorage.removeItem(key);
    if (action === 'save') sessionStorage.setItem(key, JSON.stringify({rev: record.rev, fields, flight: draftFlight}));
    return true;
  } catch { return null; }
}

function clearDraftTimers() {
  clearTimeout(draftDebounce);
  clearTimeout(draftDeadline);
  draftDeadline = undefined;
}

function scheduleDraft() {
  if (draftConflict || !draftDirty) return;
  clearTimeout(draftDebounce);
  draftDebounce = setTimeout(flushDraft, 650);
  draftDeadline ??= setTimeout(flushDraft, 1800); // continuous typing must not defer persistence indefinitely
}

function flushDraft() {
  clearDraftTimers();
  const active = state?.active;
  if (!draftDirty || draftConflict || busy || draftWrite || active?.state !== 'draft') return;
  draftDirty = false;
  const shown = draftFields();
  const measured = timerSeconds();
  const fields = {...shown};
  if (fields.seconds === '' && measured > 0 && measured <= 36000) fields.seconds = String(measured);
  const label = $('draft-status');
  label.textContent = 'Menyimpan draf…';
  let acknowledged = false;
  draftFlight = crypto.randomUUID();
  cache('save', active, shown);
  draftWrite = request('draft', {id: active.id, rev: active.rev, receipt: draftFlight, ...fields}, true).then(result => {
    if (result.active?.id !== active.id || result.active.state !== 'draft') throw new Error('Draf tidak lagi terbuka.');
    // The DOM may already contain later keystrokes. Only advance the acknowledged revision, never replace the input.
    state.active = result.active;
    draftFlight = undefined;
    cache('save', result.active, draftDirty ? draftFields() : {...shown, seconds: fields.seconds});
    acknowledged = true;
    label.textContent = draftDirty ? 'Ada perubahan baru yang belum tersimpan.' : 'Draf tersimpan di database lokal.';
  }).catch(error => {
    draftDirty = true;
    draftConflict = error.status === 409 || error.status === 403;
    label.textContent = draftConflict ? `${error.message} Salin teks yang belum tersimpan sebelum memuat ulang.` :
      'Penyimpanan draf belum terverifikasi. Coba Simpan draf.';
  }).finally(() => {
    draftFlight = undefined;
    draftWrite = undefined;
    if (acknowledged && draftDirty && !busy) flushDraft();
  });
}

function timerSeconds() {
  return timer && timer.start !== null ? Math.floor((performance.now() - timer.start) / 1000) : 0;
}

function paintTimer() {
  if (!timer || state?.active?.state !== 'draft') return;
  const elapsed = timer.start === null ? timer.last : timerSeconds();
  const clock = [Math.floor(elapsed / 60), elapsed % 60].map(n => String(n).padStart(2, '0')).join(':');
  if ($('timer-display').textContent !== clock) $('timer-display').textContent = clock;
  const label = timer.start === null ? 'Mulai timer' : 'Catat waktu';
  if ($('timer-toggle').textContent !== label) $('timer-toggle').textContent = label;
  $('seconds').required = timer.start === null;
}

function render(confirmedId = null) {
  const {coach, active, demo, history, rule, preferences} = state;
  applyTheme();
  for (const key of ['theme', 'focus', 'target', 'minutes']) $(key).value = preferences[key];
  $('focus').disabled = Boolean(active);
  $('loading').hidden = true;
  $('demo').hidden = !demo;
  if (demo) $('demo-date').textContent = 'Tanggal simulasi: ' + dateText(coach.date);
  $('study-date').textContent = dateText(coach.date);
  $('phase').textContent = phaseLabels[coach.phase] || 'Tidak diketahui';
  const complete = coach.status === 'complete';
  $('coach-focus').textContent = preferences.focus === 'Guided' ? 'Tutor · Satu tugas per hari' : preferences.focus === 'Auto' ? 'Latihan bebas' : preferences.focus;
  $('task-title').textContent = coach.task ? coach.title : complete ? 'Latihan hari ini selesai.' : 'Tidak ada tugas baru.';
  $('task-title').lang = coach.task ? 'en' : 'id';
  $('why').textContent = (coach.task ? 'Mengapa tugas ini: ' : '') + coach.reason;
  $('finish-criteria').hidden = !coach.finish;
  $('finish-criteria').textContent = coach.finish ? `Selesai ketika: ${coach.finish}` : '';
  nextSession($('coach-next-session'), coach.next_session);
  const finished = $('guided-finish');
  finished.hidden = !complete;
  finished.replaceChildren();
  if (complete) {
    const next = element('div');
    nextSession(next, coach.next_session);
    finished.append(element('h2', 'Latihan hari ini selesai.'), next);
  }
  $('task-code').hidden = $('task-length').hidden = !coach.task;
  $('task-code').textContent = coach.task || '';
  $('task-length').textContent = coach.task ? `${coach.skill} · ${coach.minutes} menit` : '';
  // The source prompt refers to chat; the local app is the submission surface.
  const prompt = (coach.prompt || '').replace('Send three sentences and elapsed time in chat. ', '');
  $('prompt-home').textContent = prompt;
  $('prompt-attempt').textContent = (active?.prompt || '').replace('Send three sentences and elapsed time in chat. ', '');
  $('prompt-home').hidden = !prompt;
  $('start').hidden = !coach.task && !active;
  $('start').replaceChildren(document.createTextNode(active ? ({draft: 'Lanjutkan draf ', pending: 'Buka evaluasi tertunda ', reviewed: 'Lanjutkan tinjauan '}[active.state]) : `Mulai ${coach.task || ''} `), element('span', '→'));
  $('start').lastChild.setAttribute('aria-hidden', 'true');
  if (active?.state === 'draft') {
    const saved = cache('read', active) || active;
    if (timer?.id !== active.id) timer = {id: active.id, start: null, last: 0};
    paintTimer();
    $('attempt-title').textContent = active.reading_input ? 'Baca dan jawab.' : 'Tulis jawabanmu.';
    $('attempt-meta').textContent = `${active.task} · ${active.skill} · Target ${active.minutes} menit`;
    $('answer').value = saved.answer;
    readingForm(active.reading_input, saved.answer);
    essayTable($('essay-data'), active.essay_input);
    $('answer-hint').textContent = active.keyed_drill ? 'Ketik satu huruf: A, B, atau C.' : active.essay_input ? `Tulis ${active.essay_input.minimum} kata atau lebih dalam bahasa Inggris. Pisahkan paragraf dengan satu baris kosong.` :
      'Tulis satu kalimat per baris dalam bahasa Inggris, dengan titik di akhir. Cara ini membantu pemeriksaan lokal yang terbatas.';
    $('seconds').value = saved.seconds ?? '';
    $('transfer-input').hidden = active.stage !== 'Transfer';
    $('independent').checked = active.stage === 'Transfer' && Boolean(saved.independent);
  }
  if (active?.state === 'pending') {
    const reason = {queued: 'Evaluasi tertunda.', unavailable: 'Evaluasi tidak tersedia (evaluation unavailable): hasil ditolak oleh validator.',
      timeout: 'Evaluasi tidak tersedia (evaluation unavailable): waktu evaluasi habis.',
      failure: 'Evaluasi tidak tersedia (evaluation unavailable): pemeriksaan gagal.',
      quota: 'Evaluasi tertunda: kuota habis. Pemeriksaan ini dihentikan; tidak ada percobaan ulang otomatis.',
      rate_limit: 'Evaluasi tertunda: batas laju tercapai. Pemeriksaan ini dihentikan; tidak ada percobaan ulang otomatis.',
      billing: 'Evaluasi tertunda: masalah penagihan. Pemeriksaan ini dihentikan; tidak ada percobaan ulang otomatis.',
      route_disabled: 'Evaluasi tertunda: jalur semula tidak aktif. Jawaban tidak dialihkan ke pemeriksa lain.'};
    $('pending-reason').textContent = reason[active.evaluation.reason] || reason.queued;
    $('retry-evaluation').disabled = busy || retryBlocked();
    $('pending-meta').textContent = `${active.task} · ${active.skill} · ${active.seconds} detik · belum dinilai`;
    $('pending-answer').textContent = active.answer;
  }
  if (active?.state === 'reviewed') {
    const review = active.review;
    const reading = review.feedback.reading;
    $('original-block').hidden = !!reading;
    $('original').textContent = active.answer;
    $('result-meta').textContent = `${active.task} · ${active.skill} · ${active.seconds} detik · bukan skor IELTS`;
    $('review-view').classList.toggle('reading-active', !!reading);
    feedbackInto($('feedback'), review.feedback, active.answer, active.reading_passage);
    $('repair').value = review.repair;
    $('repair-input').hidden = !!reading || (review.feedback.status === 'Correct' && !review.repair);
    $('repair-label').textContent = active.essay_input ? 'Revisi esai lengkap (opsional)' : 'Perbaikan pada prompt yang sama (opsional)';
    $('repair-hint').textContent = active.keyed_drill ? 'Coba lagi dengan satu huruf. Ini latihan pada prompt yang sama, bukan transfer.' : active.essay_input ? 'Simpan versi revisi terpisah dan bandingkan struktur. Revisi bukan transfer atau kenaikan band.' :
      'Tulis ulang hanya kalimat yang dikoreksi. Perbaikan bukan bukti transfer.';
    $('repair').rows = active.essay_input ? 7 : 2;
    $('accept-fix').hidden = !review.feedback.fix || !!active.essay_input || review.repair === review.feedback.fix;
    $('try-repair').hidden = !review.feedback.fix || !!review.repair;
    $('new-prompt').hidden = !review.next_task;
    $('review-seconds').value = active.seconds;
    $('quote').value = review.manual_quote;
    $('note').value = review.manual_note;
    $('manual').open = Boolean(review.manual_note);
    $('manual').hidden = !!reading;
    $('essay-criterion').hidden = !active.essay_input;
    $('criterion').replaceChildren(new Option('Pilih kriteria', ''));
    for (const item of review.assessment?.essay?.criteria || []) $('criterion').add(new Option(item.label, item.id));
    $('criterion').value = review.manual_criterion || '';
    $('changes').replaceChildren();
    row($('changes'), 'Practice', `${active.task} · ${active.skill} · ${active.seconds} detik. Jawaban asli dipertahankan.`);
    row($('changes'), 'Feedback', reading ? `${reading.correct}/${reading.total} benar · latihan, bukan band.`
      : `${review.feedback.status} · ${review.feedback.source} · Tanpa band.`);
    if (review.essay_revision) row($('changes'), 'Perbandingan revisi', revisionText(review));
    else if (review.repair) row($('changes'), 'Perbaikan', review.repair + (review.repair_checked ? '' : ' · Belum diverifikasi'));
    if (!reading && !active.essay_input) row($('changes'), 'Evidence', evidenceText(review));
    if (review.evidence.length) row($('changes'), 'Errors', 'G-01 dihitung ulang dari bukti lokal. Tidak membuat aturan baru.');
    row($('changes'), 'Langkah berikutnya setelah konfirmasi', review.next);
    dirtyReview();
  }
  $('next-coach').hidden = !history.length || (!coach.task && !complete) || Boolean(active);
  $('next-coach').textContent = complete ? 'Kembali ke Coach' : 'Lihat tugas lanjutan';
  renderHistory(confirmedId);
  $('rule').replaceChildren(element('p', practiceStatus[rule.status] || rule.status), element('p', `Transfer terkonfirmasi: ${rule.passes}`));
  if (rule.due) $('rule').append(element('p', `Tinjau lagi: ${dateText(rule.due)}`, 'small'));
  renderProgress();
}

function nextSession(target, planned) {
  target.hidden = !planned;
  target.replaceChildren();
  if (!planned) return;
  const text = element('p', `${planned.task} · ${planned.title} · ${planned.minutes} menit`);
  target.append(element('h3', `Rencana sesi berikutnya · ${dateText(planned.date)}`), text,
    element('p', planned.reason, 'small muted'));
}

function applyTheme() {
  const theme = state?.preferences.theme || 'dark';
  document.documentElement.dataset.theme = theme === 'system' ? (darkSystem.matches ? 'dark' : 'light') : theme;
}

function renderHistory(confirmedId = null) {
  if (!state) return;
  const query = $('history-search').value.trim().toLowerCase();
  const skill = $('history-skill').value;
  const history = state.history.filter(r => (!skill || skill === r.skill) &&
    [r.task, r.study_date, r.answer, r.skill].join(' ').toLowerCase().includes(query));
  $('history').replaceChildren();
  if (!history.length && state.history.length) $('history').append(element('p', 'Tidak ada riwayat yang cocok dengan filter.'));
  if (!state.history.length) $('history').append(element('p', 'Belum ada percobaan yang dikonfirmasi.'));
  for (const record of history) {
    const details = element('details', undefined, 'record-block');
    details.open = record.id === confirmedId;
    const content = element('div');
    feedbackInto(content, record.review.feedback, record.answer, record.reading_passage);
    details.append(element('summary', `${record.task} · ${dateText(record.study_date)} · ${record.seconds} detik`), content);
    if (record.essay_input) {
      const task = element('details');
      const tableRegion = element('div');
      tableRegion.lang = 'en';
      essayTable(tableRegion, record.essay_input);
      task.append(element('summary', 'Prompt Writing asli'), element('p', record.prompt), tableRegion);
      details.append(task);
    }
    if (!record.review.feedback.reading) details.append(element('h3', 'Jawaban asli'), element('p', record.answer, 'preserve'));
    if (record.review.repair) details.append(element('h3', 'Perbaikan pada prompt yang sama'), element('p', record.review.repair, 'preserve'));
    if (record.review.essay_revision) details.append(element('p', revisionText(record.review), 'small muted'));
    if (!record.review.feedback.reading && !record.essay_input) details.append(element('p', evidenceText(record.review)));
    details.append(element('p', record.review.next, 'small muted'));
    $('history').append(details);
  }
}

function revisionText(review) {
  const before = review.assessment.essay;
  const after = review.essay_revision;
  return `Kata: ${before.words} → ${after.words}. Paragraf: ${before.paragraph_words.length} → ${after.paragraph_words.length}. Bukan penilaian kualitas atau transfer.`;
}

function duration(seconds) {
  return `${Math.floor(seconds / 60)} menit ${seconds % 60} detik`;
}

function renderProgress() {
  const {progress, rule, coach, preferences} = state;
  const skills = $('progress-skills');
  const today = $('progress-today');
  skills.replaceChildren();
  today.replaceChildren();
  for (const [skill, data] of Object.entries(progress.skills)) {
    row(skills, skill, data.attempts ? `${data.attempts} percobaan · ${duration(data.seconds)} · Band belum terukur` : 'Belum ada bukti terkonfirmasi');
  }
  const sample = progress.latest_reading;
  if (sample) row(skills, 'Reading · hasil set terakhir', `${sample.task} · ${sample.correct}/${sample.total} benar · ${dateText(sample.date)}. Bukan tren atau band.`);
  if (progress.reading_errors.length) row(skills, 'Tipe soal Reading yang meleset', progress.reading_errors.map(r => `${r.kind} (${r.sets} set)`).join(' · '));
  row(today, 'Tugas yang disarankan', coach.task ? `${coach.task} · ${coach.reason}` : coach.reason);
  row(today, 'Tinjauan G-01', rule.due ? `${dateText(rule.due)}${rule.due <= coach.date ? ' · Sudah jatuh tempo' : ''}` : 'Belum ada tinjauan terjadwal');
  row(today, 'Waktu hari ini', `${duration(progress.today_seconds)} · Target ${preferences.minutes} menit`);
  row(today, 'Hari dengan latihan terkonfirmasi', String(progress.study_days));
  row(today, 'Target band pribadi', `${preferences.target} · target, bukan estimasi`);
}

function dirtyReview() {
  const active = state?.active;
  if (active?.state !== 'reviewed') return;
  const dirty = $('review-seconds').value !== String(active.seconds) ||
    $('repair').value !== active.review.repair || $('quote').value !== active.review.manual_quote || $('note').value !== active.review.manual_note ||
    ($('quote').value !== '' && $('criterion').value !== (active.review.manual_criterion || ''));
  $('confirm').disabled = $('new-prompt').disabled = busy || dirty;
  $('review-status').textContent = dirty ? 'Ada perubahan. Perbarui proposal sebelum konfirmasi.' : 'Konfirmasi menyimpan ke perangkat ini saja.';
}

function alertMessage(message) {
  $('alert').textContent = message;
  $('alert').hidden = !message;
}

async function request(path, payload, keepalive = false) {
  const response = await fetch('/api/' + path, payload === undefined ? {} : {
    method: 'POST', keepalive, signal: AbortSignal.timeout(8000),
    headers: {'Content-Type': 'application/json', 'X-Studio-Token': state.token}, body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error || 'Permintaan gagal.'), {status: response.status});
  return result;
}

async function change(action, extra, next) {
  if (busy) return;
  busy = true;
  const form = action === 'draft' || action === 'submit' ? $('attempt-form') : action === 'edit' ? $('edit-form') : null;
  if (form) form.inert = true;
  dirtyReview();
  alertMessage('');
  if (action === 'submit') $('draft-status').textContent = 'Mengirim jawaban…';
  if (action === 'retry') $('retry-evaluation').disabled = $('skip-pending').disabled = true;
  let peek;
  let awaiting = false;
  try {
    clearDraftTimers();
    await draftWrite;
    const original = state.active;
    awaiting = true;
    if (action === 'submit' || action === 'retry') {
      peek = setTimeout(async () => {
        try {
          const snapshot = await request('state');
          if (awaiting && snapshot.active?.id === original.id && snapshot.active.state === 'pending') {
            state = snapshot;
            render();
            if (snapshot.active.evaluation.reason === 'queued' || action === 'retry') {
              $('pending-reason').textContent = 'Jawaban tersimpan; pemeriksaan sedang berjalan.';
            }
            $('retry-evaluation').disabled = $('skip-pending').disabled = true;
            show('pending');
          }
        } catch { /* The bounded command handles disconnection; this is a status read only. */ }
      }, 160);
    }
    const result = await request(action, action === 'preferences' ? extra : {...(original ? {id: original.id, rev: original.rev} : {}), ...extra});
    awaiting = false;
    state = action === 'draft' ? {...state, active: result.active} : result;
    if (original && ['draft', 'skip', 'submit'].includes(action)) {
      if (action === 'draft') cache('save', state.active, extra);
      else cache('remove', original);
      draftDirty = draftConflict = false;
    }
    if (original?.reading_input && ['skip', 'submit'].includes(action)) {
      try { sessionStorage.removeItem('ielts-reading-flags:' + original.id); } catch { /* optional */ }
    }
    const confirmedId = action === 'confirm' && next === 'history' ? original.id : null;
    if (confirmedId) {
      $('history-search').value = '';
      $('history-skill').value = '';
    }
    render(confirmedId);
    if (action === 'preferences') $('settings-status').textContent = 'Pengaturan tersimpan.';
    if (action === 'draft') $('draft-status').textContent = 'Draf tersimpan di database lokal.';
    if (action === 'edit') {
      $('review-status').textContent = 'Proposal diperbarui. Konfirmasi menyimpan ke perangkat ini saja.';
      $('progress').textContent = 'Proposal diperbarui.';
    }
    if (action === 'confirm') $('progress').textContent = 'Catatan sudah dikonfirmasi di perangkat ini.';
    if (action === 'skip') {
      $('draft-status').textContent = 'Draf disimpan otomatis saat mengetik. Tunggu status tersimpan sebelum menutup tab.';
      $('progress').textContent = 'Dilewati. Tidak ada catatan yang dikonfirmasi.';
    }
    if (next) show(next === 'flow' ? flowView() : next);
  } catch (error) {
    alertMessage(error.name === 'TypeError' ? 'Studio lokal tidak tersambung. Buka kembali server dan muat ulang.' : error.message);
    if (action === 'submit') $('draft-status').textContent = 'Status kirim belum terverifikasi. Muat ulang untuk memeriksa draf atau evaluasi tertunda.';
    if (state.active?.state === 'pending' && (action === 'submit' || action === 'retry')) render();
  } finally {
    awaiting = false;
    clearTimeout(peek);
    busy = false;
    if (state.active?.state === 'draft' && (action === 'preferences' || action === 'start')) scheduleDraft();
    $('retry-evaluation').disabled = retryBlocked();
    $('skip-pending').disabled = false;
    if (form) form.inert = false;
    // Re-enable confirmation without overwriting a successful edit announcement.
    if (state.active?.state === 'reviewed') {
      const status = $('review-status').textContent;
      dirtyReview();
      if (status.startsWith('Proposal diperbarui')) $('review-status').textContent = status;
    }
  }
}

for (const part of navigation) $('nav-' + part).onclick = () => state && show(part);
for (let n = 2; n <= 18; n++) {
  const target = (n / 2).toFixed(1);
  $('target').add(new Option(target, target));
}
darkSystem.addEventListener('change', applyTheme);
$('history-search').addEventListener('input', renderHistory);
$('history-skill').addEventListener('change', renderHistory);
$('coach-settings').onclick = () => show('settings');
$('progress-coach').onclick = () => show('coach');
$('preferences').onsubmit = (event) => {
  event.preventDefault();
  $('settings-status').textContent = '';
  change('preferences', Object.fromEntries(['theme', 'focus', 'target', 'minutes'].map(key => [key, $(key).value])));
};
$('next-coach').onclick = () => show('coach');
$('start').onclick = () => state.active ? show(flowView()) : change('start', {}, 'flow');
$('attempt-form').addEventListener('input', () => {
  if (state.active?.state !== 'draft') return;
  cache('save', state.active, draftFields());
  draftDirty = true;
  if (!draftConflict) $('draft-status').textContent = 'Perubahan belum tersimpan.';
  scheduleDraft();
});
$('attempt-form').addEventListener('focusout', flushDraft);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flushDraft(); });
window.addEventListener('pagehide', flushDraft);
$('timer-toggle').onclick = () => {
  if (timer.start === null) timer.start = performance.now();
  else {
    const measured = timerSeconds();
    if (measured < 1 || measured > 36000) {
      $('draft-status').textContent = 'Durasi di luar batas 1–36000 detik; masukkan waktu aktual yang valid.';
      if (measured < 1) return;
    } else {
      $('seconds').value = String(measured);
      $('seconds').dispatchEvent(new Event('input', {bubbles: true}));
    }
    timer.last = measured;
    timer.start = null;
  }
  paintTimer();
};
setInterval(paintTimer, 250);
$('attempt-form').addEventListener('keydown', (event) => {
  if (event.ctrlKey && event.key === 'Enter' && !event.repeat) {
    event.preventDefault();
    $('attempt-form').requestSubmit();
  }
});
$('attempt-form').onsubmit = (event) => {
  event.preventDefault();
  const fields = draftFields();
  if (fields.seconds === '') {
    const measured = timerSeconds();
    if (measured > 0 && measured <= 36000) {
      fields.seconds = $('seconds').value = String(measured);
      cache('save', state.active, fields);
    }
  }
  change('submit', fields, 'flow');
};
$('save-draft').onclick = () => change('draft', draftFields());
$('edit-form').addEventListener('input', dirtyReview);
$('accept-fix').onclick = () => {
  $('repair').value = state.active.review.feedback.fix;
  $('edit-form').requestSubmit();
};
$('try-repair').onclick = () => $('repair').focus();
$('edit-form').onsubmit = (event) => {
  event.preventDefault();
  change('edit', {repair: $('repair').value, seconds: $('review-seconds').value, quote: $('quote').value, note: $('note').value, criterion: $('criterion').value});
};
$('confirm').onclick = () => change('confirm', {}, 'history');
$('new-prompt').onclick = () => change('confirm', {}, 'coach');
$('retry-evaluation').onclick = () => change('retry', {}, 'flow');
$('skip-pending').onclick = () => change('skip', {}, 'coach');
$('skip-draft').onclick = $('skip-review').onclick = () => change('skip', {}, 'coach');

request('state').then((result) => {
  state = result;
  render();
  show(flowView(), false);
  if (state.active?.state === 'draft') {
    const cached = cache('read', state.active);
    if (cached && (cached.answer !== state.active.answer || String(cached.seconds ?? '') !== String(state.active.seconds ?? ''))) {
      draftDirty = true;
      cache('save', state.active, cached);
      scheduleDraft();
    }
  }
}).catch(() => {
  $('loading').hidden = true;
  alertMessage('Studio lokal tidak tersambung. Periksa apakah server berjalan, lalu muat ulang.');
});
