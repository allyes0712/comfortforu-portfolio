import copy
import unittest

from run_comparison import render_prompt, validate


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.candidates = [{'quote_id': str(i), 'quote': f'quote {i}'} for i in range(5)]
        self.valid = {'selected_quotes': [{'quote_index': 3, 'rank': 1}, {'quote_index': 0, 'rank': 2}], 'comfort': 'comfort'}

    def test_selection_maps_to_original_ids_and_excludes_others(self):
        result = validate(self.valid, self.candidates)
        self.assertEqual([q['quote_id'] for q in result['selected_quotes']], ['3', '0'])
        self.assertEqual([q['quote_id'] for q in result['excluded_quotes']], ['1', '2', '4'])

    def test_invalid_indexes(self):
        for index in (-1, 5, True, '1', 1.5):
            with self.subTest(index=index):
                value = copy.deepcopy(self.valid)
                value['selected_quotes'][0]['quote_index'] = index
                with self.assertRaises(ValueError):
                    validate(value, self.candidates)

    def test_duplicate_and_invalid_ranks(self):
        for selected in ([{'quote_index': 0, 'rank': 1}, {'quote_index': 0, 'rank': 2}],
                         [{'quote_index': 0, 'rank': 2}], [{'quote_index': 0, 'rank': True}],
                         [{'quote_index': 0, 'rank': 1}, {'quote_index': 1, 'rank': 3}]):
            with self.subTest(selected=selected), self.assertRaises(ValueError):
                validate({'selected_quotes': selected, 'comfort': 'text'}, self.candidates)

    def test_empty_selection_and_comfort_rejected(self):
        with self.assertRaises(ValueError):
            validate({'selected_quotes': [], 'comfort': 'text'}, self.candidates)
        for comfort in ('', '  ', None):
            with self.subTest(comfort=comfort), self.assertRaises(ValueError):
                validate({**self.valid, 'comfort': comfort}, self.candidates)

    def test_placeholder_like_input_is_not_replaced(self):
        prompt = render_prompt('$input\n0~${quotes.lastIndex}', 'literal ${quotes.lastIndex}', ['$input', 'b'])
        self.assertIn('literal ${quotes.lastIndex}', prompt)
        self.assertIn('"$input"', prompt)
        self.assertTrue(prompt.endswith('0~1'))

    def test_unexpected_template_rejected(self):
        with self.assertRaises(ValueError):
            render_prompt('no placeholders', 'worry', ['quote'])


if __name__ == '__main__':
    unittest.main()
