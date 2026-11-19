"""Deterministic teaching examples shared by the player and GIF export."""
from copy import deepcopy

TOPICS = {'list-insert': '单链表插入', 'list-delete': '单链表删除',
          'tree-preorder': '二叉树前序遍历', 'tree-inorder': '二叉树中序遍历',
          'tree-postorder': '二叉树后序遍历', 'bubble-sort': '冒泡排序'}


def recommended_topic(profile, diagnosis):
    text = str(profile) + str(diagnosis)
    if '排序' in text:
        return 'bubble-sort'
    if '树' in text or '递归' in text:
        return 'tree-preorder'
    return 'list-delete' if '删除' in text else 'list-insert'


def animation_trace(topic):
    if topic not in TOPICS:
        raise ValueError('Unknown animation topic')
    steps = []
    nodes, edges, output = [], [], []

    def record(text, line, active=(), stack=()):
        steps.append(deepcopy({'nodes': nodes, 'edges': edges, 'output': output,
                               'text': text, 'line': line, 'active': list(active), 'stack': list(stack)}))

    if topic.startswith('list-'):
        nodes = [{'id': k, 'label': label, 'x': x, 'y': y} for k, label, x, y in [
            ('head', 'head', 80, 140), ('a', '12', 240, 140),
            ('b', '27', 500, 140), ('c', '39', 680, 140), ('null', 'NULL', 840, 140)]]
        edges = [['head', 'a'], ['a', 'b'], ['b', 'c'], ['c', 'null']]
        if topic == 'list-insert':
            code = ['p = 节点12', 's = new Node(20)', 's->next = p->next', 'p->next = s']
            record('目标：在 12 后插入 20。先定位前驱 p。', 0, ['a'])
            nodes.append({'id': 's', 'label': '20 (s)', 'x': 365, 'y': 300})
            record('创建新节点 s。它尚未接入链表。', 1, ['s'])
            edges.append(['s', 'b'])
            record('先让 s->next 指向 27，保留原来的后继链。', 2, ['s', 'b'])
            edges.remove(['a', 'b']); edges.append(['a', 's'])
            output = ['12', '20', '27', '39']
            record('再让 p->next 指向 s。插入完成，后续节点没有丢失。', 3, ['a', 's'])
        else:
            code = ['p = 节点12', 'q = p->next', 'p->next = q->next', 'delete q']
            record('目标：删除 27。先定位它的前驱 p（12）。', 0, ['a'])
            record('用 q 保存待删除节点 27 的地址。', 1, ['b'])
            edges.remove(['a', 'b']); edges.append(['a', 'c'])
            next(n for n in nodes if n['id'] == 'b')['y'] = 300
            record('让 p->next 越过 q 指向 39。此时 q 尚未释放。', 2, ['a', 'c'])
            edges.remove(['b', 'c']); nodes = [n for n in nodes if n['id'] != 'b']
            output = ['12', '39']
            record('释放 q。必须先改指针，再释放节点，避免访问已释放内存。', 3, ['a', 'c'])
    elif topic.startswith('tree-'):
        nodes = [{'id': k, 'label': k, 'x': x, 'y': y} for k, x, y in [
            ('A', 460, 60), ('B', 260, 180), ('C', 680, 180), ('D', 150, 320), ('E', 360, 320)]]
        edges = [['A', 'B'], ['A', 'C'], ['B', 'D'], ['B', 'E']]
        children = {'A': ('B', 'C'), 'B': ('D', 'E'), 'C': (None, None), 'D': (None, None), 'E': (None, None)}
        operations = {'tree-preorder': ['visit', 'left', 'right'],
                      'tree-inorder': ['left', 'visit', 'right'],
                      'tree-postorder': ['left', 'right', 'visit']}[topic]
        labels = {'visit': 'visit(node)', 'left': 'traverse(node.left)', 'right': 'traverse(node.right)'}
        code = ['if node == NULL: return'] + [labels[op] for op in operations] + ['return']
        stack = []
        record('递归从根节点 A 开始。调用栈按左到右表示栈底到栈顶。', 0)

        def walk(node):
            stack.append(node)
            record(f'进入 {node}，压入调用栈。', 0, [node], stack)
            for line, operation in enumerate(operations, 1):
                if operation == 'visit':
                    output.append(node)
                    record(f'访问 {node}，追加到输出序列。', line, [node], stack)
                else:
                    child = children[node][0 if operation == 'left' else 1]
                    side = '左' if operation == 'left' else '右'
                    record(f'{node}：递归处理{side}子树。' if child else f'{node} 的{side}子树为空，立即返回。', line, [node], stack)
                    if child:
                        walk(child)
            stack.pop()
            record(f'{node} 处理完毕，返回上一层。', 4, [node], stack)
        walk('A')
        record('遍历完成，调用栈为空。比较三种遍历时，观察 visit 所在的位置。', 4)
    else:
        values = [5, 1, 4, 2, 8]
        code = ['for end = n-1 down to 1', '  swapped = false',
                '  for j = 0 to end-1', '    if a[j] > a[j+1]',
                '      swap(a[j], a[j+1]); swapped = true', '  if not swapped: break']

        def bars():
            return [{'id': str(i), 'label': str(v), 'x': 150 + i * 150, 'y': 260,
                     'height': v * 24} for i, v in enumerate(values)]
        nodes = bars()
        record('目标：升序排列。比较相邻元素，将较大值逐步交换到右侧。', 0)
        for end in range(len(values) - 1, 0, -1):
            swapped = False
            record(f'本轮处理下标 0 到 {end}。', 1)
            for j in range(end):
                record(f'比较 {values[j]} 与 {values[j+1]}。', 3, [str(j), str(j+1)])
                if values[j] > values[j+1]:
                    values[j], values[j+1] = values[j+1], values[j]
                    swapped = True
                    nodes = bars()
                    record('左侧更大，交换这两个相邻元素。', 4, [str(j), str(j+1)])
                else:
                    record('顺序正确，无需交换。', 3, [str(j), str(j+1)])
            record(f'本轮结束，下标 {end} 的值已就位。', 5, [str(end)])
            if not swapped:
                break
        output = list(map(str, values))
        record('排序完成：没有发生交换时，可以提前结束。', 5)
    return {'topic': topic, 'title': TOPICS[topic], 'code': code, 'steps': steps,
            'note': '固定小规模示例，用于理解算法步骤；不代表自动验证你的代码。'}
