import unittest

from scripts.compare_vision_models import score


class VisionBenchmarkScoringTests(unittest.TestCase):
    def test_content_accuracy_is_separate_from_json_field_partition(self):
        gold = [{'food': '醤油', 'quantity': '1', 'unit': '大さじ', 'group': '☆'}]
        prediction = {'ingredients': [{'food': '醤油', 'quantity': '大さじ1', 'unit': '', 'group': '☆'}]}
        result = score(gold, prediction)
        self.assertEqual(result['correct_fields'], 2)
        self.assertEqual(result['source_content_correct_ingredients'], 1)

    def test_equivalent_units_and_fractions_are_accepted(self):
        gold = [{'food': 'しょうゆ', 'aliases': ['醤油'], 'quantity': '1/2', 'unit': '大さじ', 'group': '☆'}]
        prediction = {'ingredients': [{'food': '☆醤油', 'quantity': '0.5', 'unit': 'tbsp', 'group': ''}]}
        result = score(gold, prediction)
        self.assertEqual(result['correct_fields'], 4)
        self.assertEqual(result['exact_ingredients'], 1)

    def test_invented_unknown_amount_and_wrong_group_are_rejected(self):
        gold = [{'food': '砂糖', 'quantity': '', 'unit': '', 'group': '★'}]
        prediction = {'ingredients': [{'food': '砂糖', 'quantity': '1', 'unit': '小さじ', 'group': '☆'}]}
        result = score(gold, prediction)
        self.assertEqual(result['invented_amounts'], 1)
        self.assertEqual(result['correct_fields'], 1)
        self.assertEqual(result['exact_ingredients'], 0)

    def test_extra_or_duplicate_ingredients_are_counted(self):
        gold = [{'food': '卵', 'quantity': '2', 'unit': '個', 'group': ''}]
        item = {'food': '卵', 'quantity': '2', 'unit': '個', 'group': ''}
        result = score(gold, {'ingredients': [item, item]})
        self.assertEqual(result['extra_ingredients'], 1)

    def test_range_and_missing_quantity_are_preserved(self):
        gold = [{'food': '水', 'quantity': '1〜2', 'unit': 'ml', 'group': '☆'},
                {'food': '油', 'quantity': '', 'unit': '', 'group': ''}]
        result = score(gold, {'ingredients': [
            {'food': '水', 'quantity': '1-2', 'unit': 'mL', 'group': '☆'},
            {'food': '油', 'quantity': '', 'unit': '', 'group': ''}]})
        self.assertEqual(result['correct_fields'], 8)
        self.assertEqual(result['invented_amounts'], 0)

    def test_malformed_predictions_do_not_get_credit(self):
        gold = [{'food': '油', 'quantity': '', 'unit': '', 'group': ''}]
        for prediction in (None, [], {'ingredients': '油'}):
            self.assertEqual(score(gold, prediction)['correct_fields'], 0)
