# 示例知识库

## 1. 链表基本概念

链表是一种常见的线性表存储结构。与顺序表不同，链表中的元素在内存中不要求连续存放，而是通过指针把一个个节点连接起来。每个节点通常由两个部分组成：数据域和指针域。数据域用于存放元素本身，指针域用于存放下一个节点的地址。

链表的主要特点是插入和删除操作较为灵活，不需要像数组一样移动大量元素，但访问某个指定位置的元素时需要从头节点开始逐个遍历，因此随机访问效率较低。

**链表与数组对比**：
| 对比项 | 数组（顺序表） | 链表 |
|--------|---------------|------|
| 内存分配 | 连续内存 | 不连续内存 |
| 随机访问 | O(1) | O(n) |
| 插入删除 | O(n)需移动元素 | O(1)仅改指针 |
| 空间利用 | 可能浪费或溢出 | 按需分配 |

## 2. 链表节点结构

链表中的每个节点通常包括：
- 数据域：存储数据元素。
- 指针域：存储下一个节点的地址。

C语言中可以用结构体定义链表节点：

```c
typedef struct Node {
    int data;
    struct Node* next;
} Node;
```

创建新节点的函数：

```c
Node* createNode(int value) {
    Node* newNode = (Node*)malloc(sizeof(Node));
    if (newNode == NULL) return NULL;
    newNode->data = value;
    newNode->next = NULL;
    return newNode;
}
```

## 3. 单链表与头结点

单链表是最基本的链表结构，每个节点只有一个指针域指向后继节点，最后一个节点的指针域为NULL。

**头结点（哨兵节点）**：位于链表最前面的辅助节点，通常不存储实际数据，其next指向第一个数据节点。设置头结点的好处是让链表的插入、删除操作更加统一，尤其是在处理第一个数据节点时无需特殊判断，避免边界错误。

**为什么使用头结点**：
- 插入第一个数据节点时，无需单独修改头指针
- 删除第一个数据节点时，无需单独处理边界情况
- 所有节点的插入删除操作代码完全统一
- 避免空链表时的特殊判断

如果不使用头结点，删除或插入首节点需要单独修改头指针，代码分支多、易出错。**强烈建议始终使用头结点**。

## 4. 链表插入操作

链表插入的核心是修改指针关系。假设要在节点p后插入新节点s，正确步骤为：

```c
s->next = p->next;
p->next = s;
```

**注意顺序不能反**。如果先执行`p->next = s`，原来p后面的节点地址就会丢失，造成断链。

带头结点时，插入第一个数据节点同样适用上述代码（p为头结点）。

完整插入函数示例：

```c
void insertAfter(Node* p, int value) {
    if (p == NULL) return;
    Node* s = createNode(value);
    s->next = p->next;
    p->next = s;
}
```

**插入操作的常见错误**：

错误写法：
```c
p->next = s;
s->next = p->next;   // 此时p->next已是s，s指向自己，原链表丢失
```

正确写法：
```c
s->next = p->next;
p->next = s;
```

## 5. 链表删除操作

删除节点时，需要找到被删除节点的前驱节点。假设要删除p后面的节点q，步骤为：

```c
q = p->next;
p->next = q->next;
free(q);
```

删除操作必须判断节点是否为空，避免空指针访问。同时，使用`free`释放动态分配的内存，防止内存泄漏。

带头结点时，删除首节点同样调用`deleteAfter(head)`即可。

完整删除函数：

```c
void deleteAfter(Node* p) {
    if (p == NULL || p->next == NULL) return;
    Node* q = p->next;
    p->next = q->next;
    free(q);
}
```

**删除操作的常见错误**：
- 忘记判断p是否为NULL
- 忘记判断p->next是否为NULL
- 删除节点后没有使用free释放内存
- 删除头节点时没有更新头指针（未带头结点的情况）

## 6. 链表查找操作

链表查找通常需要从头节点开始，沿着next指针逐个访问节点，直到找到目标元素或遍历到链表末尾。

带头结点的查找函数：

```c
Node* search(Node* head, int value) {
    Node* p = head->next;  // 跳过哨兵
    while (p != NULL) {
        if (p->data == value) return p;
        p = p->next;
    }
    return NULL;
}
```

时间复杂度为O(n)。

## 7. 链表遍历操作

遍历链表是访问链表中所有节点的基本操作。

```c
void printList(Node* head) {
    Node* p = head->next;
    while (p != NULL) {
        printf("%d ", p->data);
        p = p->next;
    }
    printf("\n");
}
```

## 8. 链表反转（迭代法）

链表反转是典型算法题，核心思想是改变每个节点的指针方向，使原来的后继节点变成前驱节点。

常用三个指针：
- `prev`：指向前一个节点（初始为NULL）
- `cur`：指向当前节点（初始为头节点）
- `next`：暂存当前节点的下一个节点

```c
Node* reverseList(Node* head) {
    Node* prev = NULL;
    Node* cur = head;
    Node* next = NULL;
    while (cur != NULL) {
        next = cur->next;   // 先保存后继
        cur->next = prev;   // 反转指针
        prev = cur;
        cur = next;
    }
    return prev;   // 返回新头指针
}
```

**必须保存`next`**，否则会丢失后续链表。

**反转操作的常见错误**：

错误写法：
```c
while (cur != NULL) {
    cur->next = prev;
    prev = cur;
    cur = cur->next;   // 此时cur->next已被修改，无法前进
}
```

正确写法：
```c
while (cur != NULL) {
    next = cur->next;   // 先保存
    cur->next = prev;
    prev = cur;
    cur = next;
}
```

## 9. 链表其他常用操作

### 9.1 获取链表长度

```c
int getListLength(Node* head) {
    int count = 0;
    Node* p = head->next;
    while (p != NULL) {
        count++;
        p = p->next;
    }
    return count;
}
```

### 9.2 在链表头部插入节点

```c
void insertAtHead(Node* head, int value) {
    insertAfter(head, value);
}
```

### 9.3 在链表尾部插入节点

```c
void insertAtTail(Node* head, int value) {
    Node* p = head;
    while (p->next != NULL) {
        p = p->next;
    }
    insertAfter(p, value);
}
```

### 9.4 按值删除节点

```c
int deleteByValue(Node* head, int value) {
    Node* p = head;
    while (p->next != NULL && p->next->data != value) {
        p = p->next;
    }
    if (p->next == NULL) return 0;  // 未找到
    deleteAfter(p);
    return 1;
}
```

### 9.5 销毁链表

```c
void destroyList(Node* head) {
    Node* p = head->next;
    while (p != NULL) {
        Node* temp = p;
        p = p->next;
        free(temp);
    }
    head->next = NULL;
}
```

## 10. 链表常见错误与注意事项

### 10.1 插入时指针顺序写反

插入操作必须遵循"先连后继，再断前驱"的原则。

错误：
```c
p->next = s;
s->next = p->next;   // s指向自己
```

正确：
```c
s->next = p->next;
p->next = s;
```

### 10.2 删除节点没有释放内存

使用`malloc`创建的节点必须用`free`释放，否则造成内存泄漏。

### 10.3 忘记判断空指针

在访问`p->next`之前必须确认`p != NULL`，否则会段错误。

### 10.4 反转时未保存后继节点

反转链表时必须先用临时变量保存当前节点的下一个节点。

### 10.5 头结点处理不当

若不带头结点，删除首节点需单独`head = head->next`；带头结点则统一使用`deleteAfter(head)`。

### 10.6 遍历链表时修改链表结构

在遍历过程中如果删除或插入节点，需要注意指针的正确更新。

### 10.7 使用已释放的指针（野指针）

`free(q)` 之后，不应再访问 `q` 指向的内存。

### 10.8 循环链表中的死循环

如果链表中存在环，遍历时可能陷入死循环，需要检测环的存在。

## 11. 链表高级操作

### 11.1 检测链表是否有环（快慢指针）

```c
int hasCycle(Node* head) {
    if (head == NULL) return 0;
    Node* slow = head;
    Node* fast = head;
    while (fast != NULL && fast->next != NULL) {
        slow = slow->next;
        fast = fast->next->next;
        if (slow == fast) return 1;
    }
    return 0;
}
```

### 11.2 找到链表中间节点（快慢指针）

```c
Node* findMiddle(Node* head) {
    if (head == NULL) return NULL;
    Node* slow = head;
    Node* fast = head;
    while (fast != NULL && fast->next != NULL) {
        slow = slow->next;
        fast = fast->next->next;
    }
    return slow;
}
```

### 11.3 合并两个有序链表

```c
Node* mergeTwoLists(Node* l1, Node* l2) {
    if (l1 == NULL) return l2;
    if (l2 == NULL) return l1;
    if (l1->data <= l2->data) {
        l1->next = mergeTwoLists(l1->next, l2);
        return l1;
    } else {
        l2->next = mergeTwoLists(l1, l2->next);
        return l2;
    }
}
```

### 11.4 删除链表中倒数第N个节点

```c
Node* removeNthFromEnd(Node* head, int n) {
    Node* dummy = createNode(0);
    dummy->next = head;
    Node* fast = dummy;
    Node* slow = dummy;
    for (int i = 0; i <= n; i++) {
        fast = fast->next;
    }
    while (fast != NULL) {
        fast = fast->next;
        slow = slow->next;
    }
    Node* temp = slow->next;
    slow->next = slow->next->next;
    free(temp);
    return dummy->next;
}
```

### 11.5 判断链表是否为回文链表

```c
int isPalindrome(Node* head) {
    if (head == NULL || head->next == NULL) return 1;
    // 找到中间节点
    Node* slow = head;
    Node* fast = head;
    while (fast != NULL && fast->next != NULL) {
        slow = slow->next;
        fast = fast->next->next;
    }
    // 反转后半部分
    Node* secondHalf = reverseList(slow);
    Node* firstHalf = head;
    while (secondHalf != NULL) {
        if (firstHalf->data != secondHalf->data) return 0;
        firstHalf = firstHalf->next;
        secondHalf = secondHalf->next;
    }
    return 1;
}
```

## 12. 完整代码示例（含测试）

```c
#include <stdio.h>
#include <stdlib.h>

typedef struct Node {
    int data;
    struct Node* next;
} Node;

Node* createNode(int value) {
    Node* newNode = (Node*)malloc(sizeof(Node));
    if (newNode == NULL) return NULL;
    newNode->data = value;
    newNode->next = NULL;
    return newNode;
}

void insertAfter(Node* p, int value) {
    if (p == NULL) return;
    Node* s = createNode(value);
    s->next = p->next;
    p->next = s;
}

void deleteAfter(Node* p) {
    if (p == NULL || p->next == NULL) return;
    Node* q = p->next;
    p->next = q->next;
    free(q);
}

Node* search(Node* head, int value) {
    Node* p = head->next;
    while (p != NULL) {
        if (p->data == value) return p;
        p = p->next;
    }
    return NULL;
}

Node* reverseList(Node* head) {
    Node* prev = NULL;
    Node* cur = head;
    Node* next = NULL;
    while (cur != NULL) {
        next = cur->next;
        cur->next = prev;
        prev = cur;
        cur = next;
    }
    return prev;
}

void printList(Node* head) {
    Node* p = head->next;
    while (p != NULL) {
        printf("%d ", p->data);
        p = p->next;
    }
    printf("\n");
}

int getListLength(Node* head) {
    int count = 0;
    Node* p = head->next;
    while (p != NULL) {
        count++;
        p = p->next;
    }
    return count;
}

void insertAtTail(Node* head, int value) {
    Node* p = head;
    while (p->next != NULL) {
        p = p->next;
    }
    insertAfter(p, value);
}

int deleteByValue(Node* head, int value) {
    Node* p = head;
    while (p->next != NULL && p->next->data != value) {
        p = p->next;
    }
    if (p->next == NULL) return 0;
    deleteAfter(p);
    return 1;
}

void destroyList(Node* head) {
    Node* p = head->next;
    while (p != NULL) {
        Node* temp = p;
        p = p->next;
        free(temp);
    }
    head->next = NULL;
}

int hasCycle(Node* head) {
    if (head == NULL) return 0;
    Node* slow = head;
    Node* fast = head;
    while (fast != NULL && fast->next != NULL) {
        slow = slow->next;
        fast = fast->next->next;
        if (slow == fast) return 1;
    }
    return 0;
}

Node* findMiddle(Node* head) {
    if (head == NULL) return NULL;
    Node* slow = head;
    Node* fast = head;
    while (fast != NULL && fast->next != NULL) {
        slow = slow->next;
        fast = fast->next->next;
    }
    return slow;
}

int main() {
    // 创建头结点
    Node* head = createNode(0);
    
    // 插入数据
    insertAfter(head, 10);
    insertAfter(head->next, 20);
    insertAfter(head->next, 30);
    insertAtTail(head, 40);
    insertAtTail(head, 50);
    
    printf("原链表：");
    printList(head);
    
    printf("链表长度：%d\n", getListLength(head));
    
    // 查找
    Node* found = search(head, 30);
    if (found) printf("找到节点：%d\n", found->data);
    
    // 删除
    deleteByValue(head, 20);
    printf("删除20后：");
    printList(head);
    
    // 反转
    Node* newHead = reverseList(head->next);
    head->next = newHead;
    printf("反转后：");
    printList(head);
    
    // 中间节点
    Node* mid = findMiddle(head->next);
    if (mid) printf("中间节点：%d\n", mid->data);
    
    // 销毁链表
    destroyList(head);
    printf("链表已销毁\n");
    
    return 0;
}
```

运行结果：
```
原链表：10 30 20 40 50
链表长度：5
找到节点：30
删除20后：10 30 40 50
反转后：50 40 30 10
中间节点：30
链表已销毁
```

## 13. 栈的基本概念

栈是一种只允许在一端进行插入和删除操作的线性表。允许插入和删除的一端称为栈顶，另一端称为栈底。

栈的特点可以概括为：**后进先出，Last In First Out，简称 LIFO。**

栈的基本操作包括：
- 入栈（Push）：将元素压入栈顶。
- 出栈（Pop）：删除并返回栈顶元素。
- 取栈顶元素（Top）：读取栈顶元素但不删除。
- 判断栈空（IsEmpty）：判断栈中是否没有元素。
- 判断栈满（IsFull）：对于顺序栈，需要判断存储空间是否已满。

在实际应用中，栈常用于函数调用、表达式求值、括号匹配、递归实现等场景。

## 14. 栈的实现（顺序栈）

顺序栈是用数组实现的栈。通常使用一个数组存储元素，再使用一个变量 `top` 表示栈顶位置。

如果规定 `top = -1` 表示空栈，那么：
- 入栈时：先让 `top++`，再存入元素。
- 出栈时：先取出 `stack[top]`，再让 `top--`。
- 栈空条件：`top == -1`。
- 栈满条件：`top == MAX_SIZE - 1`。

### 14.1 顺序栈的定义

```c
#include <stdio.h>
#define MAX_SIZE 100

typedef struct {
    int data[MAX_SIZE];
    int top;
} Stack;
```

### 14.2 初始化顺序栈

```c
void initStack(Stack* s) {
    s->top = -1;
}
```

### 14.3 判断栈空

```c
int isStackEmpty(Stack* s) {
    return s->top == -1;
}
```

### 14.4 判断栈满

```c
int isStackFull(Stack* s) {
    return s->top == MAX_SIZE - 1;
}
```

### 14.5 入栈操作

```c
int push(Stack* s, int value) {
    if (isStackFull(s)) {
        return 0;  // 栈满，入栈失败
    }
    s->data[++s->top] = value;
    return 1;
}
```

### 14.6 出栈操作

```c
int pop(Stack* s, int* value) {
    if (isStackEmpty(s)) {
        return 0;  // 栈空，出栈失败
    }
    *value = s->data[s->top--];
    return 1;
}
```

### 14.7 取栈顶元素

```c
int getTop(Stack* s, int* value) {
    if (isStackEmpty(s)) {
        return 0;
    }
    *value = s->data[s->top];
    return 1;
}
```

## 15. 队列的基本概念

队列是一种只允许在一端插入、另一端删除的线性表。允许插入的一端称为队尾，允许删除的一端称为队头。

队列的特点可以概括为：**先进先出，First In First Out，简称 FIFO。**

队列的基本操作包括：
- 入队（Enqueue）：将元素插入队尾。
- 出队（Dequeue）：删除并返回队头元素。
- 取队头元素（Front）：读取队头元素但不删除。
- 判断队空（IsEmpty）：判断队列中是否没有元素。
- 判断队满（IsFull）：对于顺序队列或循环队列，需要判断存储空间是否已满。

在实际应用中，队列常用于任务调度、打印队列、消息缓冲、广度优先搜索等场景。

## 16. 队列的实现（循环队列）

为了解决顺序队列中的假溢出问题，可以使用循环队列。循环队列把数组看成一个首尾相接的环形空间。

循环队列中，`front` 和 `rear` 的移动通常使用取模运算：
```c
rear = (rear + 1) % MAX_SIZE;
front = (front + 1) % MAX_SIZE;
```

为了区分队空和队满，常用的方法是牺牲一个存储单元。

如果采用"牺牲一个存储单元"的方式：
- 队空条件：`front == rear`
- 队满条件：`(rear + 1) % MAX_SIZE == front`

### 16.1 循环队列的定义

```c
#include <stdio.h>
#define MAX_SIZE 100

typedef struct {
    int data[MAX_SIZE];
    int front;
    int rear;
} CircularQueue;
```

### 16.2 初始化循环队列

```c
void initQueue(CircularQueue* q) {
    q->front = 0;
    q->rear = 0;
}
```

### 16.3 判断队空

```c
int isQueueEmpty(CircularQueue* q) {
    return q->front == q->rear;
}
```

### 16.4 判断队满

```c
int isQueueFull(CircularQueue* q) {
    return (q->rear + 1) % MAX_SIZE == q->front;
}
```

### 16.5 入队操作

```c
int enqueue(CircularQueue* q, int value) {
    if (isQueueFull(q)) {
        return 0;  // 队满，入队失败
    }
    q->data[q->rear] = value;
    q->rear = (q->rear + 1) % MAX_SIZE;
    return 1;
}
```

### 16.6 出队操作

```c
int dequeue(CircularQueue* q, int* value) {
    if (isQueueEmpty(q)) {
        return 0;  // 队空，出队失败
    }
    *value = q->data[q->front];
    q->front = (q->front + 1) % MAX_SIZE;
    return 1;
}
```

### 16.7 取队头元素

```c
int getFront(CircularQueue* q, int* value) {
    if (isQueueEmpty(q)) {
        return 0;
    }
    *value = q->data[q->front];
    return 1;
}
```

## 17. 二叉树的基本概念

二叉树是一种重要的非线性数据结构。二叉树由若干个节点组成，每个节点最多有两个子节点，分别称为左孩子和右孩子。

二叉树具有以下特点：
1. 每个节点最多有两个孩子。
2. 左子树和右子树有顺序，不能随意交换。
3. 二叉树可以为空树。
4. 二叉树的每个子树本身也是一棵二叉树。

**二叉树与线性结构对比**：
| 对比项 | 线性结构（链表/栈/队列） | 二叉树 |
|--------|-------------------------|--------|
| 元素关系 | 一对一（前驱后继） | 一对二（左右孩子） |
| 存储方式 | 线性连续或链式 | 链式为主 |
| 遍历方式 | 顺序访问 | 前/中/后/层序 |
| 典型应用 | 列表、排队 | 搜索、堆、表达式树 |

## 18. 二叉树节点结构

在 C 语言中，二叉树节点通常由三个部分组成：
- 数据域：存放节点数据。
- 左指针域：指向左孩子。
- 右指针域：指向右孩子。

```c
typedef struct TreeNode {
    int data;
    struct TreeNode* left;
    struct TreeNode* right;
} TreeNode;
```

创建新节点的函数：

```c
TreeNode* createTreeNode(int value) {
    TreeNode* node = (TreeNode*)malloc(sizeof(TreeNode));
    if (node == NULL) return NULL;
    node->data = value;
    node->left = NULL;
    node->right = NULL;
    return node;
}
```

## 19. 二叉树的性质

**性质1**：在二叉树的第 i 层上最多有 `2^(i-1)` 个节点（i ≥ 1）。

**性质2**：深度为 k 的二叉树最多有 `2^k - 1` 个节点（k ≥ 1）。

**性质3**：对任何一棵二叉树，如果叶子节点个数为 n0，度为 2 的节点个数为 n2，则 n0 = n2 + 1。

**性质4**：具有 n 个节点的完全二叉树深度为 `⌊log2 n⌋ + 1`。

**性质5**：对完全二叉树按从上到下、从左到右编号（从1开始），则：
- 节点 i 的左孩子编号为 2i（若 2i ≤ n）
- 节点 i 的右孩子编号为 2i+1（若 2i+1 ≤ n）
- 节点 i 的父节点编号为 ⌊i/2⌋（若 i > 1）

## 20. 满二叉树与完全二叉树

**满二叉树**：如果一棵二叉树的每一层节点数都达到最大值，则称为满二叉树。对于深度为 `k` 的满二叉树，其节点总数为 `2^k - 1`。

**完全二叉树**：除最后一层外，其他层的节点都达到最大数量，并且最后一层的节点从左到右连续排列。

**满二叉树和完全二叉树的区别**：
| 对比项 | 满二叉树 | 完全二叉树 |
|--------|---------|-----------|
| 定义 | 每一层节点都达到最大值 | 最后一层可以不满，但必须从左到右连续 |
| 节点数 | 固定为 2^k-1 | 可变化 |
| 叶子节点 | 都在最底层 | 可能在不同层 |
| 关系 | 满二叉树一定是完全二叉树 | 完全二叉树不一定是满二叉树 |

## 21. 二叉树遍历

二叉树遍历是指按照某种顺序访问二叉树中的所有节点，并且每个节点只访问一次。

### 21.1 前序遍历

前序遍历的访问顺序是：**根节点 → 左子树 → 右子树**

```c
void preorder(TreeNode* root) {
    if (root == NULL) return;
    printf("%d ", root->data);
    preorder(root->left);
    preorder(root->right);
}
```

示例二叉树：
```
        A
       / \
      B   C
     / \
    D   E
```
前序遍历结果：`A B D E C`

### 21.2 中序遍历

中序遍历的访问顺序是：**左子树 → 根节点 → 右子树**

```c
void inorder(TreeNode* root) {
    if (root == NULL) return;
    inorder(root->left);
    printf("%d ", root->data);
    inorder(root->right);
}
```

示例二叉树：
```
        A
       / \
      B   C
     / \
    D   E
```
中序遍历结果：`D B E A C`

### 21.3 后序遍历

后序遍历的访问顺序是：**左子树 → 右子树 → 根节点**

```c
void postorder(TreeNode* root) {
    if (root == NULL) return;
    postorder(root->left);
    postorder(root->right);
    printf("%d ", root->data);
}
```

示例二叉树：
```
        A
       / \
      B   C
     / \
    D   E
```
后序遍历结果：`D E B C A`

### 21.4 层序遍历

层序遍历是按照从上到下、从左到右的顺序访问节点。

```c
#define MAX_SIZE 100

void levelOrder(TreeNode* root) {
    if (root == NULL) return;
    TreeNode* queue[MAX_SIZE];
    int front = 0, rear = 0;
    queue[rear++] = root;
    while (front < rear) {
        TreeNode* current = queue[front++];
        printf("%d ", current->data);
        if (current->left != NULL) queue[rear++] = current->left;
        if (current->right != NULL) queue[rear++] = current->right;
    }
}
```

示例二叉树：
```
        A
       / \
      B   C
     / \
    D   E
```
层序遍历结果：`A B C D E`

## 22. 排序算法概述

排序是数据结构中的重要内容，指按照某种规则将一组数据重新排列，使其满足递增或递减的顺序。

**排序的分类**：
- 内部排序：数据全部在内存中完成排序。
- 外部排序：数据量大，需借助外部存储完成排序。

**排序的稳定性**：如果待排序序列中有两个关键字相同的元素，排序后它们的相对位置保持不变，则称该排序算法是稳定的；否则称为不稳定的。

## 23. 冒泡排序

冒泡排序是一种简单排序算法。它重复比较相邻两个元素，如果顺序错误就交换它们。每一轮排序后，当前未排序部分中最大的元素会被交换到最后。

```c
void bubbleSort(int arr[], int n) {
    int i, j, temp;
    int flag;
    
    for (i = 0; i < n - 1; i++) {
        flag = 0;
        for (j = 0; j < n - 1 - i; j++) {
            if (arr[j] > arr[j + 1]) {
                temp = arr[j];
                arr[j] = arr[j + 1];
                arr[j + 1] = temp;
                flag = 1;
            }
        }
        if (flag == 0) break;  // 没有交换，提前结束
    }
}
```

**特点**：
- 时间复杂度：平均 O(n²)，最好 O(n)，最坏 O(n²)
- 空间复杂度：O(1)
- 稳定性：稳定

## 24. 选择排序

选择排序的基本思想是：每一轮从未排序部分中选择最小的元素，将它放到当前未排序部分的开头。

```c
void selectionSort(int arr[], int n) {
    int i, j, minIndex, temp;
    
    for (i = 0; i < n - 1; i++) {
        minIndex = i;
        for (j = i + 1; j < n; j++) {
            if (arr[j] < arr[minIndex]) {
                minIndex = j;
            }
        }
        if (minIndex != i) {
            temp = arr[i];
            arr[i] = arr[minIndex];
            arr[minIndex] = temp;
        }
    }
}
```

**特点**：
- 时间复杂度：O(n²)
- 空间复杂度：O(1)
- 稳定性：不稳定

## 25. 插入排序

插入排序的基本思想类似整理扑克牌。它将序列分为已排序部分和未排序部分，每次从未排序部分取出一个元素，插入到已排序部分的合适位置。

```c
void insertionSort(int arr[], int n) {
    int i, j, key;
    
    for (i = 1; i < n; i++) {
        key = arr[i];
        j = i - 1;
        while (j >= 0 && arr[j] > key) {
            arr[j + 1] = arr[j];
            j--;
        }
        arr[j + 1] = key;
    }
}
```

**特点**：
- 时间复杂度：平均 O(n²)，最好 O(n)，最坏 O(n²)
- 空间复杂度：O(1)
- 稳定性：稳定

## 26. 快速排序

快速排序是一种基于分治思想的排序算法。它选择一个元素作为基准值，将序列划分为两部分，使左边元素都不大于基准值，右边元素都不小于基准值，然后分别对左右两部分继续排序。

```c
int partition(int arr[], int left, int right) {
    int pivot = arr[left];
    while (left < right) {
        while (left < right && arr[right] >= pivot) right--;
        arr[left] = arr[right];
        while (left < right && arr[left] <= pivot) left++;
        arr[right] = arr[left];
    }
    arr[left] = pivot;
    return left;
}

void quickSort(int arr[], int left, int right) {
    if (left >= right) return;
    int pivotIndex = partition(arr, left, right);
    quickSort(arr, left, pivotIndex - 1);
    quickSort(arr, pivotIndex + 1, right);
}
```

**特点**：
- 时间复杂度：平均 O(nlogn)，最好 O(nlogn)，最坏 O(n²)
- 空间复杂度：平均 O(logn)，最坏 O(n)
- 稳定性：不稳定

## 27. 归并排序

归并排序是一种基于分治思想的排序算法。它先将序列不断分成两个子序列，直到每个子序列只有一个元素，然后再将有序子序列逐步合并。

```c
void merge(int arr[], int temp[], int left, int mid, int right) {
    int i = left, j = mid + 1, k = left;
    while (i <= mid && j <= right) {
        if (arr[i] <= arr[j]) temp[k++] = arr[i++];
        else temp[k++] = arr[j++];
    }
    while (i <= mid) temp[k++] = arr[i++];
    while (j <= right) temp[k++] = arr[j++];
    for (i = left; i <= right; i++) arr[i] = temp[i];
}

void mergeSort(int arr[], int temp[], int left, int right) {
    if (left >= right) return;
    int mid = (left + right) / 2;
    mergeSort(arr, temp, left, mid);
    mergeSort(arr, temp, mid + 1, right);
    merge(arr, temp, left, mid, right);
}
```

**特点**：
- 时间复杂度：O(nlogn)
- 空间复杂度：O(n)
- 稳定性：稳定

## 28. 堆排序

堆排序是利用堆这种数据结构实现的排序算法。堆通常是一棵完全二叉树，分为大根堆和小根堆。升序排序通常使用大根堆。

```c
void adjustHeap(int arr[], int n, int i) {
    int largest = i;
    int left = 2 * i + 1;
    int right = 2 * i + 2;
    int temp;
    if (left < n && arr[left] > arr[largest]) largest = left;
    if (right < n && arr[right] > arr[largest]) largest = right;
    if (largest != i) {
        temp = arr[i];
        arr[i] = arr[largest];
        arr[largest] = temp;
        adjustHeap(arr, n, largest);
    }
}

void heapSort(int arr[], int n) {
    int i, temp;
    for (i = n / 2 - 1; i >= 0; i--) {
        adjustHeap(arr, n, i);
    }
    for (i = n - 1; i > 0; i--) {
        temp = arr[0];
        arr[0] = arr[i];
        arr[i] = temp;
        adjustHeap(arr, i, 0);
    }
}
```

**特点**：
- 时间复杂度：O(nlogn)
- 空间复杂度：O(1)
- 稳定性：不稳定

## 29. 排序算法对比总表

| 排序算法 | 平均时间复杂度 | 最好情况 | 最坏情况 | 空间复杂度 | 稳定性 |
| -------- | ------------- | -------- | -------- | ---------- | ------ |
| 冒泡排序 | O(n²) | O(n) | O(n²) | O(1) | 稳定 |
| 选择排序 | O(n²) | O(n²) | O(n²) | O(1) | 不稳定 |
| 插入排序 | O(n²) | O(n) | O(n²) | O(1) | 稳定 |
| 希尔排序 | 与增量有关 | 与增量有关 | 与增量有关 | O(1) | 不稳定 |
| 快速排序 | O(nlogn) | O(nlogn) | O(n²) | O(logn) | 不稳定 |
| 归并排序 | O(nlogn) | O(nlogn) | O(nlogn) | O(n) | 稳定 |
| 堆排序 | O(nlogn) | O(nlogn) | O(nlogn) | O(1) | 不稳定 |

## 30. 综合示例：完整测试程序

```c
#include <stdio.h>
#include <stdlib.h>

// ========== 链表操作 ==========
typedef struct Node {
    int data;
    struct Node* next;
} Node;

Node* createNode(int value) {
    Node* newNode = (Node*)malloc(sizeof(Node));
    if (newNode == NULL) return NULL;
    newNode->data = value;
    newNode->next = NULL;
    return newNode;
}

void insertAfter(Node* p, int value) {
    if (p == NULL) return;
    Node* s = createNode(value);
    s->next = p->next;
    p->next = s;
}

void printList(Node* head) {
    Node* p = head->next;
    while (p != NULL) {
        printf("%d ", p->data);
        p = p->next;
    }
    printf("\n");
}

// ========== 栈操作 ==========
#define MAX_SIZE 100

typedef struct {
    int data[MAX_SIZE];
    int top;
} Stack;

void initStack(Stack* s) {
    s->top = -1;
}

int push(Stack* s, int value) {
    if (s->top == MAX_SIZE - 1) return 0;
    s->data[++s->top] = value;
    return 1;
}

int pop(Stack* s, int* value) {
    if (s->top == -1) return 0;
    *value = s->data[s->top--];
    return 1;
}

// ========== 队列操作 ==========
typedef struct {
    int data[MAX_SIZE];
    int front;
    int rear;
} CircularQueue;

void initQueue(CircularQueue* q) {
    q->front = 0;
    q->rear = 0;
}

int enqueue(CircularQueue* q, int value) {
    if ((q->rear + 1) % MAX_SIZE == q->front) return 0;
    q->data[q->rear] = value;
    q->rear = (q->rear + 1) % MAX_SIZE;
    return 1;
}

int dequeue(CircularQueue* q, int* value) {
    if (q->front == q->rear) return 0;
    *value = q->data[q->front];
    q->front = (q->front + 1) % MAX_SIZE;
    return 1;
}

// ========== 二叉树操作 ==========
typedef struct TreeNode {
    int data;
    struct TreeNode* left;
    struct TreeNode* right;
} TreeNode;

TreeNode* createTreeNode(int value) {
    TreeNode* node = (TreeNode*)malloc(sizeof(TreeNode));
    if (node == NULL) return NULL;
    node->data = value;
    node->left = NULL;
    node->right = NULL;
    return node;
}

void inorder(TreeNode* root) {
    if (root == NULL) return;
    inorder(root->left);
    printf("%d ", root->data);
    inorder(root->right);
}

// ========== 排序操作 ==========
void bubbleSort(int arr[], int n) {
    for (int i = 0; i < n - 1; i++) {
        int flag = 0;
        for (int j = 0; j < n - 1 - i; j++) {
            if (arr[j] > arr[j + 1]) {
                int temp = arr[j];
                arr[j] = arr[j + 1];
                arr[j + 1] = temp;
                flag = 1;
            }
        }
        if (flag == 0) break;
    }
}

void printArray(int arr[], int n) {
    for (int i = 0; i < n; i++) {
        printf("%d ", arr[i]);
    }
    printf("\n");
}

// ========== 主函数 ==========
int main() {
    printf("=== 链表示例 ===\n");
    Node* head = createNode(0);
    insertAfter(head, 10);
    insertAfter(head->next, 20);
    insertAfter(head->next, 30);
    printf("链表：");
    printList(head);
    
    printf("\n=== 栈示例 ===\n");
    Stack s;
    initStack(&s);
    push(&s, 10);
    push(&s, 20);
    push(&s, 30);
    int val;
    pop(&s, &val);
    printf("出栈：%d\n", val);
    pop(&s, &val);
    printf("出栈：%d\n", val);
    
    printf("\n=== 队列示例 ===\n");
    CircularQueue q;
    initQueue(&q);
    enqueue(&q, 10);
    enqueue(&q, 20);
    enqueue(&q, 30);
    dequeue(&q, &val);
    printf("出队：%d\n", val);
    dequeue(&q, &val);
    printf("出队：%d\n", val);
    
    printf("\n=== 二叉树示例 ===\n");
    TreeNode* root = createTreeNode(1);
    root->left = createTreeNode(2);
    root->right = createTreeNode(3);
    root->left->left = createTreeNode(4);
    root->left->right = createTreeNode(5);
    printf("中序遍历：");
    inorder(root);
    printf("\n");
    
    printf("\n=== 排序示例 ===\n");
    int arr[] = {49, 38, 65, 97, 76, 13, 27};
    int n = sizeof(arr) / sizeof(arr[0]);
    printf("排序前：");
    printArray(arr, n);
    bubbleSort(arr, n);
    printf("排序后：");
    printArray(arr, n);
    
    return 0;
}
```

运行结果：
```
=== 链表示例 ===
链表：10 30 20

=== 栈示例 ===
出栈：30
出栈：20

=== 队列示例 ===
出队：10
出队：20

=== 二叉树示例 ===
中序遍历：4 2 5 1 3

=== 排序示例 ===
排序前：49 38 65 97 76 13 27
排序后：13 27 38 49 65 76 97
```

## 31. 常见面试题精选

### 31.1 链表相关

**题目1**：如何反转一个单链表？
答：使用三个指针（prev, cur, next）迭代反转，或使用递归反转。

**题目2**：如何检测链表中是否有环？
答：使用快慢指针，如果快指针追上慢指针则存在环。

**题目3**：如何找到链表的中间节点？
答：使用快慢指针，快指针每次走两步，慢指针每次走一步。

**题目4**：如何合并两个有序链表？
答：递归或迭代比较两个链表的头节点，将较小的节点接入结果链表。

### 31.2 栈和队列相关

**题目1**：如何使用两个栈实现一个队列？
答：一个栈用于入队，一个栈用于出队。出队时如果出队栈为空，将入队栈所有元素弹出压入出队栈。

**题目2**：如何使用两个队列实现一个栈？
答：一个队列为主队列，另一个为辅助队列。入栈时直接入主队列，出栈时将主队列除最后一个元素外全部移到辅助队列。

**题目3**：如何判断括号是否匹配？
答：使用栈，遇到左括号入栈，遇到右括号检查栈顶是否匹配。

### 31.3 二叉树相关

**题目1**：如何计算二叉树的高度？
答：递归计算左子树和右子树的高度，取较大值加1。

**题目2**：如何判断二叉树是否为二叉搜索树？
答：中序遍历二叉树，检查遍历序列是否递增。

**题目3**：如何判断二叉树是否对称？
答：递归判断左子树的左孩子与右子树的右孩子、左子树的右孩子与右子树的左孩子是否相等。

### 31.4 排序相关

**题目1**：快速排序的最坏情况是什么？
答：每次划分的基准值都是当前序列中的最大值或最小值，即序列已经有序或逆序。

**题目2**：归并排序为什么是稳定的？
答：在合并两个有序子序列时，当两个元素相等时，优先取左子序列的元素，保持相对顺序不变。

**题目3**：堆排序中建堆的时间复杂度是多少？
答：O(n)。

**题目4**：计数排序的适用条件是什么？
答：数据范围较小，且数据量较大。

## 32. 学习建议

1. **链表**：重点理解指针操作，画图辅助理解插入、删除和反转过程。多做手动画图练习。

2. **栈和队列**：理解LIFO和FIFO的区别，掌握顺序实现和链式实现，了解典型应用场景。

3. **二叉树**：重点掌握递归遍历（前序、中序、后序）和层序遍历，理解递归思想。多画树形图辅助理解。

4. **排序算法**：理解每种排序的核心思想，能够手动模拟排序过程，熟记时间复杂度、空间复杂度和稳定性。

5. **综合练习**：多做题，特别是手写代码题。从简单题开始，逐步过渡到复杂题。

6. **画图辅助**：数据结构学习中最有效的方法就是画图。画图可以帮助理解指针操作、递归调用和算法执行过程。