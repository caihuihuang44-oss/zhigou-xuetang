"""Small C harnesses linked separately from student code; the host compares actual output.

Each case's ``input`` is the decimal case number passed as argv[1], not stdin.
These harnesses are intended only for the isolated runner. They neither execute
code in Python nor declare correctness themselves. Finite cases cannot prove
general correctness or asymptotic complexity.
"""
from copy import deepcopy

from .programming_questions import curriculum_metadata


_INSERT_HARNESS = r'''#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct Node { int data; struct Node *next; } Node;
int list_insert(Node *head, size_t pos, int value);

static int fail_allocation = 0;
void *__wrap_malloc(size_t size) {
    if (fail_allocation) return NULL;
    return malloc(size);
}

static void print_list(const Node *node) {
    unsigned count = 0;
    printf("[");
    while (node != NULL && count < 16) {
        if (count) printf(",");
        printf("%d", node->data);
        node = node->next;
        ++count;
    }
    if (node != NULL) printf(",...");
    printf("]");
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int test = atoi(argv[1]);
    Node nodes[3] = {{10, NULL}, {20, NULL}, {30, NULL}};
    nodes[0].next = &nodes[1];
    nodes[1].next = &nodes[2];
    Node head = {99, &nodes[0]};
    Node *argument = &head;
    size_t position = 2;
    int value = 15;
    switch (test) {
        case 1: argument = NULL; position = 1; value = 7; break;
        case 2: head.next = NULL; position = 1; value = 7; break;
        case 3: position = 0; break;
        case 4: position = 5; break;
        case 5: position = 1; value = 5; break;
        case 6: break;
        case 7: position = 4; value = 40; break;
        case 8:
            nodes[0].data = -2; nodes[1].data = 0; nodes[2].data = -2;
            value = -2;
            break;
        case 9: fail_allocation = 1; break;
        case 10: head.next = NULL; position = 2; value = 7; break;
        default: return 2;
    }
    int result = list_insert(argument, position, value);
    fail_allocation = 0;
    printf("ret=%d;head=", result);
    if (argument == NULL) printf("null"); else printf("%d", head.data);
    printf(";list=");
    print_list(argument == NULL ? NULL : head.next);
    printf("\n");
    return 0;
}
'''


_DELETE_HARNESS = r'''#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct Node { int data; struct Node *next; } Node;
int list_delete(Node *head, size_t pos, int *removed);

static void *expected_target = NULL;
static unsigned free_count = 0;
static unsigned target_frees = 0;
void __wrap_free(void *pointer) {
    if (pointer != NULL) {
        ++free_count;
        if (pointer == expected_target) ++target_frees;
    }
    free(pointer);
}

static void print_list(const Node *node) {
    unsigned count = 0;
    printf("[");
    while (node != NULL && count < 16) {
        if (count) printf(",");
        printf("%d", node->data);
        node = node->next;
        ++count;
    }
    if (node != NULL) printf(",...");
    printf("]");
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int test = atoi(argv[1]);
    if (test < 1 || test > 10) return 2;
    Node *nodes[3];
    for (unsigned i = 0; i < 3; ++i) {
        nodes[i] = malloc(sizeof *nodes[i]);
        if (nodes[i] == NULL) return 3;
        nodes[i]->data = (int)(i + 1) * 10;
        nodes[i]->next = NULL;
        if (i) nodes[i - 1]->next = nodes[i];
    }
    Node head = {99, nodes[0]};
    Node *argument = &head;
    size_t position = 2;
    int removed = 777;
    int *output = &removed;
    switch (test) {
        case 1: argument = NULL; position = 1; break;
        case 2: head.next = NULL; position = 1; break;
        case 3: position = 0; break;
        case 4: position = 4; break;
        case 5: position = 1; expected_target = nodes[0]; break;
        case 6: expected_target = nodes[1]; break;
        case 7: position = 3; expected_target = nodes[2]; break;
        case 8:
            nodes[0]->data = -7; nodes[0]->next = NULL;
            position = 1; expected_target = nodes[0];
            break;
        case 9:
            nodes[0]->data = -3; nodes[1]->data = -3; nodes[2]->data = 4;
            output = NULL; expected_target = nodes[1];
            break;
        case 10:
            nodes[0]->data = -3; nodes[1]->data = -3; nodes[2]->data = 4;
            expected_target = nodes[1];
            break;
    }
    int result = list_delete(argument, position, output);
    printf("ret=%d;head=", result);
    if (argument == NULL) printf("null"); else printf("%d", head.data);
    printf(";removed=");
    if (output == NULL) printf("unused"); else printf("%d", removed);
    printf(";list=");
    print_list(argument == NULL ? NULL : head.next);
    printf(";frees=%u;target_frees=%u\n", free_count, target_frees);
    return 0;
}
'''


_TREE_HARNESS = r'''#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct TreeNode { int data; struct TreeNode *left; struct TreeNode *right; } TreeNode;
void postorder(const TreeNode *root, void (*visit)(int));

static int visited[16];
static unsigned calls = 0;
static int overflow = 0;
static void record_visit(int value) {
    if (calls < 16) visited[calls++] = value;
    else overflow = 1;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int test = atoi(argv[1]);
    TreeNode nodes[7];
    for (unsigned i = 0; i < 7; ++i) {
        nodes[i].data = (int)i + 1;
        nodes[i].left = NULL;
        nodes[i].right = NULL;
    }
    const TreeNode *root = &nodes[0];
    void (*callback)(int) = record_visit;
    switch (test) {
        case 1: root = NULL; break;
        case 2:
            nodes[0].left = &nodes[1]; nodes[0].right = &nodes[2];
            callback = NULL;
            break;
        case 3: nodes[0].data = 8; break;
        case 4:
            nodes[0].left = &nodes[1]; nodes[0].right = &nodes[2];
            break;
        case 5:
            nodes[0].left = &nodes[1]; nodes[0].right = &nodes[2];
            nodes[1].left = &nodes[3];
            break;
        case 6:
            nodes[0].left = &nodes[1]; nodes[1].left = &nodes[2];
            break;
        case 7:
            nodes[0].right = &nodes[1]; nodes[1].right = &nodes[2];
            break;
        case 8:
            nodes[0].data = 0; nodes[1].data = -1; nodes[2].data = -1; nodes[3].data = 2;
            nodes[0].left = &nodes[1]; nodes[0].right = &nodes[2];
            nodes[1].right = &nodes[3];
            break;
        case 9:
            nodes[0].left = &nodes[1]; nodes[0].right = &nodes[2];
            nodes[1].left = &nodes[3]; nodes[1].right = &nodes[4];
            nodes[2].left = &nodes[5]; nodes[2].right = &nodes[6];
            break;
        case 10: root = NULL; callback = NULL; break;
        default: return 2;
    }
    TreeNode original[7];
    for (unsigned i = 0; i < 7; ++i) original[i] = nodes[i];
    postorder(root, callback);
    int unchanged = 1;
    for (unsigned i = 0; i < 7; ++i) {
        if (original[i].data != nodes[i].data || original[i].left != nodes[i].left || original[i].right != nodes[i].right)
            unchanged = 0;
    }
    printf("visits=[");
    for (unsigned i = 0; i < calls; ++i) {
        if (i) printf(",");
        printf("%d", visited[i]);
    }
    if (overflow) printf(",...");
    printf("];calls=%u;unchanged=%d\n", calls + (unsigned)overflow, unchanged);
    return 0;
}
'''


_SORT_HARNESS = r'''#include <stddef.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>

void bubble_sort(int *a, size_t n);

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int test = atoi(argv[1]);
    int storage[12];
    for (unsigned i = 0; i < 12; ++i) storage[i] = 314159;
    int *array = &storage[1];
    size_t count = 0;
    switch (test) {
        case 1: array = NULL; count = 0; break;
        case 2: array = NULL; count = 4; break;
        case 3: count = 0; break;
        case 4: count = 1; array[0] = -7; break;
        case 5:
            count = 5; array[0] = -2; array[1] = 0; array[2] = 3; array[3] = 3; array[4] = 9;
            break;
        case 6:
            count = 5; array[0] = 5; array[1] = 4; array[2] = 3; array[3] = 2; array[4] = 1;
            break;
        case 7:
            count = 4; array[0] = 5; array[1] = -1; array[2] = 5; array[3] = 2;
            break;
        case 8: count = 2; array[0] = 2; array[1] = 1; break;
        case 9: count = 3; array[0] = 4; array[1] = 4; array[2] = 4; break;
        case 10:
            count = 4; array[0] = INT_MAX; array[1] = 0; array[2] = INT_MIN; array[3] = -1;
            break;
        default: return 2;
    }
    bubble_sort(array, count);
    int guards = storage[0] == 314159;
    size_t first_guard = array == NULL ? 1 : count + 1;
    for (size_t i = first_guard; i < 12; ++i) if (storage[i] != 314159) guards = 0;
    printf("array=");
    if (array == NULL) printf("null");
    else {
        printf("[");
        for (size_t i = 0; i < count; ++i) {
            if (i) printf(",");
            printf("%d", array[i]);
        }
        printf("]");
    }
    printf(";guards=%d\n", guards);
    return 0;
}
'''


def _cases(items):
    return [{'title': title, 'input': str(index), 'expected': expected + '\n'}
            for index, (title, expected) in enumerate(items, start=1)]


_SUITES = {
    'list-insert': {
        'harness': _INSERT_HARNESS,
        'link_flags': ['-Wl,--wrap=malloc'],
        'cases': _cases([
            ('NULL 头指针：拒绝插入', 'ret=0;head=null;list=[]'),
            ('空链表在位置 1 插入，保留头结点', 'ret=1;head=99;list=[7]'),
            ('位置为 0：原链表不变', 'ret=0;head=99;list=[10,20,30]'),
            ('位置超过 n+1：原链表不变', 'ret=0;head=99;list=[10,20,30]'),
            ('首位置插入', 'ret=1;head=99;list=[5,10,20,30]'),
            ('中间位置插入', 'ret=1;head=99;list=[10,15,20,30]'),
            ('位置 n+1：表尾插入', 'ret=1;head=99;list=[10,20,30,40]'),
            ('负数和重复值', 'ret=1;head=99;list=[-2,-2,0,-2]'),
            ('malloc 失败：返回失败且链表不变', 'ret=0;head=99;list=[10,20,30]'),
            ('空链表的位置 2 越界', 'ret=0;head=99;list=[]'),
        ]),
    },
    'list-delete': {
        'harness': _DELETE_HARNESS,
        'link_flags': ['-Wl,--wrap=free'],
        'cases': _cases([
            ('NULL 头指针：输出变量不变', 'ret=0;head=null;removed=777;list=[];frees=0;target_frees=0'),
            ('空链表：不修改输出也不释放节点', 'ret=0;head=99;removed=777;list=[];frees=0;target_frees=0'),
            ('位置为 0：链表和输出不变', 'ret=0;head=99;removed=777;list=[10,20,30];frees=0;target_frees=0'),
            ('位置超过长度：链表和输出不变', 'ret=0;head=99;removed=777;list=[10,20,30];frees=0;target_frees=0'),
            ('删除首节点并仅释放目标一次', 'ret=1;head=99;removed=10;list=[20,30];frees=1;target_frees=1'),
            ('删除中间节点并仅释放目标一次', 'ret=1;head=99;removed=20;list=[10,30];frees=1;target_frees=1'),
            ('删除尾节点', 'ret=1;head=99;removed=30;list=[10,20];frees=1;target_frees=1'),
            ('删除唯一节点，头结点保留', 'ret=1;head=99;removed=-7;list=[];frees=1;target_frees=1'),
            ('removed=NULL 时仍正常删除', 'ret=1;head=99;removed=unused;list=[-3,4];frees=1;target_frees=1'),
            ('重复负数按位置删除并返回被删值', 'ret=1;head=99;removed=-3;list=[-3,4];frees=1;target_frees=1'),
        ]),
    },
    'tree-postorder': {
        'harness': _TREE_HARNESS,
        'link_flags': [],
        'cases': _cases([
            ('空树：不调用 visit', 'visits=[];calls=0;unchanged=1'),
            ('visit=NULL：直接返回', 'visits=[];calls=0;unchanged=1'),
            ('单节点树仅访问一次', 'visits=[8];calls=1;unchanged=1'),
            ('左右孩子均存在：左、右、根', 'visits=[2,3,1];calls=3;unchanged=1'),
            ('不平衡树的后序顺序', 'visits=[4,2,3,1];calls=4;unchanged=1'),
            ('仅有左子树的链形树', 'visits=[3,2,1];calls=3;unchanged=1'),
            ('仅有右子树的链形树', 'visits=[3,2,1];calls=3;unchanged=1'),
            ('重复值与负值仍逐节点访问', 'visits=[2,-1,-1,0];calls=4;unchanged=1'),
            ('完整三层树且不修改结构', 'visits=[4,5,2,6,7,3,1];calls=7;unchanged=1'),
            ('root 和 visit 同时为 NULL', 'visits=[];calls=0;unchanged=1'),
        ]),
    },
    'bubble-sort': {
        'harness': _SORT_HARNESS,
        'link_flags': [],
        'cases': _cases([
            ('NULL 数组且长度为 0', 'array=null;guards=1'),
            ('NULL 数组且长度非零仍直接返回', 'array=null;guards=1'),
            ('有效数组、长度为 0：不写入元素', 'array=[];guards=1'),
            ('单个负数', 'array=[-7];guards=1'),
            ('已有序且含重复值', 'array=[-2,0,3,3,9];guards=1'),
            ('完全逆序', 'array=[1,2,3,4,5];guards=1'),
            ('负数和重复值混合', 'array=[-1,2,5,5];guards=1'),
            ('两个逆序元素：不能漏比较', 'array=[1,2];guards=1'),
            ('全部元素相同', 'array=[4,4,4];guards=1'),
            ('int 上下界、零和负数', 'array=[-2147483648,-1,0,2147483647];guards=1'),
        ]),
    },
}


def test_suite(question_id):
    """Return a fresh trusted suite for a catalog ID, or None for unsupported questions."""
    metadata = curriculum_metadata(question_id)
    topic = metadata.get('judge_key')
    if topic not in _SUITES:
        return None
    return {'version': 'c-basics-v1', 'topic_id': topic, **deepcopy(_SUITES[topic])}
