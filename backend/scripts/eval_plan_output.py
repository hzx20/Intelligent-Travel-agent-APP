"""Replay fixed planner replies through first-draft validation and citation matching."""

import argparse
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core import llm  # noqa: E402
from app.services import citations, itinerary, plan_schedule  # noqa: E402

DEFAULT_SUITE = BACKEND / 'tests' / 'eval_plan_output_cases.json'


def _citation_score(plan, references, labels):
    stats = citations.attach_citations(plan, references[:5])
    expected = {(label['day'], label['name'], ref_id)
                for label in labels for ref_id in label['ref_ids']}
    actual = {(day['day'], spot['name'], ref_id)
              for day in plan['days'] for spot in day['spots']
              for ref_id in spot.get('ref_ids', [])}
    return {
        'matched': len(expected & actual),
        'expected': len(expected),
        'emitted': len(actual),
        'spots': stats['spots'],
        'spots_with_refs': stats['spots_with_refs'],
    }


def evaluate_case(case, reply):
    result = {'id': case['id'], 'structure': False, 'strict_acceptance': False,
              'schedule': None, 'citations': None}
    collected = case['collected']
    if not isinstance(reply, str):
        reply = json.dumps(reply, ensure_ascii=False)
    try:
        draft = itinerary._reply_object(reply)
        days = itinerary._validate_draft_shape(draft, collected)
    except ValueError as exc:
        result['structure_error'] = str(exc)
        return result
    result['structure'] = True

    requirements = case.get('expected_schedule')
    if requirements:
        try:
            plan_schedule.validate_schedule(days, requirements)
        except plan_schedule.ScheduleError as exc:
            result['schedule'] = False
            result['schedule_issues'] = [kind for _, kind, _ in exc.issues]
        else:
            result['schedule'] = True

    try:
        normalized = itinerary._validate_draft(deepcopy(draft), collected, require_cost_components=True)
    except ValueError as exc:
        result['strict_error'] = str(exc)
        return result
    result['strict_acceptance'] = True
    if 'expected_citations' in case:
        result['citations'] = _citation_score(normalized, case['references'], case['expected_citations'])
    return result


def summarize(results):
    citation_cases = [row['citations'] for row in results if row['citations'] is not None]
    counts = {key: sum(case[key] for case in citation_cases)
              for key in ('matched', 'expected', 'emitted', 'spots_with_refs', 'spots')}

    def fraction(numerator, denominator):
        return numerator / denominator if denominator else None

    return {
        'cases': len(results),
        'structure_passed': sum(row['structure'] for row in results),
        'strictly_accepted': sum(row['strict_acceptance'] for row in results),
        'schedule': {'passed': sum(row['schedule'] is True for row in results),
                     'evaluated': sum(row['schedule'] is not None for row in results)},
        'citations': {
            'evaluated': len(citation_cases),
            **counts,
            'precision': fraction(counts['matched'], counts['emitted']),
            'recall': fraction(counts['matched'], counts['expected']),
            'coverage': fraction(counts['spots_with_refs'], counts['spots']),
        },
    }


def _load_json(path):
    content = path.read_bytes()
    return json.loads(content), hashlib.sha256(content).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', type=Path, default=DEFAULT_SUITE)
    parser.add_argument('--replies', type=Path, help='JSON with model, revision and replies keyed by case ID')
    args = parser.parse_args()
    cases, suite_hash = _load_json(args.suite)
    case_ids = {case['id'] for case in cases}
    if not case_ids or len(case_ids) != len(cases):
        parser.error('suite must contain non-empty, unique case IDs')

    if args.replies:
        capture, reply_hash = _load_json(args.replies)
        replies = capture.get('replies')
        if not isinstance(replies, dict) or set(replies) != case_ids:
            parser.error('replies must cover exactly the suite case IDs')
        metadata = {key: capture.get(key) for key in ('model', 'revision')}
        if not all(isinstance(value, str) and value.strip() for value in metadata.values()):
            parser.error('a captured run requires model and revision strings')
        metadata.update(kind='captured', replies_sha256=reply_hash)
    else:
        replies = {case['id']: case['reply'] for case in cases}
        metadata = {'kind': 'synthetic'}

    results = [evaluate_case(case, replies[case['id']]) for case in cases]
    validation_files = [Path(__file__), Path(llm.__file__), Path(itinerary.__file__),
                        Path(plan_schedule.__file__), Path(citations.__file__)]
    validation_hash = hashlib.sha256(b'\0'.join(
        path.read_text(encoding='utf-8').encode('utf-8') for path in validation_files
    )).hexdigest()
    print(json.dumps({'run': {**metadata, 'suite_sha256': suite_hash, 'validation_sha256': validation_hash},
                      'summary': summarize(results), 'cases': results}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
