"""Reproducible, local-only recipe OCR comparison with fixed ground truth.

Uses the same OpenAI-compatible image/JSON-schema endpoint as the app. Model
downloads, warm-up and per-request times are reported separately. Does not
read or change the app's SQLite/configuration or send requests outside this PC.
"""
import argparse
import base64
from fractions import Fraction
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def normalize(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(value or ''))).lower()


def quantity(value):
    value = normalize(value).replace('〜', '-').replace('~', '-')
    try:
        return str(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return value


def unit(value):
    value = normalize(value)
    return {'大匙': '大さじ', 'tbsp': '大さじ', '小匙': '小さじ', 'tsp': '小さじ',
            'グラム': 'g', 'ミリリットル': 'ml'}.get(value, value)


def semantic_amount(item):
    """Read source meaning separately from whether JSON fields were split right."""
    amount, measure = normalize(item.get('quantity')), unit(item.get('unit'))
    known_units = ('大さじ', '小さじ', 'ミリリットル', 'グラム', 'tbsp', 'tsp', 'ml', '個', 'g')
    if amount in known_units and re.fullmatch(r'[\d./〜~\-]+', measure):
        amount, measure = measure, unit(amount)
    for name in known_units:
        if amount.startswith(name) or amount.endswith(name):
            embedded = unit(name)
            if not measure or measure == embedded:
                amount = amount[len(name):] if amount.startswith(name) else amount[:-len(name)]
                measure = embedded
                break
    if not amount and measure in ('適量', '少々'):
        amount, measure = measure, ''
    if amount in ('分量記載なし', '記載なし', '不明') and not measure:
        amount = ''
    return quantity(amount), measure


def score(expected, predicted):
    predicted = predicted.get('ingredients', []) if isinstance(predicted, dict) else []
    if not isinstance(predicted, list):
        predicted = []
    used = set()
    details = []
    for gold in expected:
        names = {normalize(name) for name in [gold['food'], *gold.get('aliases', [])]}
        found = None
        for index, item in enumerate(predicted):
            if index in used or not isinstance(item, dict):
                continue
            food = re.sub(r'^[☆★◎●○◯■□△▲◆◇※]', '', normalize(item.get('food')))
            if food in names:
                found = item
                used.add(index)
                break
        checks = {'food': found is not None, 'quantity': False, 'unit': False, 'group': False}
        invented = False
        semantic = False
        if found is not None:
            marker = re.match(r'^([☆★◎●○◯■□△▲◆◇※])', normalize(found.get('food')))
            group = str(found.get('group') or (marker.group(1) if marker else ''))
            checks.update(quantity=quantity(found.get('quantity')) == quantity(gold['quantity']),
                          unit=unit(found.get('unit')) == unit(gold['unit']), group=group == gold['group'])
            invented = gold['quantity'] == '' and bool(normalize(found.get('quantity')) or normalize(found.get('unit')))
            semantic = (semantic_amount(found) == (quantity(gold['quantity']), unit(gold['unit'])) and checks['group'])
        details.append({'food': gold['food'], 'correct': checks, 'invented_amount': invented, 'source_content_correct': semantic})
    return {'correct_fields': sum(sum(row['correct'].values()) for row in details),
            'total_fields': 4 * len(expected),
            'exact_ingredients': sum(all(row['correct'].values()) for row in details),
            'expected_ingredients': len(expected), 'extra_ingredients': len(predicted) - len(used),
            'source_content_correct_ingredients': sum(row['source_content_correct'] for row in details),
            'invented_amounts': sum(row['invented_amount'] for row in details), 'details': details}


SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['ingredients'], 'properties': {
    'ingredients': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False,
        'required': ['food', 'quantity', 'unit', 'group'],
        'properties': {name: {'type': 'string'} for name in ('food', 'quantity', 'unit', 'group')}}}}}
PROMPT = ('画像に明記された材料を、順番どおり日本語で全件抽出してください。'
          'foodは材料名、quantityは数値・範囲・適量・少々など、unitはg・大さじなどの単位、'
          'groupは材料に付いた☆や★です。記号をfoodから分離してgroupに入れてください。'
          '分量記載なしの材料はquantityとunitを空文字にしてください。記載のない分量を推測しないでください。'
          '手順・料理名・人数を材料に含めないでください。指定スキーマのJSONだけを返してください。')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', nargs='+', default=['gemma3:4b', 'qwen3.5:0.8b', 'qwen3-vl:2b'])
    parser.add_argument('--base-url', default='http://127.0.0.1:11434')
    parser.add_argument('--output', default='backups/vision-model-comparison.json')
    parser.add_argument('--fixtures', default='tests/fixtures/vision-benchmark')
    parser.add_argument('--rescore', help='Rescore saved predictions without another model request')
    args = parser.parse_args()
    if args.rescore:
        report_path = Path(args.rescore)
        report = json.loads(report_path.read_text(encoding='utf-8'))
        cases = {case['id']: case for case in json.loads((Path(args.fixtures) / 'cases.json').read_text(encoding='utf-8'))}
        for model in report['models']:
            for case in model['cases']:
                if 'prediction' in case:
                    case.update(score(cases[case['id']]['expected'], case['prediction']))
        report['scoring_note'] = ('Source-content correctness accepts equivalent units/fractions and embedded quantity+unit; '
                                  'strict correct_fields additionally requires correct JSON field separation. '
                                  'Japanese soy-sauce orthographic variants are equivalent.')
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        return
    if urlsplit(args.base_url).hostname not in ('localhost', '127.0.0.1', '::1'):
        raise SystemExit('Benchmark only permits local AI endpoints')

    def api(path, payload=None):
        request = Request(args.base_url + path,
                          data=json.dumps(payload).encode('utf-8') if payload is not None else None,
                          headers={'Content-Type': 'application/json'})
        with urlopen(request, timeout=180) as response:
            return json.load(response)

    fixtures = Path(args.fixtures)
    cases = json.loads((fixtures / 'cases.json').read_text(encoding='utf-8'))
    report = {'protocol': 'OpenAI-compatible JSON schema; temperature=0; seed=7; reasoning_effort=none; max_tokens=1200',
              'limitations': 'Three synthetic Japanese images; one run per case. Not an Instagram end-to-end benchmark.',
              'models': []}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    for model in args.models:
        print(json.dumps({'model': model, 'stage': 'warmup'}), flush=True)
        started = time.perf_counter()
        api('/api/generate', {'model': model, 'keep_alive': '10m'})
        model_report = {'model': model, 'warmup_seconds': round(time.perf_counter() - started, 3), 'cases': []}
        report['models'].append(model_report)
        for case in cases:
            image = base64.b64encode((fixtures / (case['id'] + '.png')).read_bytes()).decode('ascii')
            payload = {'model': model, 'temperature': 0, 'seed': 7, 'max_tokens': 1200, 'reasoning_effort': 'none',
                       'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': PROMPT},
                          {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + image, 'detail': 'high'}}]}],
                       'response_format': {'type': 'json_schema', 'json_schema': {'name': 'ingredients', 'strict': True, 'schema': SCHEMA}}}
            started = time.perf_counter()
            row = {'id': case['id']}
            try:
                response = api('/v1/chat/completions', payload)
                row['seconds'] = round(time.perf_counter() - started, 3)
                choice = response['choices'][0]
                row.update(finish_reason=choice.get('finish_reason'), usage=response.get('usage'))
                row['prediction'] = json.loads(choice['message']['content'])
                row.update(score(case['expected'], row['prediction']))
            except Exception as exc:
                row.update(seconds=round(time.perf_counter() - started, 3), error=type(exc).__name__)
            model_report['cases'].append(row)
            model_report['runtime'] = [{'model': item.get('name'), 'vram_bytes': item.get('size_vram'),
                                        'size_bytes': item.get('size')} for item in api('/api/ps').get('models', [])]
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps({'model': model, **{k: v for k, v in row.items()
                              if k not in ('prediction', 'details')}}, ensure_ascii=False), flush=True)
    print('REPORT=' + str(output), flush=True)


if __name__ == '__main__':
    main()
