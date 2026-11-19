"""Guided C exercises share the independent exercise's interface and judging contract."""
from copy import deepcopy

from .programming_questions import builtin_questions, normalize_programming_question


_COMPLETION = {
    'list-insert': {
        'goal': '保留已提供的边界检查和前驱定位，补全申请内存与连接节点的部分。',
        'steps': ['读懂 prev 在循环结束时指向哪个节点。', '用 malloc 申请新节点，处理申请失败并写入 value。',
                  '先连接新节点的 next，再更新前驱的 next；成功返回 1。'],
        'function': '''int list_insert(Node *head, size_t pos, int value) {
    if (head == NULL || pos == 0) return 0;
    Node *prev = head;
    for (size_t i = 1; i < pos; ++i) {
        if (prev->next == NULL) return 0;
        prev = prev->next;
    }
    /* TODO 1: 申请新节点，处理失败并设置 data。 */
    /* TODO 2: 按正确顺序连接新节点和前驱。 */
    /* TODO 3: 将下面的占位返回值改为成功路径的返回值。 */
    return 0;
}''',
    },
    'list-delete': {
        'goal': '已完成前驱定位和目标节点检查，补全保存被删值、断链与释放内存。',
        'steps': ['removed 非 NULL 时保存目标节点的数据。', '让前驱绕过目标节点，连接到其后继。',
                  '释放目标节点并返回成功；不要在释放之后读取该节点。'],
        'function': '''int list_delete(Node *head, size_t pos, int *removed) {
    if (head == NULL || pos == 0) return 0;
    Node *prev = head;
    for (size_t i = 1; i < pos; ++i) {
        if (prev->next == NULL) return 0;
        prev = prev->next;
    }
    Node *target = prev->next;
    if (target == NULL) return 0;
    /* TODO 1: 如果需要，保存目标节点的数据。 */
    /* TODO 2: 连接前驱和目标的后继。 */
    /* TODO 3: 释放目标节点，并替换占位返回值。 */
    return 0;
}''',
    },
    'tree-postorder': {
        'goal': '保留空树和空回调的处理，按后序顺序补全三步操作。',
        'steps': ['递归处理左子树。', '递归处理右子树。', '左右子树处理完后，通过 visit 访问当前节点。'],
        'function': '''void postorder(const TreeNode *root, void (*visit)(int)) {
    if (root == NULL || visit == NULL) return;
    /* TODO 1: 递归处理左子树。 */
    /* TODO 2: 递归处理右子树。 */
    /* TODO 3: 访问当前节点。 */
}''',
    },
    'bubble-sort': {
        'goal': '保留循环边界和提前退出逻辑，补全相邻逆序元素的交换与标记更新。',
        'steps': ['确定 a[j] 和 a[j+1] 满足什么条件时需要交换。', '使用一个临时变量交换，保留重复值。',
                  '发生交换时更新 swapped，保证无交换才提前退出。'],
        'function': '''void bubble_sort(int *a, size_t n) {
    if (a == NULL || n < 2) return;
    for (size_t end = n - 1; end > 0; --end) {
        int swapped = 0;
        for (size_t j = 0; j < end; ++j) {
            if (a[j] > a[j + 1]) {
                /* TODO 1: 交换两个相邻元素。 */
                /* TODO 2: 标记本轮发生过交换。 */
            }
        }
        if (!swapped) break;
    }
}''',
    },
}


_DEBUG = {
    'list-insert': {
        'goal': '这份代码能够编译，但前驱定位有边界错误。请先手动追踪位置 1、2 和表尾，再修复。',
        'steps': ['给链表 [10,20,30] 在位置 2 插入 15，写出期望结果。',
                  '数清从头结点到插入位置前驱需要移动几次。', '修复循环边界，验证头插、尾插、越界和空表。'],
        'old': 'for (size_t i = 1; i < pos; ++i)',
        'new': 'for (size_t i = 1; i + 1 < pos; ++i)',
    },
    'list-delete': {
        'goal': '这份代码错误地拒绝了某些合法删除。请用只有一个节点和删除尾节点的情况定位问题。',
        'steps': ['删除单节点链表的位置 1，期望返回成功且保留头结点。',
                  '区分“目标不存在”和“目标没有后继”。', '修复判断，验证首节点、尾节点及越界位置。'],
        'old': 'if (target == NULL) return 0;',
        'new': 'if (target == NULL || target->next == NULL) return 0;',
    },
    'tree-postorder': {
        'goal': '这份代码会遍历所有节点，但访问顺序不符合后序要求。请追踪示例树并修复。',
        'steps': ['画出根为 1、左右孩子为 2 和 3 的树，列出期望访问顺序。',
                  '比较当前 visit 调用发生在两次递归之前还是之后。', '修复顺序，验证单节点、单边树和空树。'],
        'old': '    postorder(root->left, visit);\n    postorder(root->right, visit);\n    visit(root->data);',
        'new': '    visit(root->data);\n    postorder(root->left, visit);\n    postorder(root->right, visit);',
    },
    'bubble-sort': {
        'goal': '这份代码可能漏掉相邻元素的比较。请从只有两个逆序元素的数组开始定位边界错误。',
        'steps': ['先追踪 [2,1]，确认首轮应进行多少次比较。',
                  '检查内层循环是否比较到了本轮最后一对相邻元素。', '修复边界，验证逆序、已有序、负数和重复值。'],
        'old': 'for (size_t j = 0; j < end; ++j)',
        'new': 'for (size_t j = 0; j + 1 < end; ++j)',
    },
}


def staged_questions():
    questions = []
    for independent in builtin_questions():
        topic = independent['topic_id']
        function_name = {'list-insert': 'int list_insert(', 'list-delete': 'int list_delete(',
                         'tree-postorder': 'void postorder(', 'bubble-sort': 'void bubble_sort('}[topic]
        prefix = independent['answer'].split(function_name, 1)[0]
        for stage, guidance in [('completion', _COMPLETION[topic]), ('debug', _DEBUG[topic])]:
            item = deepcopy(independent)
            label = '补全代码' if stage == 'completion' else '找错改错'
            item['title'] = f"{label} · {independent['title']}"
            item['question'] = f"{guidance['goal']}\n\n函数契约：{independent['question']}"
            item['requirements'] = [f"第 {index + 1} 步：{step}" for index, step in enumerate(guidance['steps'])] + independent['requirements']
            if stage == 'completion':
                item['starter_code'] = prefix + guidance['function']
            else:
                if independent['answer'].count(guidance['old']) != 1:
                    raise ValueError(f'Cannot construct debug exercise for {topic}')
                item['starter_code'] = independent['answer'].replace(guidance['old'], guidance['new'], 1)
            item['analysis'] = guidance['goal'] + '\n\n' + independent['analysis']
            questions.append(normalize_programming_question(item, f'training:{topic}:{stage}', '分阶段训练题'))
    return questions
