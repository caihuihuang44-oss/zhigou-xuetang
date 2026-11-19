"""Structured C exercises; only trusted catalog IDs map to isolated execution test suites."""
from copy import deepcopy
import re


_TOPICS = {'list-insert', 'list-delete', 'tree-postorder', 'bubble-sort'}
_STAGES = {'completion': ('补全代码', 1), 'debug': ('找错改错', 2), 'implementation': ('独立实现', 3)}


def curriculum_metadata(question_id):
    """Only server catalog IDs can acquire executable judge mappings or stage labels."""
    parts = str(question_id).split(':')
    if len(parts) == 2 and parts[0] == 'builtin' and parts[1] in _TOPICS:
        topic, stage = parts[1], 'implementation'
    elif len(parts) == 3 and parts[0] == 'training' and parts[1] in _TOPICS and parts[2] in ('completion', 'debug'):
        topic, stage = parts[1], parts[2]
    else:
        return {}
    label, order = _STAGES[stage]
    return {'topic_id': topic, 'stage': stage, 'stage_label': label, 'stage_order': order, 'judge_key': topic}


def _text(value, default=''):
    return value.strip() if isinstance(value, str) and value.strip() else default


def _code(value):
    value = _text(value)
    match = re.fullmatch(r'```[^\n]*\n(.*?)\n?```', value, re.DOTALL)
    return match.group(1).strip() if match else value


def _lines(value):
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def is_programming_question(question):
    if not isinstance(question, dict):
        return False
    kind = _text(question.get('type')).lower()
    return kind in {'编程题', '编程', '代码题', '代码实现题', '程序设计题', 'coding', 'code', 'programming'}


def normalize_programming_question(question, question_id, source='当前方案'):
    """Keep only supplied exercise material; old questions need not invent templates or examples."""
    question = question if isinstance(question, dict) else {}
    point = _text(question.get('knowledge_point'), '数据结构')
    examples = []
    raw_examples = question.get('examples')
    if isinstance(raw_examples, list):
        for example in raw_examples:
            if not isinstance(example, dict) or 'input' not in example or 'output' not in example:
                continue
            if not isinstance(example['input'], (str, int, float)) or not isinstance(example['output'], (str, int, float)):
                continue
            examples.append({
                'input': str(example['input']).strip(),
                'output': str(example['output']).strip(),
                'explanation': _text(example.get('explanation')),
            })
    return {
        'id': str(question_id),
        'title': _text(question.get('title'), f'{point} · 编程练习'),
        'type': '编程题',
        'language': _text(question.get('language'), 'C'),
        'question': _text(question.get('question')),
        'knowledge_point': point,
        'difficulty': _text(question.get('difficulty'), '待确认'),
        'starter_code': _code(question.get('starter_code')),
        'requirements': _lines(question.get('requirements')),
        'examples': examples,
        'checklist': _lines(question.get('checklist')),
        'answer': _code(question.get('answer')),
        'analysis': _text(question.get('analysis')),
        'source': _text(source, '当前方案'),
        'options': [],
        **curriculum_metadata(question_id),
    }


_LIST_TYPE = '''#include <stddef.h>
#include <stdlib.h>

typedef struct Node {
    int data;
    struct Node *next;
} Node;
'''

_TREE_TYPE = '''#include <stddef.h>

typedef struct TreeNode {
    int data;
    struct TreeNode *left;
    struct TreeNode *right;
} TreeNode;
'''

_QUESTIONS = [
    {
        'id': 'builtin:list-insert',
        'title': '单链表：按位置插入节点',
        'type': '编程题', 'language': 'C', 'knowledge_point': '单链表插入', 'difficulty': '中等',
        'question': '实现 int list_insert(Node *head, size_t pos, int value)。head 指向带头结点的单链表，头结点不存放有效数据。位置从 1 开始：长度为 n 时，合法位置为 1 至 n+1。成功返回 1，失败返回 0；失败时保持原链表不变。不需要编写 main 或读取标准输入。',
        'starter_code': _LIST_TYPE + '''
int list_insert(Node *head, size_t pos, int value) {
    /* TODO：校验位置，找到前驱，申请并连接新节点。 */
    return 0;
}
''',
        'requirements': [
            'head 为 NULL、pos 为 0、pos 大于 n+1 或内存申请失败时，返回 0。',
            '使用 malloc 创建新节点；先设置新节点的 next，再修改前驱的 next。',
            '支持空链表插入、表头插入、表尾插入及重复值；不修改头结点的数据。',
            '链表无环，各节点可读写；最多扫描一次链表，额外空间为一个节点。',
        ],
        'examples': [
            {'input': '有效数据 [10, 20, 30]；pos=2，value=15', 'output': '返回 1；有效数据 [10, 15, 20, 30]', 'explanation': '示例描述函数参数和调用结果，不是标准输入输出。插入后原第 2 个元素后移。'},
            {'input': '有效数据 []；pos=1，value=7', 'output': '返回 1；有效数据 [7]', 'explanation': '空链表仍有头结点，head->next 初始为 NULL。'},
            {'input': '有效数据 [10]；pos=3，value=7', 'output': '返回 0；有效数据 [10]', 'explanation': '长度为 1 的链表只允许在位置 1 或 2 插入。'},
        ],
        'checklist': ['是否区分头结点与第 1 个数据节点？', '非法位置或 malloc 失败时，原链表是否保持不变？', '是否检查空表、头插、尾插和重复值？'],
        'answer': _LIST_TYPE + '''
int list_insert(Node *head, size_t pos, int value) {
    if (head == NULL || pos == 0) return 0;
    Node *prev = head;
    for (size_t i = 1; i < pos; ++i) {
        if (prev->next == NULL) return 0;
        prev = prev->next;
    }
    Node *node = malloc(sizeof *node);
    if (node == NULL) return 0;
    node->data = value;
    node->next = prev->next;
    prev->next = node;
    return 1;
}
''',
        'analysis': '从头结点走 pos-1 步找到前驱；途中遇到链尾说明位置越界。确认位置后再申请内存，申请成功才修改链表。先连接新节点到原后继，再连接前驱到新节点。时间复杂度 O(n)，额外空间 O(1)。',
    },
    {
        'id': 'builtin:list-delete',
        'title': '单链表：删除指定位置的节点',
        'type': '编程题', 'language': 'C', 'knowledge_point': '单链表删除', 'difficulty': '中等',
        'question': '实现 int list_delete(Node *head, size_t pos, int *removed)。head 指向带头结点的单链表，位置从 1 开始。成功删除第 pos 个数据节点返回 1；失败返回 0。removed 非 NULL 时将被删节点的数据写入 *removed，removed 为 NULL 时仍执行删除。无需编写 main 或读取标准输入。',
        'starter_code': _LIST_TYPE + '''
int list_delete(Node *head, size_t pos, int *removed) {
    /* TODO：校验位置，断开目标节点，并释放其内存。 */
    return 0;
}
''',
        'requirements': [
            'head 为 NULL、pos 为 0、空表或位置大于长度时返回 0，链表和 *removed 均保持不变。',
            '仅删除数据节点，不能删除或释放头结点；需要使用 free 释放目标节点。',
            '链表无环，数据节点均由 malloc 分配；removed 非 NULL 时指向独立有效的 int 存储位置。',
            '支持删除首节点、尾节点及唯一节点；最多扫描一次链表，额外空间 O(1)。',
        ],
        'examples': [
            {'input': '有效数据 [10, 20, 30]；pos=2，removed 指向变量 x', 'output': '返回 1；有效数据 [10, 30]；x=20', 'explanation': '这是函数调用结果；节点 20 的内存被释放。'},
            {'input': '有效数据 [7]；pos=1，removed=NULL', 'output': '返回 1；有效数据 []', 'explanation': '允许不接收被删除的值；头结点保留。'},
            {'input': '有效数据 []；pos=1，removed 指向 x=99', 'output': '返回 0；有效数据 []；x=99', 'explanation': '失败不修改输出变量。'},
        ],
        'checklist': ['是否在解引用目标节点前检查 NULL？', '是否先保存数据和后继，再 free 节点？', '删除唯一节点后，头结点的 next 是否为 NULL？'],
        'answer': _LIST_TYPE + '''
int list_delete(Node *head, size_t pos, int *removed) {
    if (head == NULL || pos == 0) return 0;
    Node *prev = head;
    for (size_t i = 1; i < pos; ++i) {
        if (prev->next == NULL) return 0;
        prev = prev->next;
    }
    Node *target = prev->next;
    if (target == NULL) return 0;
    if (removed != NULL) *removed = target->data;
    prev->next = target->next;
    free(target);
    return 1;
}
''',
        'analysis': '找到目标节点的前驱后，先确认目标存在，再保存其数据并将前驱连接到目标的后继，最后释放目标。不能在 free 后读取 target->next。失败路径不改动链表和输出变量。时间复杂度 O(n)，额外空间 O(1)。',
    },
    {
        'id': 'builtin:tree-postorder',
        'title': '二叉树：递归后序遍历',
        'type': '编程题', 'language': 'C', 'knowledge_point': '二叉树后序遍历', 'difficulty': '基础',
        'question': '实现 void postorder(const TreeNode *root, void (*visit)(int))，按“左子树 → 右子树 → 根节点”的顺序遍历二叉树。每访问一个节点，调用一次 visit(node->data)。root 或 visit 为 NULL 时直接返回。不需要编写 main，visit 由调用者提供。',
        'starter_code': _TREE_TYPE + '''
void postorder(const TreeNode *root, void (*visit)(int)) {
    /* TODO：处理边界，并按后序顺序递归访问。 */
}
''',
        'requirements': [
            '使用递归；每个节点恰好访问一次，不修改树结构，不申请或释放节点。',
            '输入是有限、无环的二叉树；visit 不修改树且在每次调用后正常返回。',
            '兼容空树、单节点树、仅有左子树或仅有右子树的情况。',
            '时间复杂度 O(n)，递归栈空间 O(h)，其中 h 为树高。',
        ],
        'examples': [
            {'input': '根节点 1；左孩子 2，右孩子 3；节点 2 的左孩子为 4', 'output': 'visit 调用顺序：4, 2, 3, 1', 'explanation': '输出表示回调接收到的值序列，并非要求函数打印文本。'},
            {'input': 'root=NULL；visit 为有效回调', 'output': '不调用 visit', 'explanation': '空树无需访问任何节点。'},
            {'input': '单节点树，值为 8；visit 为有效回调', 'output': 'visit 调用顺序：8', 'explanation': '左右子树都为空，根节点只访问一次。'},
        ],
        'checklist': ['递归终止条件是否覆盖空树和空回调？', 'visit 是否放在左右子树递归之后？', '单边树和单节点树的访问次数是否正确？'],
        'answer': _TREE_TYPE + '''
void postorder(const TreeNode *root, void (*visit)(int)) {
    if (root == NULL || visit == NULL) return;
    postorder(root->left, visit);
    postorder(root->right, visit);
    visit(root->data);
}
''',
        'analysis': '空节点是递归终止条件；有节点时先完整遍历左子树，再遍历右子树，最后调用 visit 访问根。后序的关键是根节点的访问发生在两次递归之后。时间复杂度 O(n)，递归栈空间 O(h)。',
    },
    {
        'id': 'builtin:bubble-sort',
        'title': '数组：带提前结束的冒泡排序',
        'type': '编程题', 'language': 'C', 'knowledge_point': '冒泡排序', 'difficulty': '基础',
        'question': '实现 void bubble_sort(int *a, size_t n)，将 a 中的 n 个整数按非递减顺序原地排列。每轮从左向右比较相邻元素；若一整轮没有交换，应提前结束。a 为 NULL 或 n 小于 2 时直接返回。无需编写 main 或读取标准输入。',
        'starter_code': '''#include <stddef.h>

void bubble_sort(int *a, size_t n) {
    /* TODO：比较相邻元素，交换，并在无交换的一轮后结束。 */
}
''',
        'requirements': [
            'a 非 NULL 时，调用者保证它指向至少 n 个可读写整数。',
            '只在左元素大于右元素时交换，保留重复值，支持负数。',
            '不得使用 qsort 或额外数组；额外空间 O(1)。',
            '注意 size_t 为无符号类型，先处理 n<2 再计算 n-1；最坏时间 O(n²)，已有序时 O(n)。',
        ],
        'examples': [
            {'input': 'a=[5, -1, 5, 2]，n=4', 'output': 'a=[-1, 2, 5, 5]', 'explanation': '描述调用前后的数组；函数返回 void，不需要打印。'},
            {'input': 'a=[1, 2, 3]，n=3', 'output': 'a=[1, 2, 3]', 'explanation': '第一轮没有交换，应立即结束。'},
            {'input': 'a=NULL，n=0', 'output': '直接返回', 'explanation': '不读取数组，不计算导致下溢的边界。'},
        ],
        'checklist': ['是否先处理 NULL、空数组和单元素数组？', '内层循环是否避免访问 a[n]？', '是否每轮重置交换标记，并在无交换时退出？'],
        'answer': '''#include <stddef.h>

void bubble_sort(int *a, size_t n) {
    if (a == NULL || n < 2) return;
    for (size_t end = n - 1; end > 0; --end) {
        int swapped = 0;
        for (size_t j = 0; j < end; ++j) {
            if (a[j] > a[j + 1]) {
                int temp = a[j];
                a[j] = a[j + 1];
                a[j + 1] = temp;
                swapped = 1;
            }
        }
        if (!swapped) break;
    }
}
''',
        'analysis': '每轮将当前未排序区间的最大值移到右端，因此下一轮可以少比较一个元素。没有交换说明整个未排序区间已有序，可提前返回。只交换严格逆序的相邻元素，使算法保持稳定。最坏时间 O(n²)，最佳时间 O(n)，额外空间 O(1)。',
    },
]


def builtin_questions():
    """Return independent copies so request-local edits never alter the shared catalog."""
    return [normalize_programming_question(deepcopy(item), item['id'], '内置训练题') for item in _QUESTIONS]


def staged_questions():
    """Eight guided stages; keep the four original independent exercises stable."""
    from .programming_curriculum import staged_questions as build_stages
    return build_stages()
