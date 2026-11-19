"""Derive a reproducible learning profile from persisted, server-graded attempts."""
import json


def build_profile_evolution(rows):
    topics = {}
    timeline = []
    skipped = 0
    for source in sorted(rows, key=lambda row: row['id']):
        row = dict(source)
        try:
            result = json.loads(row.get('result_json') or 'null')
        except (ValueError, TypeError):
            result = None
        if not isinstance(result, dict) or not isinstance(result.get('answers'), list):
            skipped += 1
            continue
        grouped = {}
        correct = total = pending = 0
        for answer in result['answers']:
            if not isinstance(answer, dict):
                continue
            point = answer.get('knowledge_point')
            point = point.strip() if isinstance(point, str) and point.strip() else '未标注知识点'
            group = grouped.setdefault(point, {'correct': 0, 'total': 0, 'pending': 0})
            if answer.get('gradable') is True and isinstance(answer.get('is_correct'), bool):
                total += 1
                correct += int(answer['is_correct'])
                group['total'] += 1
                group['correct'] += int(answer['is_correct'])
            else:
                pending += 1
                group['pending'] += 1
        if not grouped:
            skipped += 1
            continue
        version = len(timeline) + 1
        changes = []
        for name, group in grouped.items():
            topic = topics.setdefault(name, {'name': name, 'rounds': 0, 'total': 0, 'correct': 0,
                                             'latest': None, 'latest_activity': None, 'delta': None,
                                             'previous': None, 'state': '待评估'})
            topic['rounds'] += 1
            topic['total'] += group['total']
            topic['correct'] += group['correct']
            observation = {**group, 'attempt_id': row['id'], 'plan_id': row.get('plan_id'),
                           'hint_level': result.get('hint_level'), 'purpose': result.get('purpose'),
                           'time': row.get('create_time'), 'version': version, 'practice_id': row.get('practice_id'),
                           'score': round(group['correct'] * 100 / group['total']) if group['total'] else None}
            topic['latest_activity'] = observation
            if not group['total']:
                changes.append(f'{name}：{group["pending"]} 题待人工核验')
                continue
            previous = topic['latest']
            # Compare only within the same saved question set; other plans can vary in difficulty.
            comparable = previous is not None and observation['plan_id'] is not None and previous['plan_id'] == observation['plan_id'] and previous.get('practice_id') == observation.get('practice_id')
            topic['previous'] = previous if comparable else None
            topic['delta'] = observation['score'] - previous['score'] if comparable else None
            topic['latest'] = observation
            topic['state'] = '仍需巩固' if group['correct'] < group['total'] else '本轮全对'
            if group['correct']==group['total'] and result.get('hint_level',0):
                topic['state'] = '提示后答对'
            if topic['delta'] is not None and topic['delta'] > 0:
                topic['state'] = '回练有进展'
            changes.append(f'{name}：答对 {group["correct"]}/{group["total"]} 题' + ('（查看提示后）' if result.get('hint_level',0) else ''))
        timeline.append({'version': version, 'attempt_id': row['id'], 'plan_id': row.get('plan_id'),
                         'time': row.get('create_time'), 'correct': correct, 'total': total, 'pending': pending,
                         'score': round(correct * 100 / total) if total else None, 'practice_id': row.get('practice_id'), 'changes': changes})
    ordered = sorted(topics.values(), key=lambda item: (
        0 if item['latest'] and item['latest']['correct'] < item['latest']['total'] else 1,
        -item['latest_activity']['attempt_id'], item['name']))
    return {'version': len(timeline), 'topics': ordered, 'latest': timeline[-1] if timeline else None,
            'timeline': list(reversed(timeline[-8:])), 'legacy_attempts': skipped,
            'review_points': [item['name'] for item in ordered if item['latest'] and item['latest']['correct'] < item['latest']['total']]}
