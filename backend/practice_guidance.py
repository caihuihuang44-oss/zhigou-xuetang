"""Deterministic, cause-specific practice for the verified question families.

This module never calls a model or reads stored student data. Unknown topics keep
their original question, and every generated choice is checked by the real grader.
"""
from copy import deepcopy
from itertools import permutations
import random
import re

from fastapi import HTTPException

from .quiz_service import grade_question


REASONS = {
    '概念不清': ('concept', '概念辨析'),
    '代码看不懂': ('trace', '代码追踪'),
    '粗心': ('check', '边界与条件核对'),
    '不确定': ('review', '综合复练'),
}
ORDERS = {'前序': ('root', 'left', 'right'),
          '中序': ('left', 'root', 'right'),
          '后序': ('left', 'right', 'root')}
MODE_TITLES = {mode: title for mode, title in REASONS.values()}


def _family(original):
    """Require enough evidence to retain the original operation and tree order."""
    point = str(original.get('knowledge_point') or '')
    stem = str(original.get('question') or original.get('title') or '')
    text = point + ' ' + stem
    if '链表' in text:
        if any(word in text for word in ('双向', '循环', '静态链表', '反转', '逆置', '归并', '合并')):
            return None
        operations = [word for word in ('插入', '删除') if word in stem]
        if len(operations) != 1:
            operations = [word for word in ('插入', '删除') if word in point]
        if operations:
            return 'list-delete' if operations == ['删除'] else 'list-insert'
    if '树' in text and '遍历' in text:
        if any(word in text for word in ('层序', '线索', '多叉', '重建', '还原', '构造', '森林')):
            return None
        # A generic tree or graph must not silently become a binary tree.
        if '二叉' not in text:
            return None
        orders = [order for order in ORDERS if order in point]
        if len(orders) != 1:
            orders = [order for order in ORDERS if order in stem]
        return 'tree-' + (orders[0] if len(orders) == 1 else 'any')
    if '冒泡' in text:
        # The generators describe ascending, left-to-right passes only.
        if any(word in text for word in ('降序', '从右到左', '右向左', '双向冒泡', '鸡尾酒')):
            return None
        return 'bubble-sort'
    return None


def _guidance(question, mode, title, goal, steps, hints):
    question['training'] = {'mode': mode, 'title': title, 'goal': goal, 'steps': steps}
    question['hints'] = hints
    return question


def _validated(question, rng):
    options = question.get('options', [])
    if (not isinstance(options, list) or len(options) != 4 or not all(isinstance(item, str) for item in options)
            or len(set(options)) != 4 or options.count(question.get('answer')) != 1):
        raise HTTPException(500, '专项题校验失败，请稍后重试')
    rng.shuffle(options)
    for index, option in enumerate(options):
        expected = option == question['answer']
        if (grade_question(question, option, 0)['is_correct'] is not expected
                or grade_question(question, chr(65 + index), 0)['is_correct'] is not expected):
            raise HTTPException(500, '专项题校验失败，请稍后重试')
    return question


def _sequence_choices(correct, values, rng, separator):
    """Sample distinct permutations without an unbounded rejection loop."""
    alternatives = sorted({separator.join(map(str, item)) for item in permutations(values)} - {correct})
    return [correct] + rng.sample(alternatives, 3)


def _list_question(question, rng, deleting, mode):
    a, b, c = rng.sample(range(10, 90), 3)
    operation = '删除' if deleting else '插入'
    initial = f'p({a}) → q({b}) → r({c}) → NULL' if deleting else f'p({a}) → t({b}) → NULL，另有新节点 s({c})'
    if mode == 'concept':
        if deleting:
            question.update(
                question=f'单链表为 {initial}。删除 q 时，“修改链接”与“释放 q”的作用有什么区别？请选择正确说法。',
                options=['修改 p 的后继让链表绕过 q；释放 q 回收该节点占用的内存。',
                         '只释放 q，p 的后继就会自动改为 r。',
                         '只把局部变量 q 改为 r，就等于从链表删除原 q。',
                         '先释放 q，再读取 q 的后继，仍然可以安全地保留 r。'],
                answer='修改 p 的后继让链表绕过 q；释放 q 回收该节点占用的内存。',
                analysis=f'链接决定哪些节点可从 p 到达，free 只回收内存。应先令 p->next = q->next，再 free(q)，保留 {a} → {c}。')
            hints = [f'区分 p({a}) 内部保存的 next 和局部变量 q：改变其中一个，会不会自动改变另一个？',
                     f'检查选项是否在释放 q({b}) 后还访问它的字段；释放内存不会自动修复 p 中的链接。']
        else:
            question.update(
                question=f'单链表为 {initial}。要把 s 插到 p 与 t 之间，哪项正确区分了“保存原后继”和“改变 p 的后继”？',
                options=['先让 s 的 next 保存 t，再把 p 的 next 改为 s。',
                         '先把 p 的 next 改为 s，再从 p 的 next 取得原来的 t。',
                         '只把局部变量 p 改为 s，原链表就会自动接上 s。',
                         '让 s 的 next 指向 p，p 与 t 之间就已经插入了 s。'],
                answer='先让 s 的 next 保存 t，再把 p 的 next 改为 s。',
                analysis=f'覆盖 p->next 之前要保存原后继 t，否则从该字段只能取到新值 s。正确连接为 {a} → {c} → {b}。')
            hints = [f'把 p({a}) 的 next 看成一个只保存一个地址的格子，改写后其中的旧地址还在吗？',
                     f'画出 t({b}) 与 s({c}) 两个不同节点，检查每项是否把“变量指向”误当成“节点之间的链接”。']
        steps = [f'画出初始链：{initial}。', '分别解释链接字段、局部指针和内存释放的作用。', '逐项检查是否保留了应保留的节点。']
    elif mode == 'trace':
        if deleting:
            links = {'p': 'q', 'q': 'r', 'r': None}
            links['p'] = links['q']
            del links['q']
            labels = {'p': a, 'r': c}
            node, result = 'p', []
            while node is not None:
                result.append(labels[node])
                node = links[node]
            correct = ' → '.join(map(str, result)) + ' → NULL'
            code = 'p->next = q->next;\nfree(q);\nq = NULL;'
            options = [correct, f'{a} → {b} → {c} → NULL', f'{a} → NULL', f'{c} → {a} → NULL']
            hints = [f'第一行读取的是 q({b}) 的 next，再把读取结果写入 p({a}) 的 next。先单独更新这一个字段。',
                     '执行 q = NULL 只改变局部变量 q；沿链表走时读取的是节点的 next 字段。']
        else:
            links = {'p': 't', 't': None, 's': None}
            links['s'] = links['p']
            links['p'] = 's'
            labels = {'p': a, 't': b, 's': c}
            node, result = 'p', []
            while node is not None:
                result.append(labels[node])
                node = links[node]
            correct = ' → '.join(map(str, result)) + ' → NULL'
            code = 's->next = p->next;\np->next = s;'
            options = [correct, f'{a} → {b} → {c} → NULL', f'{a} → {c} → {c} → …（自环）', f'{a} → {b} → NULL']
            hints = [f'在第一行执行前，p({a}) 的 next 保存哪个节点的地址？执行后只更新 s({c}) 的 next。',
                     '第二行覆盖一个字段，不会重新执行第一行。记录两行各自执行后的箭头，再从 p 出发。']
        question.update(question=f'单链表初始状态：{initial}。按顺序执行下面用于{operation}节点的 C 代码后，从 p 沿 next 访问到的序列是什么？\n```c\n{code}\n```',
                        options=options, answer=correct,
                        analysis=f'逐行更新 next 指针，{operation}后的可达序列是 {correct}。')
        steps = [f'画出初始链：{initial}。', '为每行代码各画一张指针变化图。', '从 p 开始沿更新后的 next 读取节点。']
    else:
        if deleting:
            correct = 'p != NULL && p->next != NULL'
            condition = 'Node *q = p->next;\n    p->next = q->next;\n    free(q);'
            question.update(question=f'从单链表删除 p 的后继。p 可能为空，后继也可能是末节点（例如 {a} → {b} → NULL）。在 C 中使用短路求值，要避免空指针访问并允许删除末节点，if 条件应为哪一项？\n```c\nif (/* 条件 */) {{\n    {condition}\n}}\n```',
                            options=[correct, 'p != NULL', 'p->next != NULL', 'p != NULL && p->next != NULL && p->next->next != NULL'],
                            answer=correct, analysis='必须先确认 p 存在，再确认要删除的后继存在。被删节点的 next 可以为 NULL，否则会错误地禁止删除末节点。')
            hints = ['逐一代入 p 为空、p 无后继、p 的后继为末节点三种情况；注意 && 从左到右短路求值。',
                     f'在 {a} → {b} → NULL 中，值为 {b} 的末节点存在，但它的 next 为空；不要把这两件事混为一谈。']
        else:
            correct = 'p != NULL'
            question.update(question=f'把已分配且尚未入链的新节点 s({c}) 插到 p 后面。p 可能为空，也可能是末节点（例如 p({a}) → NULL）。要保证下面的 C 代码安全，同时允许尾部插入，if 条件应为哪一项？\n```c\nif (/* 条件 */) {{\n    s->next = p->next;\n    p->next = s;\n}}\n```',
                            options=[correct, 'p != NULL && p->next != NULL', 'p->next != NULL', 'p == NULL'],
                            answer=correct, analysis='s 已保证有效，访问 p->next 只要求 p 本身有效。p->next 为 NULL 时仍可插入，此时 s 成为新的末节点。')
            hints = [f'分别代入 p 为空、p({a}) 为末节点两种情况，检查条件本身和条件内代码是否安全。',
                     f's({c}) 已保证有效。区分“访问一个节点的 next 字段”和“访问 next 指向的节点”所需的条件。']
        steps = ['圈出题目保证成立的前提。', '分别代入空指针、末节点和普通节点。', '检查条件既避免非法访问，也没有排除合法操作。']
    return _guidance(question, mode, MODE_TITLES[mode],
                     f'掌握单链表{operation}中的' + {'concept': '指针含义与连接关系', 'trace': '逐行指针变化', 'check': '空指针与末节点条件'}[mode],
                     steps, hints)


def _walk(tree, node, order):
    if node is None:
        return []
    left, right = tree[node]
    parts = {'root': [node], 'left': _walk(tree, left, order), 'right': _walk(tree, right, order)}
    return [label for part in ORDERS[order] for label in parts[part]]


def _tree_question(question, rng, order, mode):
    root, left, right, ll, lr = rng.sample(list('ABCDEFGHJKLMNPQRSTUVWXYZ'), 5)
    tree = {root: (left, right), left: (ll, lr), right: (None, None), ll: (None, None), lr: (None, None)}
    description = f'根为 {root}，左右孩子分别为 {left}、{right}；{left} 的左右孩子分别为 {ll}、{lr}，其他节点都是叶子'
    if mode == 'concept':
        statements = {'前序': '先访问根节点，再遍历左子树，最后遍历右子树。',
                      '中序': '先遍历左子树，再访问根节点，最后遍历右子树。',
                      '后序': '先遍历左子树，再遍历右子树，最后访问根节点。'}
        question.update(question=f'二叉树{description}。要做{order}遍历，哪项正确描述了每个子树中“访问根”与“递归遍历左右子树”的关系？',
                        options=list(statements.values()) + ['先访问同一层的全部节点，再进入下一层。'],
                        answer=statements[order], analysis=f'{order}规则是：{statements[order]}对子树递归应用后得到 {"".join(_walk(tree, root, order))}。')
        hints = [f'先只看根 {root} 与它的两棵子树：判断访问根在遍历左、右子树的哪个阶段。',
                 f'把 {left} 当成新的子树根，检查选项能否用同一条规则处理它；不要把按层访问与递归访问混淆。']
        steps = [f'在树图中圈出根 {root} 和子树根 {left}。', f'回忆{order}名称与“访问根的时机”的对应关系。', '核对同一规则是否适用于每一棵子树。']
    else:
        if mode == 'check':
            tree = {root: (None, right), right: (left, None), left: (None, None)}
            description = f'根为 {root}，它没有左孩子、只有右孩子 {right}；{right} 只有左孩子 {left}；{left} 是叶子'
            prompt = f'二叉树{description}。空子树不输出任何符号。它的{order}遍历序列是什么？'
            hints = [f'{root} 的左孩子为空时，这次递归直接返回，不会输出 NULL，也不会结束整个遍历。',
                     f'分别检查 {root} 的右子树和 {right} 的左子树；单侧孩子仍须遵守{order}的访问顺序。']
            steps = [f'画出 {root}、{right}、{left} 之间的单侧连接。', '明确标记所有空孩子，遇到空孩子只返回当前调用。', f'按{order}规则记录每个实际节点，检查是否恰好各出现一次。']
        else:
            actions = {'root': 'output.append(node)', 'left': 'visit(tree[node][0])', 'right': 'visit(tree[node][1])'}
            body = '\n'.join('    ' + actions[part] for part in ORDERS[order])
            code = f'def visit(node):\n    if node is None:\n        return\n{body}\n\noutput = []\nvisit("{root}")'
            prompt = f'二叉树{description}，tree[node] 保存（左孩子，右孩子），空孩子为 None。追踪下面的{order}遍历 Python 代码，output 中的完整节点序列是什么？\n```python\n{code}\n```'
            hints = [f'从 visit("{root}") 开始，将每次调用中的 node 和返回位置记下来；只有 output.append 才产生输出。',
                     f'处理子树根 {left} 时，把它当成一次独立调用；子调用结束后，要回到父调用尚未执行的下一行。']
            steps = [f'为 visit("{root}") 建立第一层调用记录。', '逐行追踪调用与返回，只在 append 时记录节点。', '将输出与四个选项逐字符核对。']
        correct = ''.join(_walk(tree, root, order))
        question.update(question=prompt, options=_sequence_choices(correct, list(tree), rng, ''), answer=correct,
                        analysis=f'按{order}规则递归访问，空子树直接返回。输出依次为 {correct}。')
    return _guidance(question, mode, MODE_TITLES[mode],
                     f'掌握二叉树{order}遍历的' + {'concept': '根访问时机', 'trace': '调用与返回过程', 'check': '空子树处理'}[mode], steps, hints)


def _bubble_pass(values, comparisons):
    result = values[:]
    for index in range(comparisons):
        if result[index] > result[index + 1]:
            result[index], result[index + 1] = result[index + 1], result[index]
    return result


def _bubble_question(question, rng, mode):
    values = rng.sample(range(1, 30), 5)
    if mode == 'concept':
        values.sort(reverse=True)
        correct = '本轮参与比较的最大值一定移动到最右端。'
        question.update(question=f'对数组 {values} 做升序冒泡排序，每轮从左向右比较相邻元素，左边较大时交换。对于任意初始数组，完整第一轮后一定成立的是哪一项？',
                        options=[correct, '最小值一定移动到最左端。', '所有元素一定已经升序排列。', '每个元素一定只参与一次比较。'],
                        answer=correct, analysis=f'较大元素继续参加右侧下一次比较，完整一轮把最大值移到最右端。例如题中数组一轮后为 {_bubble_pass(values, len(values) - 1)}，其余部分不保证有序。')
        hints = [f'先想象 {values[0]} 与 {values[1]} 比较后，右边那个位置中的元素是否还会参加下一次比较。',
                 '区分“某一个位置已经确定”与“整个数组已经排好序”，再检查选项中的“一定”。']
        steps = [f'从数组 {values} 的第一对相邻元素开始。', '跟踪较大元素如何继续参与下一次比较。', '检查每个结论是否对任意初始数组都成立。']
    elif mode == 'trace':
        comparisons = 2
        correct = ', '.join(map(str, _bubble_pass(values, comparisons)))
        question.update(question=f'升序冒泡排序的前两次相邻比较如下。执行这段 Python 代码后，a 的完整内容是什么？\n```python\na = {values}\nfor i in range(2):\n    if a[i] > a[i + 1]:\n        a[i], a[i + 1] = a[i + 1], a[i]\n```',
                        options=_sequence_choices(correct, values, rng, ', '), answer=correct,
                        analysis=f'依次执行 i=0 和 i=1 的比较，每次使用更新后的数组。两次比较后为 [{correct}]；代码还没有执行完整第一轮。')
        hints = [f'先只比较初始的 a[0]={values[0]} 与 a[1]={values[1]}，将第一步结束后的整个数组写下来。',
                 '第二次比较使用第一步更新后的 a[1]。range(2) 结束后立即停止，不要继续完成整轮或整个排序。']
        steps = ['抄写代码中的初始数组，并在每个元素上方标出下标。', '分别列出 i=0、i=1 时的相邻元素与条件结果。', '每次比较后更新数组，两次之后读取完整状态。']
    else:
        correct = 'len(a) - 1'
        question.update(question=f'数组 a = {values}，长度至少为 2。升序冒泡排序要从左向右恰好比较完整一轮相邻元素，既不越界也不漏掉最后一对。Python 代码中 range 的参数应填哪项？\n```python\nfor i in range(/* 参数 */):\n    if a[i] > a[i + 1]:\n        a[i], a[i + 1] = a[i + 1], a[i]\n```',
                        options=[correct, 'len(a)', 'len(a) - 2', 'len(a) + 1'], answer=correct,
                        analysis=f'长度为 {len(values)} 时合法下标为 0 到 {len(values) - 1}。每次还访问 i+1，所以 i 最大为 {len(values) - 2}，range 参数应为 len(a)-1。一轮结果为 {_bubble_pass(values, len(values) - 1)}。')
        hints = [f'先标出 {values} 的所有合法下标。代码每次同时访问 i 与 i+1，应一起检查。',
                 'range 的上界不包含在循环中。分别检查第一次和最后一次比较，并确认最后两个元素确实被比较。']
        steps = ['列出数组的合法下标。', '用最后一对相邻元素检查 i 与 i+1。', '把每个候选上界代入 range，检查是否越界或漏比较。']
    return _guidance(question, mode, MODE_TITLES[mode],
                     '掌握升序冒泡排序的' + {'concept': '每轮不变性质', 'trace': '数组逐步变化', 'check': '相邻比较下标范围'}[mode], steps, hints)


def _review_guidance(question, family):
    """Describe the actual factory question without revealing its stored solution."""
    stem = str(question.get('question') or question.get('title') or '')
    if family.startswith('list-'):
        deleting = family == 'list-delete'
        goal = '复盘单链表删除的改链与释放顺序' if deleting else '复盘单链表插入时的后继保存顺序'
        data = '、'.join(re.findall(r'\d+', stem)[:3])
        hints = [f'先画出题干中涉及值 {data} 的节点，并在每个 next 字段写出当前指向。' if data else '先按题干画出每个节点及其 next 指向。',
                 '逐项检查是否在释放节点后读取其字段。' if deleting else '逐项检查改写 p 的后继后，是否还把新值误当成原来的后继。']
    elif family.startswith('tree-'):
        order = next((item for item in ORDERS if item in stem), '指定顺序')
        root_match = re.search(r'根(?:节点)?为\s*([A-Z])', stem)
        root = root_match.group(1) if root_match else '题干中的根'
        goal = f'复盘二叉树{order}遍历的递归顺序'
        hints = [f'从 {root} 开始画树，并标清左右孩子；按题干指定的{order}规则访问。',
                 '把每棵子树单独处理，检查每个节点是否恰好出现一次。']
    else:
        match = re.search(r'\[[\d,\s]+\]', stem)
        data = match.group(0) if match else '题干数组'
        goal = '复盘升序冒泡排序完整一轮的相邻比较'
        hints = [f'抄写初始数组 {data}，每次比较后立即更新数组，再进行下一次比较。',
                 '注意题目要求停止在哪一轮或哪一步；一轮结束不等于整个排序完成。']
    return _guidance(question, 'review', '综合复练', goal,
                     ['标出题干的初始数据和所求结果。', '写出当前使用的规则，再逐步推演。', '先独立作答；需要时逐条查看提示。'], hints)


def targeted_question(original, seed, reason, variant_factory):
    """Return ``(question, kind)`` without mutating the source question.

    ``variant_factory(original, seed)`` is called only for supported questions
    whose reason is 不确定. Guidance fields are safe to expose before submission;
    ``answer`` and ``analysis`` remain subject to the caller's usual redaction.
    """
    if reason not in REASONS:
        raise ValueError('不支持的错因')
    family = _family(original)
    if family is None:
        question = deepcopy(original)
        point = str(original.get('knowledge_point') or '本题知识点')
        mode, title = REASONS[reason]
        return _guidance(question, mode, title + ' · 原题复练', f'围绕{point}复盘原题',
                         ['重新标出原题的已知条件与问题。', '针对所选错因写出自己的推理过程。', '提交后对照原题解析定位第一处偏差。'],
                         [f'先用自己的话说明原题中“{point}”涉及的规则，并核对每个已知条件。',
                          {'concept': '逐项区分容易混淆的概念，找出它们各自适用的条件。',
                           'trace': '如果题中有代码或步骤，记录每一步执行前后的状态；否则先将解题过程拆成小步骤。',
                           'check': '重新核对题目限定的范围、边界以及是否包含“至少”“至多”等条件。',
                           'review': '把最没有把握的一步单独列出，再根据题干检查这一步的依据。'}[mode]]), '原题复练'
    rng = random.Random(seed)
    mode, _ = REASONS[reason]
    if mode == 'review':
        factory_source = deepcopy(original)
        # The legacy factory reads only knowledge_point; make a more precise
        # operation/order found in the original stem explicit for that factory.
        factory_source['knowledge_point'] = ({'list-insert': '单链表插入', 'list-delete': '单链表删除',
                                              'bubble-sort': '冒泡排序'}.get(family)
                                             or '二叉树' + ('' if family == 'tree-any' else family[5:]) + '遍历')
        generated, kind = variant_factory(factory_source, seed)
        question = deepcopy(generated)
        question['knowledge_point'] = str(original.get('knowledge_point') or '')
        if kind == '原题复练':
            # A caller may support fewer generators than this module does.
            return _review_guidance(question, family), kind
        return _review_guidance(_validated(question, rng), family), kind
    question = {'type': '选择题', 'knowledge_point': str(original.get('knowledge_point') or ''), 'difficulty': '巩固'}
    if family.startswith('list-'):
        question = _list_question(question, rng, family == 'list-delete', mode)
    elif family.startswith('tree-'):
        order = family[5:]
        question = _tree_question(question, rng, rng.choice(list(ORDERS)) if order == 'any' else order, mode)
    else:
        question = _bubble_question(question, rng, mode)
    return _validated(question, rng), '规则校验变式'
