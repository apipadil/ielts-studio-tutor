"""Opt-in assessment boundary. No Hermes client, credentials, model lookup, or network.

The portable app leaves this adapter unwired. An explicitly authorized host may
supply its one pinned Hermes route and a callable that attests the serving route.
Do not wire a client that permits fallbacks or implicitly saves learner prompts.
"""
from dataclasses import dataclass
import json
from typing import Callable

UNAVAILABLE = 'evaluation unavailable'


@dataclass(frozen=True)
class ModelReply:
    route: str
    body: str


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate AI field')
        result[key] = value
    return result


def assess_with_optional_model(prompt: str, answer: str, local: dict, *,
                               request: Callable[[dict], ModelReply] | None = None,
                               authorized_route: str | None = None, approved: bool = False) -> dict:
    """Single call, no retries/fallback. Only locally substantiated corrections can be shown.

    This contract is preparatory, not a way to grade previously unsupported prose.
    Explanations, rule, and teaching point come from the independently checked result.
    """
    if not approved or not authorized_route or request is None:
        return local
    unavailable = {'status': UNAVAILABLE, 'method': 'not_assessed', 'source': 'AI evaluation unavailable'}
    try:
        reply = request({'task_prompt': prompt, 'answer': answer, 'criterion': local['criterion_id'],
                         'expected_fields': ['start', 'quote', 'correction']})
        if not isinstance(reply, ModelReply) or reply.route != authorized_route or not isinstance(reply.body, str) or len(reply.body) > 16000:
            return unavailable
        item = json.loads(reply.body, object_pairs_hook=_unique_pairs)
    except (ValueError, TypeError, OSError, TimeoutError, RuntimeError, RecursionError):
        return unavailable
    if not isinstance(item, dict) or set(item) != {'start', 'quote', 'correction'}:
        return unavailable
    start, quote, correction = item['start'], item['quote'], item['correction']
    issue = local.get('issue') or {}
    if (type(start) is not int or not 0 <= start < len(answer) or not isinstance(quote, str) or not quote
            or not isinstance(correction, str) or not correction or correction == quote
            or answer[start:start + len(quote)] != quote or start != issue.get('start')
            or quote != local.get('quote') or correction != local.get('fix')):
        return unavailable
    return {**local, 'method': 'ai_estimate', 'source': 'AI estimate · not an official IELTS score',
            'confidence': 'AI estimate; quoted correction corroborated locally', 'model_route': reply.route}
