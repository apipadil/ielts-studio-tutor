"""Original Matching Headings forms with authored, option-specific feedback."""
from .reading import Item, PARAS, ReadingSet


def _form(title, sections, distractors, option_order):
    # Each key represents the whole section. Detail distractors have an exact
    # supporting phrase, but a written reason why that phrase is too narrow.
    keys = tuple(section[0] for section in sections)
    pool = keys + tuple(option[0] for option in distractors)
    if len(sections) != len(PARAS) or len(set(pool)) != len(pool) or sorted(option_order) != list(range(len(pool))):
        raise ValueError('Invalid headings option pool.')
    choices = tuple(pool[i] for i in option_order)
    paragraphs = tuple(section[1] for section in sections)
    for _, owner, detail, reason in distractors:
        if owner not in PARAS or not detail.strip() or detail not in paragraphs[PARAS.index(owner)] or not reason.strip():
            raise ValueError('A headings distractor has no exact supporting detail or rationale.')
    items = []
    for i, (key, _, evidence, rationale) in enumerate(sections):
        label = PARAS[i]
        contrasts = {other: f'This heading fits paragraph {PARAS[j]}. Paragraph {label} instead develops a different point.'
                     for j, other in enumerate(keys) if i != j}
        for option, owner, detail, reason in distractors:
            contrasts[option] = (f'This sounds plausible because paragraph {label} says “{detail}”. {reason}' if owner == label else
                                 f'This option is based on a detail in paragraph {owner}, not the main point of paragraph {label}.')
        items.append(Item('heading', f'Choose the best heading for paragraph {label}.', key, label, evidence,
                          rationale, choices, heading_contrasts=tuple(contrasts.items())))
    return ReadingSet(title, paragraphs, tuple(items))


HEADING_SETS = {
    'MH-01': _form('Repair cafés and the skills they pass on', (
        ('Teaching in place of a drop-off service',
         'When the repair café opened, many visitors expected to drop off a broken item and collect it later. Volunteers instead ask owners to stay, watch the diagnosis and try a safe step themselves. A visitor might learn to stitch a loose seam or find the screw that holds a kettle handle. The point is to teach a process the visitor can repeat, not simply to return a working object.',
         'The point is to teach a process the visitor can repeat, not simply to return a working object.',
         'The paragraph contrasts a drop-off service with a guided lesson. Sewing and checking a handle are examples of the shared aim: teaching a process the owner can repeat.'),
        ('Limits imposed by safety and spare parts',
         'A repair cannot always go ahead. One volunteer keeps a box of second-hand switches, but it rarely contains the precise part an unfamiliar device requires. The café also refuses equipment that cannot be checked safely with the tools it has. When either condition fails, staff explain the decision and suggest another way to deal with the item.',
         'One volunteer keeps a box of second-hand switches, but it rarely contains the precise part an unfamiliar device requires. The café also refuses equipment that cannot be checked safely with the tools it has.',
         'Two conditions govern whether staff can proceed: a suitable part and a safe way to test the device. The heading has to cover both limits.'),
        ('Measuring what visitors learn, not just what gets fixed',
         'Early reports simply counted how many objects left the café in working order. That figure treated an unsuccessful repair as a wasted session, even if the visitor learned useful steps. Organisers therefore added a short follow-up asking what the owner could now diagnose alone. The aim was to measure learning as well as successful repairs.',
         'Organisers therefore added a short follow-up asking what the owner could now diagnose alone. The aim was to measure learning as well as successful repairs.',
         'The old count and the new follow-up are contrasted to show a change in how success is measured. The focus is not the number of repairs alone.'),
        ('Sharing specialist knowledge across venues',
         'Once the first café was busy, neighbouring venues started their own sessions. They did not each buy every specialist tool or train someone for every device. Instead, the venues share a calendar that tells visitors where a particular volunteer will be working. New sites can then offer a broader range of help without duplicating all the expertise.',
         'Instead, the venues share a calendar that tells visitors where a particular volunteer will be working. New sites can then offer a broader range of help without duplicating all the expertise.',
         'The calendar is a means of sharing specialist help across sites. Opening new venues is the context, not the main point.'),
    ), (
        ('Learning how to stitch a seam', 'A', 'stitch a loose seam', 'Sewing is one example, not the point about how the entire service teaches visitors to repair their own items.'),
        ('Keeping a stock of second-hand switches', 'B', 'a box of second-hand switches', 'The stock is an example of the parts problem and says nothing about the separate safety condition.'),
    ), (4, 2, 0, 5, 3, 1)),
    'MH-02': _form('Designing better information at bus stops', (
        ('Identifying where passengers actually get lost',
         'A town asked researchers why travellers regularly missed their buses at the central interchange. Rather than counting how many people read the posters, the researchers followed unfamiliar passengers through several routes on foot. Some hesitated when two platforms used similar numbers; others got stuck before reaching the first sign. These observations located the points at which people lost their way.',
         'Some hesitated when two platforms used similar numbers; others got stuck before reaching the first sign. These observations located the points at which people lost their way.',
         'The paragraph explains the observation method and what it revealed about where navigation breaks down. Similar platform numbers are only one of the problems found.'),
        ('Testing simpler signs before replacing them permanently',
         'The team tried a series of temporary signs before ordering permanent versions. Printed arrows were taped at eye level, and names were shortened so they could be scanned while walking. Researchers then tested each version with a new group and revised the ones that caused hesitation. The temporary versions made it possible to test changes cheaply before committing to them.',
         'Researchers then tested each version with a new group and revised the ones that caused hesitation. The temporary versions made it possible to test changes cheaply before committing to them.',
         'Arrows and shorter names are examples of design changes. The paragraph explains why temporary prototypes were tested before permanent signs were bought.'),
        ('Providing information when a phone is not usable',
         'A separate problem concerned travellers who could not check a journey app. The battery might be flat, the phone might be out of data, or the passenger might not own one. The revised stops therefore include a printed route map and key transfer instructions. These are not replacements for live updates; they give travellers another way to make essential decisions without a device.',
         'The revised stops therefore include a printed route map and key transfer instructions. These are not replacements for live updates; they give travellers another way to make essential decisions without a device.',
         'Multiple examples lead to the same problem: the app is not always usable. Printed information provides a fallback for essential decisions.'),
        ('Assigning responsibility for keeping information accurate',
         'The designers found that even a clear sign became misleading when a route changed and nobody updated it. They agreed that the operator would report diversions while the council would replace printed instructions at the stops. A shared checklist made it clear which of the two was expected to act. The final step was therefore not another redesign, but a system for keeping information current.',
         'A shared checklist made it clear which of the two was expected to act. The final step was therefore not another redesign, but a system for keeping information current.',
         'The paragraph is about who does what after routes change. The checklist supports accountability; it is not a new sign design.'),
    ), (
        ('The problem of similar platform numbers', 'A', 'two platforms used similar numbers', 'The paragraph covers the method and several points of confusion, not just numbering.'),
        ('Moving arrows to eye level', 'B', 'Printed arrows were taped at eye level', 'Arrow height is one trial change. It does not cover testing and revising prototypes before a permanent purchase.'),
    ), (5, 3, 1, 0, 4, 2)),
}
