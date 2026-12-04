import json

from scripts.eval_plan_output import DEFAULT_SUITE, evaluate_case, summarize


def test_fixed_replay_distinguishes_structure_schedule_cost_and_citations():
    cases = json.loads(DEFAULT_SUITE.read_text(encoding='utf-8'))
    results = [evaluate_case(case, case['reply']) for case in cases]
    by_id = {result['id']: result for result in results}

    assert not by_id['malformed-json']['structure']
    assert by_id['missing-required-rest']['schedule_issues'] == ['add_rest']
    assert '超过全队预算' in by_id['over-budget']['strict_error']
    assert by_id['citation-alias-miss']['citations']['matched'] == 0
    assert summarize(results) == {
        'cases': 5,
        'structure_passed': 4,
        'strictly_accepted': 2,
        'schedule': {'passed': 1, 'evaluated': 2},
        'citations': {'evaluated': 2, 'matched': 1, 'expected': 2, 'emitted': 1,
                      'spots_with_refs': 1, 'spots': 3, 'precision': 1, 'recall': 0.5,
                      'coverage': 1 / 3},
    }
