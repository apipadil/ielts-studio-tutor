"""Offline Academic Writing workbench: observations, not examiner-equivalent scoring."""
from dataclasses import dataclass
from collections import Counter
import re

DESCRIPTORS = 'https://cdn.ielts.org/Guides/ielts-writing-band-descriptors.pdf'
WORDS = re.compile(r"[^\W_]+(?:[’'\-–][^\W_]+|[.,](?=\d)\d+)*", re.UNICODE)
DATA_CLAIM = re.compile(r'^In (2021|2024), (Northgate|Riverside|Hillview) recorded ([0-9]{1,3}) loans per 100 households\.[ \t\r]*$', re.I | re.M)
DATA_CLAIM_TAIL = re.compile(r'^(Northgate|Riverside|Hillview) recorded ([0-9]{1,3}) loans per 100 households in (2021|2024)\.[ \t\r]*$', re.I | re.M)
SENTENCE_SPLIT = re.compile(r'(?<=[.!?])[ \t\r\n]+|\n[ \t\r]*\n')
ABBREVIATION = re.compile(r'(?:\b(?:e\.g|i\.e|mr|mrs|ms|dr|vs)|\b[A-Z])\.$', re.I)
OVERLONG = 35
COMMON = set('about after also another because before could every from have into many might more most must only other people same should some such than that their them then there these they those through very were what when where which while will with would your'.split())
NOT_EVALUATED = ('Whether all prompt parts were fully addressed', 'Quality and accuracy of argument, cohesion, vocabulary, and grammar',
                 'IELTS criteria and band')


def measurements(text):
    paragraphs = [part for part in re.split(r'\n[ \t\r]*\n', text.strip()) if part.strip()]
    counts = [len(WORDS.findall(part)) for part in paragraphs]
    return {'words': sum(counts), 'paragraph_words': counts}


def _span(text, start, end):
    raw = text[start:end]
    return {'quote': raw.strip(), 'start': start + len(raw) - len(raw.lstrip()), 'end': start + len(raw.rstrip())}


def _sentences(answer):
    start = 0
    for boundary in SENTENCE_SPLIT.finditer(answer):
        if ABBREVIATION.search(answer[start:boundary.start()]) and '\n\n' not in boundary.group():
            continue
        item = _span(answer, start, boundary.start())
        if item['quote']:
            yield item
        start = boundary.end()
    tail = _span(answer, start, len(answer))
    if tail['quote']:
        yield tail


def _surface_checks(answer, spans):
    words = list(WORDS.finditer(answer))
    counts = Counter(m[0].casefold() for m in words if len(m[0]) >= 4 and m[0].isalpha() and m[0].casefold() not in COMMON)
    repeats = []
    for term, count in counts.most_common(3):
        if count < 4:
            break
        example = next(m for m in words if m[0].casefold() == term)
        repeats.append({'term': term, 'count': count, **_span(answer, *example.span())})
    sentences = [{**span, 'words': len(WORDS.findall(span['quote']))} for span in spans]
    long = [s for s in sentences if s['words'] > OVERLONG]
    return {'repetition': repeats, 'overlong_count': len(long), 'long_sentence_threshold': OVERLONG,
            'longest_sentence': max(long, key=lambda s: s['words']) if long else None}


def _cue(sentences, pattern):
    return next((sentence for sentence in sentences if re.search(pattern, sentence['quote'], re.I)), None)


def _data_checks(answer, data):
    stats = {'matched': 0, 'correct': 0, 'mismatched': 0}
    first = None
    cells = {(region.casefold(), year): value for region, start, end in data
             for year, value in [('2021', start), ('2024', end)]}
    matches = [(m, 1, 2, 3) for m in DATA_CLAIM.finditer(answer)] + [(m, 3, 1, 2) for m in DATA_CLAIM_TAIL.finditer(answer)]
    for match, y, r, n in sorted(matches, key=lambda line: line[0].start()):
        year, region, reported = match[y], match[r], match[n]
        expected = cells.get((region.casefold(), year))
        if expected is None:
            continue
        stats['matched'] += 1
        if int(reported) == expected:
            stats['correct'] += 1
        else:
            stats['mismatched'] += 1
            if first is None:
                span = _span(answer, *match.span())
                fixed = answer[span['start']:match.start(n)] + str(expected) + answer[match.end(n):span['end']]
                first = {**span, 'correction': fixed, 'reason': f'The original table lists {expected} loans per 100 households for {region} in {year}.'}
    return stats, first


@dataclass(frozen=True)
class Essay:
    title: str
    number: int
    prompt: str
    minutes: int
    minimum: int
    data: tuple[tuple[str, int, int], ...] = ()
    parts: tuple[tuple[str, str, str], ...] = ()

    def public(self):
        return {'title': self.title, 'number': self.number, 'minimum': self.minimum, 'data': self.data,
                'parts': [label for _, label, _ in self.parts]}

    def assess(self, answer):
        counts = measurements(answer)
        task_criterion = ('TA', 'Task Achievement', 'Compare the main patterns and check selected figures against the table.') if self.number == 1 else (
            'TR', 'Task Response', 'Check that you address both viewpoints and support your own position.')
        criteria = [task_criterion, ('CC', 'Coherence and Cohesion', 'Check the progression of ideas and what each paragraph contributes.'),
                    ('LR', 'Lexical Resource', 'Review word choice for precision and appropriateness, not just variety.'),
                    ('GRA', 'Grammatical Range and Accuracy', 'Check that sentence forms and punctuation communicate the intended meaning.')]
        sentences = list(_sentences(answer))
        checks = _surface_checks(answer, sentences)
        checklist = [{'id': ident, 'label': label, 'cue': _cue(sentences, pattern), 'status': 'Not evaluated'}
                     for ident, label, pattern in self.parts]
        data_claims, data_issue = _data_checks(answer, self.data)
        overview = _cue(sentences, r'\b(?:overall|on the whole|in general)\b') if self.data else None
        under = counts['words'] < self.minimum
        takeaway = ('Review the quoted figure against its row, year and unit before editing.' if data_issue else
                    'Check where examples or figures support the main point before adding more sentences.' if under else
                    'Check whether the longest flagged sentence could express one idea in each of two sentences.' if checks['overlong_count'] else
                    'Review whether the repeated term is necessary before replacing it.' if checks['repetition'] else task_criterion[2])
        return {'status': 'Needs review', 'source': 'Pemeriksaan struktur lokal · bukan penilaian IELTS',
                'quote': data_issue['quote'] if data_issue else '', 'fix': data_issue['correction'] if data_issue else '',
                'issue': {'category': 'Table value mismatch', 'rule': 'Match the district, year and unit to the table.',
                          'explanation': data_issue['reason'], 'start': data_issue['start'], 'end': data_issue['end']} if data_issue else None,
                'confidence': 'Exact counts and matched table values; other indicators are limited cues.',
                'note': 'Only measurable checks are automated. No criterion bands or overall band are assigned.',
                'criterion_id': 'writing_diagnostics', 'method': 'writing_diagnostics', 'checker_version': 2,
                'takeaway': takeaway, 'essay': {**counts, 'minimum': self.minimum, 'under': under,
                    'paragraph_count': len(counts['paragraph_words']), **checks, 'prompt_checklist': checklist,
                    'not_evaluated': [*NOT_EVALUATED, *(['Overview quality and unmatched data claims'] if self.data else [])],
                    'criteria': [{'id': code, 'label': label, 'guide': guide} for code, label, guide in criteria],
                    'data_claims': data_claims if self.data else None, 'data_issue': data_issue,
                    'overview_cue': overview, 'overview_quality': 'Not evaluated' if self.data else None, 'descriptor_url': DESCRIPTORS}}


ESSAYS = {
    'WT-01': Essay('Academic Writing Task 1 · Library loans', 1,
                    'The table shows annual library loans per 100 households in three districts in 2021 and 2024. Summarise the main features and make relevant comparisons. Write at least 150 words. The figures are fictional and the prompt is original practice.',
                    20, 150, (('Northgate', 32, 48), ('Riverside', 44, 40), ('Hillview', 26, 39)),
                    (('main_features', 'Summarise the main features', r'\b(?:overall|highest|lowest|rose|fell|increased|decreased)\b'),
                     ('comparisons', 'Make relevant comparisons', r'\b(?:higher|lower|whereas|while|compared|by contrast|than)\b'))),
    'WT-02': Essay('Academic Writing Task 2 · Public study spaces', 2,
                    'Some people think city libraries should devote more space to quiet individual study. Others think libraries should prioritise group activities and shared learning. Discuss both views and give your own opinion, supporting it with reasons and relevant examples. Write at least 250 words. This is an original practice prompt.',
                    40, 250, parts=(('view_individual', 'Discuss quiet individual study', r'\b(?:quiet (?:individual )?(?:study|space)|individual study|study alone)\b'),
                                    ('view_group', 'Discuss group activities and shared learning', r'\b(?:group activit(?:y|ies)|shared learning|group study|collaborat\w+)\b'),
                                    ('position', 'Give your own opinion', r'\b(?:in my (?:opinion|view)|i (?:believe|think|agree|support|prefer)|from my perspective)\b'),
                                    ('reasons', 'Support with reasons', r'\b(?:because|since|therefore|so that|as a result)\b'),
                                    ('examples', 'Support with relevant examples', r'\b(?:for example|for instance|such as)\b'))),
}
