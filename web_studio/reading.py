"""Original, curated Reading sets. This is keyed practice, not a calibrated mock."""
from dataclasses import dataclass
import json
import unicodedata


KINDS = {
    'mc': 'Multiple choice', 'tf': 'True / False / Not Given',
    'yn': 'Yes / No / Not Given', 'heading': 'Matching headings',
    'info': 'Matching information', 'feature': 'Matching features',
    'sentence': 'Sentence completion', 'summary': 'Summary completion', 'short': 'Short answer',
}
TIPS = {
    'mc': 'Check which option preserves the meaning of the passage, not just its vocabulary.',
    'tf': 'Separate a contradiction (False) from information the passage does not supply (Not Given).',
    'yn': 'Find the writer’s stance, not a view attributed to someone else.',
    'heading': 'Name the main point of the whole paragraph before comparing the headings.',
    'info': 'Scan for the specific detail requested, even if it is not the paragraph’s main point.',
    'feature': 'Track who did or said what before matching the description.',
    'sentence': 'Copy the words from the evidence and check both the grammar of the gap and the word limit.',
    'summary': 'Find the source section and use the surrounding words to predict what fits the gap.',
    'short': 'Copy only the words that answer the specific question; recheck the word limit.',
}
TF = ('True', 'False', 'Not Given')
YN = ('Yes', 'No', 'Not Given')
PARAS = ('A', 'B', 'C', 'D')


def normalize(value):
    return ' '.join(unicodedata.normalize('NFC', value).casefold().split())


@dataclass(frozen=True)
class Item:
    kind: str
    prompt: str
    key: str
    paragraph: str
    excerpt: str
    explanation: str
    choices: tuple[str, ...] = ()
    limit: int = 0
    heading_contrasts: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ReadingSet:
    title: str
    paragraphs: tuple[str, ...]
    items: tuple[Item, ...]

    def __post_init__(self):
        for item in self.items:
            if item.kind not in KINDS or item.paragraph not in PARAS or not item.excerpt or item.excerpt not in self.paragraphs[PARAS.index(item.paragraph)]:
                raise ValueError('Invalid Reading evidence reference.')
            if item.choices and (item.limit or item.key not in item.choices or len(set(item.choices)) != len(item.choices)):
                raise ValueError('Invalid Reading choice key.')
            if not item.choices and (not item.limit or len(item.key.split()) > item.limit or normalize(item.key) not in normalize(item.excerpt)):
                raise ValueError('Invalid Reading completion key.')
            if item.heading_contrasts:
                contrasts = dict(item.heading_contrasts)
                if (item.kind != 'heading' or len(contrasts) != len(item.heading_contrasts)
                        or set(contrasts) != set(item.choices) - {item.key}
                        or any(not reason.strip() for reason in contrasts.values())):
                    raise ValueError('Missing or invalid Matching Headings rationale.')

    def public(self):
        return {'title': self.title, 'paragraphs': list(zip(PARAS, self.paragraphs)), 'items': [
            {'id': str(i), 'kind': KINDS[item.kind], 'prompt': item.prompt, 'choices': item.choices, 'limit': item.limit}
            for i, item in enumerate(self.items, 1)
        ]}

    def validate(self, raw, *, draft):
        def unique(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError('ID jawaban ganda.')
            return result

        try:
            answer = json.loads(raw, object_pairs_hook=unique) if raw else {}
        except (ValueError, RecursionError) as exc:
            raise ValueError('Format jawaban Reading tidak valid.') from exc
        public = {str(i): item for i, item in enumerate(self.items, 1)}
        if not isinstance(answer, dict) or set(answer) - public.keys():
            raise ValueError('Nomor soal Reading tidak dikenal.')
        for ident, value in answer.items():
            item = public[ident]
            if not isinstance(value, str) or len(value) > 180 or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
                raise ValueError('Setiap jawaban Reading harus berupa teks singkat satu baris.')
            if item.choices and value and value not in item.choices:
                raise ValueError('Pilihan jawaban tidak tersedia pada soal tersebut.')
        if not draft and not any(value.strip() for value in answer.values()):
            raise ValueError('Isi setidaknya satu jawaban. Yang kosong akan ditandai belum dijawab.')
        return json.dumps(answer, ensure_ascii=False, sort_keys=True)

    def assess(self, raw):
        answers = json.loads(raw)
        results = []
        misses = {}
        for i, item in enumerate(self.items, 1):
            given = answers.get(str(i), '')
            cleaned = normalize(given)
            if not cleaned:
                outcome = 'Unanswered'
            elif item.limit and len(cleaned.split()) > item.limit:
                outcome = 'Word limit exceeded'
            elif cleaned == normalize(item.key):
                outcome = 'Correct'
            else:
                outcome = 'Answer mismatch'
            if outcome not in {'Correct', 'Unanswered'}:
                misses[item.kind] = misses.get(item.kind, 0) + 1
            results.append({'id': i, 'kind': KINDS[item.kind], 'kind_id': item.kind, 'prompt': item.prompt,
                            'answer': given, 'key': item.key, 'outcome': outcome, 'paragraph': item.paragraph,
                            'excerpt': item.excerpt, 'explanation': item.explanation,
                            'context_only': item.key == 'Not Given'})
            if outcome == 'Answer mismatch' and (contrast := dict(item.heading_contrasts).get(given)):
                results[-1]['choice_explanation'] = contrast
        right = sum(row['outcome'] == 'Correct' for row in results)
        focus = max(misses, key=misses.__getitem__) if misses else ''
        return {'status': 'Reading practice checked', 'source': 'Kunci latihan lokal', 'quote': '', 'fix': '',
                'criterion_id': 'reading_key_accuracy', 'method': 'keyed_reading', 'checker_version': 1,
                'note': f'{right}/{len(results)} correct on this original set. This is not an IELTS band.',
                'takeaway': TIPS.get(focus, 'On the next unseen passage, check the same question types under comparable timing.'),
                'reading': {'correct': right, 'total': len(results), 'items': results, 'focus': focus}}


SETS = {
    'RD-01': ReadingSet('Cooling a public square', (
        'A hill town planted trees in its central square to reduce summer heat. Before planting, surveyor Lina marked the benches that faced the midday sun. Her team put sensors at both sunny and shaded seats. The sensors measured surface temperature rather than air temperature.',
        'The trial compared three shade materials for a temporary shelter. Mesh was the cheapest choice, but it tore after several windy days. Cloth was easier to replace, while timber panels needed fewer repairs. An engineer named Ravi designed the timber frame so rainwater would run into a planted bed.',
        'After two summers, the busiest seats remained those near the bus stop. The team therefore changed how it counted visitors. Instead of using a single midday observation, it recorded visits at four set times each day. The researchers did not collect any data on how long visitors stayed.',
        'In my view, public seating should offer shade and shelter without blocking access. I would retain the removable shade panels alongside the trees, at least while the young trees grow. Officials should not interpret the observations as proof that the project improved public health.'
    ), (
        Item('mc', 'What did the sensors record?', 'Surface temperature', 'A', 'The sensors measured surface temperature rather than air temperature.', 'Air temperature is explicitly excluded. Locations describe where the sensors were placed, not what they measured.', ('Air temperature', 'Surface temperature', 'Wind speed', 'Time in the shade')),
        Item('tf', 'The researchers recorded how long visitors stayed.', 'False', 'C', 'The researchers did not collect any data on how long visitors stayed.', 'The passage explicitly denies collecting this information, so the statement is contradicted.', TF),
        Item('yn', 'The writer thinks the temporary panels should be removed immediately.', 'No', 'D', 'I would retain the removable shade panels alongside the trees, at least while the young trees grow.', 'Retaining the panels while trees grow contradicts removing them immediately.', YN),
        Item('heading', 'Choose the best heading for paragraph B.', 'Comparing materials for a shelter', 'B', 'The trial compared three shade materials for a temporary shelter.', 'The paragraph compares all three materials. The planted bed is only a detail.', ('Counting visitors', 'Collecting rainwater for the town', 'Comparing materials for a shelter', 'Choosing new bus routes')),
        Item('info', 'Which paragraph gives a reason for changing the visitor-count procedure?', 'C', 'C', 'The team therefore changed how it counted visitors.', 'The preceding sentence identifies the continued popularity of seats near the bus stop; the link “therefore” introduces the change.', PARAS),
        Item('feature', 'Who identified benches exposed at midday?', 'Lina', 'A', 'surveyor Lina marked the benches that faced the midday sun.', 'Lina chose bench locations, while Ravi designed a shelter frame.', ('Lina', 'Ravi')),
        Item('sentence', 'The cheapest tested material for the shelter was ___.', 'mesh', 'B', 'Mesh was the cheapest choice', 'The sentence requires the material, not what happened to it.', limit=1),
        Item('summary', 'Complete the methods summary: The team replaced a single ___ observation with visits counted at set times.', 'midday', 'C', 'a single midday observation', 'The original count was made once around the middle of the day.', limit=1),
        Item('short', 'Near what facility were the busiest seats?', 'bus stop', 'C', 'the busiest seats remained those near the bus stop.', 'Copy the facility only. “The bus stop” exceeds the two-word limit.', limit=2),
    )),
    'RD-02': ReadingSet('Keeping historic notebooks legible', (
        'A small museum acquired field notebooks written by local cartographers. Before scanning a page, archivist Mira inspected it for detached corners. She placed sheets with loose edges on a flat support, since a moving corner could become blurred. The museum did not use a glass surface during this stage.',
        'In the first trial, overhead lighting created glare on glossy ink. Technician Joel placed a translucent screen between the lamp and the notebook. The screen reduced the glare. A second camera was available, but using it did not solve the problem. The trial therefore changed the lighting setup rather than replacing the camera.',
        'The archive stores a photograph and a typed transcription for each page. The transcript makes the collection searchable. When a place name is uncertain, the archive leaves it unresolved and records a note. The notebooks include several map sketches, but the report does not compare the accuracy of the original maps.',
        'I would publish the image alongside the transcript. A readable transcript is useful, but making it the only public record would hide uncertain spellings and layout. That does not mean every original page needs to be displayed in the museum gallery.'
    ), (
        Item('mc', 'Which change reduced glare?', 'A translucent screen', 'B', 'Joel placed a translucent screen between the lamp and the notebook. The screen reduced the glare.', 'The passage explicitly says the screen reduced glare and a second camera did not solve the problem.', ('A second camera', 'A translucent screen', 'A glass surface', 'A typed transcript')),
        Item('tf', 'Mira learned the inspection method from a previous curator.', 'Not Given', 'A', 'archivist Mira inspected it for detached corners.', 'The passage describes what Mira did but never says how she learned the method. The excerpt locates the topic, not who trained her.', TF),
        Item('yn', 'The writer thinks visitors should have to pay to view the online images.', 'Not Given', 'D', 'I would publish the image alongside the transcript.', 'The writer argues for publication but makes no claim anywhere about charging or free access. This excerpt locates the topic, not proof of a price.', YN),
        Item('heading', 'Choose the best heading for paragraph C.', 'Making pages searchable while preserving doubt', 'C', 'The transcript makes the collection searchable. When a place name is uncertain, the archive leaves it unresolved and records a note.', 'The paragraph explains a searchable record and how uncertainty is kept visible. The map sketches are a supporting detail.', ('Restoring missing maps', 'Making pages searchable while preserving doubt', 'Reducing glare during photography', 'Pricing museum exhibits')),
        Item('info', 'Which paragraph states why pages with loose edges needed support?', 'A', 'A', 'since a moving corner could become blurred.', 'The word “since” introduces the reason, namely that movement could produce blur.', PARAS),
        Item('feature', 'Who checked for detached corners before scanning?', 'Mira', 'A', 'archivist Mira inspected it for detached corners.', 'Mira inspected the pages. Joel worked on lighting, not checking edges.', ('Mira', 'Joel')),
        Item('sentence', 'Mira used a ___ for sheets with loose edges.', 'flat support', 'A', 'on a flat support', 'The noun phrase names the support surface and fits the gap after “a”.', limit=2),
        Item('summary', 'Complete the archive summary: When a place name cannot be settled, staff record a ___.', 'note', 'C', 'the archive leaves it unresolved and records a note.', 'The archive does not replace an uncertain name with a confident one; it adds a note.', limit=1),
        Item('short', 'What did the overhead lighting create on glossy ink?', 'glare', 'B', 'overhead lighting created glare on glossy ink.', 'The question asks for the effect of the lighting, not the material used to change it.', limit=1),
    )),
}
