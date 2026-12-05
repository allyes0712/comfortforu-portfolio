import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from run_judge import ROOT, execute, load_rubric, prepare, read, render_prompt, summarize, validate_judgment


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.rubric = load_rubric(ROOT / 'judge_rubric.json')
        self.payload = {'worry': '걱정', 'comfort': '위로', 'candidates': ['명언']}
        self.judgment = {'axes': {a['id']: {'score': 4, 'reason': '근거', 'evidence': ['위로']}
                                  for a in self.rubric['axes']},
                         'verdict': 'deliverable', 'overall_reason': '구체적인 위로'}

    def test_invalid_scores_axes_and_fabricated_evidence(self):
        key = self.rubric['axes'][0]['id']
        for score in (True, 0, 6, 3.5, '4'):
            value = copy.deepcopy(self.judgment)
            value['axes'][key]['score'] = score
            with self.subTest(score=score), self.assertRaises(ValueError):
                validate_judgment(value, self.rubric, self.payload)
        value = copy.deepcopy(self.judgment)
        value['axes'][key]['evidence'] = ['존재하지 않는 인용']
        with self.assertRaises(ValueError):
            validate_judgment(value, self.rubric, self.payload)
        del value['axes'][key]
        with self.assertRaises(ValueError):
            validate_judgment(value, self.rubric, self.payload)

    def test_single_pass_and_no_metadata(self):
        text = render_prompt('$rubric\n$input\n$schema', self.rubric,
                             {**self.payload, 'worry': '$schema $rubric'})
        self.assertIn('"worry": "$schema $rubric"', text)

    def test_mock_execution_resume_failure_retry_and_summary(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'source.json'
            row = {'job_id': '../unsafe/path', 'sample_id': 's1', 'method': 'secret_method',
                   'status': 'ok', 'worry': '걱정', 'candidates': [{'quote_id': 'q1', 'quote': '명언'}],
                   'result': {'selected_quotes': [{'quote_index': 0, 'rank': 1}], 'comfort': '위로'}}
            source.write_text(json.dumps([row]), encoding='utf-8')
            args = SimpleNamespace(source=source, rubric=ROOT / 'judge_rubric.json',
                                   prompt=ROOT / 'judge_prompt.md', output=root / 'out', count=None,
                                   offset=0, model='test', url='http://localhost:11434', seed=1,
                                   num_ctx=8192, num_predict=4096, timeout=1, retry_errors=False)
            jobs, rubric, settings = prepare(args)
            self.assertNotIn('secret_method', jobs[0]['prompt'])
            self.assertNotIn('unsafe/path', jobs[0]['call_id'])
            def response(value):
                import io
                return io.BytesIO(json.dumps(value).encode())
            tags = {'models': [{'name': 'test', 'digest': 'abc'}]}
            invalid = {'done': True, 'response': '{}'}
            with patch('run_judge.urlopen', side_effect=[response(tags), response(invalid)]):
                execute(args, jobs, rubric, settings)
            summary = summarize(args.output, jobs, rubric)
            self.assertEqual(summary['overall']['statuses'], {'error': 1})
            self.assertIsNone(summary['overall']['axes']['empathy']['mean'])
            with patch('run_judge.urlopen', return_value=response(tags)) as call:
                execute(args, jobs, rubric, settings)
                self.assertEqual(call.call_count, 1)
            self.judgment['axes']['empathy']['score'] = None
            args.retry_errors = True
            body = {'done': True, 'response': json.dumps(self.judgment)}
            with patch('run_judge.urlopen', side_effect=[response(tags), response(body)]):
                execute(args, jobs, rubric, settings)
            summary = summarize(args.output, jobs, rubric)
            self.assertEqual(summary['overall']['axes']['empathy']['abstained_count'], 1)
            record = read(args.output / 'calls' / (jobs[0]['call_id'] + '.json'))
            self.assertEqual(len(record['previous_attempts']), 1)
            with patch('run_judge.urlopen', return_value=response(tags)) as call:
                execute(args, jobs, rubric, settings)
                self.assertEqual(call.call_count, 1)
            args.seed = 2
            with self.assertRaises(ValueError):
                prepare(args)


if __name__ == '__main__':
    unittest.main()
