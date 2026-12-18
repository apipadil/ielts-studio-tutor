"""Bounded parser for the QW1 present-simple agreement drill, not a grammar grader."""
from dataclasses import dataclass
import re
from typing import Any

STARTERS = ('One employee', 'Many employees', 'Working from home')
# Only the finite verb group is assessed; the lexical inventory is not a list of answer phrases.
INTRANSITIVE = set('arrive commute live sleep stay travel wait work'.split())
BASES = INTRANSITIVE | set('allow avoid bring build cause change check choose cost create do drive eat enjoy feel finish fix get give go have help improve increase keep learn leave like look make manage meet miss need offer open pay plan prepare provide read reduce require save send share spend start stop study support take teach think use visit want watch write'.split())
PREPOSITIONS = set('about across after at before by during for from in into near of on out over per through to under until with without'.split())
ADVERBS = set('always also frequently never normally often rarely really sometimes still usually'.split())
COMPLEX = set('although and because but if or since than that though unless whereas which while who whom whose'.split())
MODALS = {'can', 'could', 'may', 'might', 'must', 'should', 'will', 'would'}
DO = {"do", "does", "don't", "doesn't"}
BE = {"is", "are", "am", "isn't", "aren't"}
DETERMINERS = set('a an the my your his her its our their this these those some more fewer'.split())
PREDICATE_ADJECTIVES = set('available beneficial busy calm convenient difficult easy effective efficient essential flexible good helpful important independent practical productive quiet ready safe stressful useful'.split())
TOKEN = re.compile(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*|[0-9]+")
LEXICAL_RULE = 'In the present simple, use the third-person singular form with a singular third-person subject; use the base form with a plural subject.'
DO_RULE = 'Use does/doesn’t with a third-person singular subject and do/don’t with a plural subject. The main verb after either form is the base verb.'
MODAL_RULE = 'An invariant modal such as can or should stays the same for singular and plural subjects; use the base verb after it.'
BE_RULE = 'Use is/isn’t with a third-person singular subject and are/aren’t with a plural subject. The verb be does not follow the regular -s pattern.'


def third(base):
    if base == 'have':
        return 'has'
    if base.endswith(('o', 's', 'sh', 'ch', 'x', 'z')):
        return base + 'es'
    if base.endswith('y') and base[-2] not in 'aeiou':
        return base[:-1] + 'ies'
    return base + 's'


FORMS = {form: base for base in BASES for form in (base, third(base))}


@dataclass(frozen=True)
class Clause:
    subject: str
    singular: bool
    group: str
    rule: str
    family: str
    edits: tuple = ()


def _clause(line, starters):
    lead = next((s for s in starters if line.lower().startswith(s.lower() + ' ')), None)
    if lead is None or line[-1:] not in {'.', '!'}:
        return None
    rest = line[len(lead) + 1:-1]
    if not rest or not all(TOKEN.fullmatch(part) for part in rest.split()):
        return None
    tokens = list(TOKEN.finditer(rest))
    forms = [t.group().lower().replace('’', "'") for t in tokens]
    if not forms or COMPLEX.intersection(forms):
        return None
    singular = lead != starters[1]  # each curated prompt supplies singular, plural, then an -ing subject
    head = next((i for i, word in enumerate(forms) if word not in ADVERBS), len(forms))
    if head == len(forms):
        return None
    word = forms[head]
    edits = []

    def replace(index, expected):
        if forms[index] != expected:
            start, end = tokens[index].span()
            start += len(lead) + 1
            end += len(lead) + 1
            raw = line[start:end]
            expected = expected.upper() if raw.isupper() else expected
            if '’' in raw:
                expected = expected.replace("'", '’')
            edits.append((start, end, expected))

    if word in BE:
        tail = forms[head + 1:]
        # Recognize a simple adjective, nominal or prepositional predicate; do not guess at participles.
        complement = next((x for x in tail if x not in ADVERBS | {'not', 'very', 'more', 'less', 'quite', 'too', 'still'}), '')
        if complement not in PREDICATE_ADJECTIVES | DETERMINERS | PREPOSITIONS or tail[-1] in PREPOSITIONS | DETERMINERS:
            return None
        replace(head, ('is' if singular else 'are') + ("n't" if "n't" in word else ''))
        return Clause(lead, singular, tokens[head].group(), BE_RULE, 'auxiliary', tuple(edits))

    auxiliary = word in MODALS or (word in DO and not (head + 1 < len(forms) and forms[head + 1] in DETERMINERS))
    verb = head
    if auxiliary:
        verb += 1
        while verb < len(forms) and forms[verb] in ADVERBS | {'not'}:
            verb += 1
    if verb >= len(forms):
        return None
    base = FORMS.get(forms[verb])
    if auxiliary and forms[verb] in BE | {'be'} and word in MODALS:
        base = 'be'
    if base is None:
        return None
    tail = forms[verb + 1:]
    # Avoid misreading noun compounds (e.g. "employee work schedule") or present-perfect complements.
    if base in INTRANSITIVE and tail and not (tail[0] in PREPOSITIONS | ADVERBS or tail[0].endswith('ly') or tail[0] in {'early', 'late', 'long', 'every', 'hard'}):
        return None
    if base == 'have' and (not tail or tail[0] in {'to', 'been', 'had', 'done', 'seen', 'gone', 'read', 'written', 'left', 'found', 'made'} or tail[0].endswith(('ed', 'en'))):
        return None
    # Reject obvious incomplete VPs such as "reduces" or "work from".
    if (not tail and base not in INTRANSITIVE) or (tail and tail[-1] in PREPOSITIONS):
        return None
    if auxiliary and word in DO:
        suffix = "n't" if "n't" in word else ''
        replace(head, ('does' if singular else 'do') + suffix)
    replace(verb, base if auxiliary or not singular else third(base))
    group = rest[tokens[head].start():tokens[verb].end()]
    rule = DO_RULE if auxiliary and word in DO else MODAL_RULE if auxiliary else LEXICAL_RULE
    return Clause(lead, singular, group, rule, 'auxiliary' if auxiliary else 'lexical', tuple(edits))


def _correction(line, clause, starters):
    fixed = line
    for start, end, replacement in reversed(clause.edits):
        fixed = fixed[:start] + replacement + fixed[end:]
    checked = _clause(fixed, starters)
    return (fixed, checked) if checked and not checked.edits and checked.subject == clause.subject else None


def assess_agreement(answer: str, starters=STARTERS, require_auxiliary=False, require_lexical=False) -> dict[str, Any]:
    result = dict(status='Needs review', source='Pemeriksaan lokal otomatis', quote='', fix='',
                  criterion_id='subject_verb_agreement', method='deterministic', checker_version=2,
                  confidence='Not assessed', issue=None, checks=[], issue_count=0,
                  takeaway='Find the complete subject and its finite verb before deciding which form agrees.')
    spans = []
    offset = 0
    for raw in answer.splitlines(keepends=True):
        line = raw.strip()
        if line:
            spans.append((offset + len(raw) - len(raw.lstrip()), line))
        offset += len(raw)
    lines = [line for _, line in spans]
    if len(lines) != 3:
        return dict(result, note='The check needs three standalone sentences, one per line. No agreement judgment was made.')
    clauses = [_clause(line, starters) for line in lines]
    if any(clause is None for clause in clauses):
        return dict(result, note='At least one sentence has an unclear subject or a verb group outside the check’s scope. No agreement judgment was made. A manual note is optional.')
    parsed = [clause for clause in clauses if clause is not None]
    if {clause.subject for clause in parsed} != set(starters):
        return dict(result, note='Use each of the three requested starters exactly once. No agreement judgment was made.')
    if (require_auxiliary and not any(c.family == 'auxiliary' for c in parsed)) or (require_lexical and not any(c.family == 'lexical' for c in parsed)):
        return dict(result, note='This drill requires the named verb pattern at least once. The practice objective cannot be verified from this answer.')
    issues = []
    checks = []
    for (start, line), clause in zip(spans, parsed):
        number = 'singular' if clause.singular else 'plural'
        if clause.edits:
            correction = _correction(line, clause, starters)
            if correction is None:
                return dict(result, note='The check could not verify a correction safely. No agreement judgment was made.')
            fixed, validated = correction
            issues.append((start, line, fixed, clause, validated))
        else:
            if clause.rule == LEXICAL_RULE:
                reason = 'the verb takes the third-person singular ending' if clause.singular else 'the verb stays in the base form'
            elif clause.rule == MODAL_RULE:
                reason = 'the modal stays unchanged and the main verb uses its base form'
            elif clause.rule == DO_RULE:
                reason = 'the auxiliary agrees with the subject and the main verb is in the base form'
            else:
                reason = 'the form of be agrees with the subject'
            checks.append({'quote': line, 'why': f'“{clause.subject}” is {number}. “{clause.group}” has the correct form: {reason}.'})
    if not issues:
        return dict(result, status='Correct', confidence='High within this drill', checks=checks,
                    note='All three subject–verb pairs agree in the supported patterns. This is not an overall grammar or Writing assessment.',
                    takeaway='Check which word carries agreement: the main verb in a simple clause, or the finite auxiliary when there is one.')
    corrected = answer
    for start, original, replacement, _, _ in reversed(issues):
        corrected = corrected[:start] + replacement + corrected[start + len(original):]
    start, quote, fix, clause, validated = issues[0]
    number = 'singular' if clause.singular else 'plural'
    explanation = f'“{clause.subject}” is {number}. In this clause, “{clause.group}” should be “{validated.group}”.'
    issue = {'category': 'Auxiliary verb form' if clause.family == 'auxiliary' else 'Subject–verb agreement',
             'pattern': clause.family, 'explanation': explanation, 'rule': clause.rule,
             'start': start}
    takeaway = ('Underline the subject first; check whether it names one person or thing, or more than one.'
                if clause.family == 'lexical' else
                'Find the auxiliary first. Check which word carries agreement before changing the main verb.')
    return dict(result, status='Minor issue', quote=quote, fix=fix, note=explanation, issue=issue,
                confidence='High within this drill', issue_count=len(issues), checks=checks, takeaway=takeaway,
                corrected_version=corrected)


def assess_qw1(answer):
    return assess_agreement(answer)
