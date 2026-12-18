"""Curated, keyed micro-drills. No inference about free-form essays or transfer."""
from dataclasses import dataclass
import re
from typing import Any

LABEL = 'Original practice, not official.'
CHOICES = 'ABC'
RUBRIC = ('Specific group', 'Action or mechanism', 'Concrete result')


@dataclass(frozen=True)
class Drill:
    title: str
    rule: str
    prompt: str
    choices: tuple[str, str, str]
    key: str
    why: str
    takeaway: str
    checklist: tuple[tuple[bool, bool, bool], ...] = ()

    def instruction(self):
        return '\n'.join((self.prompt, *(f'{label}. {option}' for label, option in zip(CHOICES, self.choices)),
                          'Enter A, B, or C only.', LABEL))

    def assess(self, original):
        answer = original.strip().upper()
        result: dict[str, Any] = dict(status='Needs review', method='deterministic', source='Rule-based checker · curated answer key',
                      confidence='Exact key for this item only', criterion_id=self.title, checker_version=1,
                      quote='', fix='', note='Enter a single option letter: A, B, or C.', takeaway=self.takeaway,
                      limitation='Recognition only. Free writing, independent transfer, and IELTS band were not assessed.')
        if not re.fullmatch('[ABC]', answer):
            return result
        quote = original.strip()
        start = len(original) - len(original.lstrip())
        correct = self.choices[CHOICES.index(self.key)]
        result.update(quote=quote, note=self.why, status='Correct' if answer == self.key else 'Needs fixing',
                      corrected_version=f'{self.key}. {correct}')
        if self.checklist:
            result.update(checklist=dict(zip(RUBRIC, self.checklist[CHOICES.index(answer)])))
        if answer != self.key:
            result.update(fix=self.key, issue_count=1, issue=dict(start=start, end=start+len(quote), category=self.title,
                          explanation=self.why, rule=self.rule))
        return result


DRILLS = {
    'G01-01': Drill('Subject–verb agreement', 'G-01', 'Choose the sentence that correctly describes a daily routine.',
                    ('One nurse check the schedule before each shift.', 'One nurse checks the schedule before each shift.',
                     'One nurse checking the schedule before each shift.'), 'B',
                    'A singular third-person subject takes “checks” in an affirmative present-simple statement.',
                    'In a routine statement, use the -s form after a singular third-person subject.'),
    'G01-02': Drill('Tense and time reference', 'Tense · completed past', 'Choose the form for an action completed at a specific time yesterday.',
                    ('The technician repaired the printer at noon yesterday.', 'The technician repairs the printer at noon yesterday.',
                     'The technician has repaired the printer at noon yesterday.'), 'A',
                    '“At noon yesterday” is a finished, specific past time; “repaired” is the simple past.',
                    'Use the simple past for a completed event at a specific finished past time.'),
    'G01-03': Drill('Indefinite articles', 'Article · vowel sound', 'Choose the sentence with the right article before “umbrella”.',
                    ('She borrowed a umbrella.', 'She borrowed umbrella.', 'She borrowed an umbrella.'), 'C',
                    'A singular countable noun needs a determiner here, and “umbrella” begins with a vowel sound.',
                    'Choose “an” by sound, not just by spelling.'),
    'G01-04': Drill('Singular and plural forms', 'Number · countable noun', 'Choose the sentence that refers to exactly two objects.',
                    ('The guide carried two map.', 'The guide carried two maps.', 'The guide carried two a map.'), 'B',
                    'After “two”, the regular countable noun “map” takes its plural form “maps”.',
                    'Check the noun after a number greater than one.'),
    'R01-01': Drill('Specific group and mechanism', 'R-01', 'Which sentence explains how evening bus services help a specific group?',
                    ('Evening buses are useful for many people.', 'Night-shift workers benefit from evening buses.',
                     'Evening buses give night-shift workers a ride home after their shifts, so they need not pay for a taxi.'), 'C',
                    'C names night-shift workers, says what the service lets them do, and links that action to avoiding taxi costs.',
                    'Name the group, what they can do, and a concrete result.',
                    ((False, False, False), (True, False, False), (True, True, True))),
    'R01-02': Drill('Specific group and mechanism', 'R-01', 'Which sentence explains how a library equipment loan helps a specific group?',
                    ('Students without laptops can borrow one, so they can finish online assignments without buying a device.',
                     'Libraries are important because their equipment is helpful.', 'Students without laptops benefit from the loan.'), 'A',
                    'A connects the loan to an identifiable group, a specific action, and a concrete consequence.',
                    'After naming who benefits, explain what changes in practice.',
                    ((True, True, True), (False, False, False), (True, False, False))),
    'R01-03': Drill('Specific group and mechanism', 'R-01', 'Which sentence explains how a covered market helps a specific group?',
                    ('A covered market improves the area for everyone.',
                     'The roof keeps small produce vendors’ stalls dry, so they can sell their goods even during rain.',
                     'A covered market is beneficial for small produce vendors.'), 'B',
                    'B ties the roof to dry stalls and explains the concrete benefit for small produce vendors.',
                    'Use a concrete causal step, not just “it helps”.',
                    ((False, False, False), (True, True, True), (True, False, False))),
}
