import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
import {computed,ref,nextTick,reactive} from 'vue'
import {parse} from '@vue/compiler-sfc'

const source=readFileSync(new URL('../src/CodeEditor.vue',import.meta.url),'utf8')
const script=parse(source).descriptor.scriptSetup.content.replace(/^import .*$/gm,'')
function editor(value,options={}) {
  const props=reactive({modelValue:value,disabled:false,status:'editing',...options}),emitted=[]
  const element={value,selectionStart:0,selectionEnd:0,selectionDirection:'none',scrollTop:72,scrollLeft:24,
    setSelectionRange(start,end,direction){this.selectionStart=start;this.selectionEnd=end;this.selectionDirection=direction;this.scrollTop=0;this.scrollLeft=0}}
  const context=vm.createContext({computed,ref,nextTick,defineProps:()=>props,defineEmits:()=>((name,changed)=>{
    emitted.push([name,changed]);props.modelValue=changed;element.value=changed
  })})
  vm.runInContext(script,context)
  const run=code=>vm.runInContext(code,context)
  run('gutter.value={scrollTop:72}')
  return {props,element,emitted,run,
    select(start,end=start,direction='none'){Object.assign(element,{selectionStart:start,selectionEnd:end,selectionDirection:direction})},
    async key(key,extra={}){let prevented=false;context.event={key,target:element,preventDefault(){prevented=true},...extra};await run('editKey(event)');return prevented},
  }
}

test('Tab on selected lines preserves all code and indents the selected block',async()=>{
  const e=editor('first();\nsecond();\nthird();')
  e.select(0,18)
  assert.equal(await e.key('Tab'),true)
  assert.equal(e.element.value,'    first();\n    second();\nthird();')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd],[0,26])
})

test('selection ending at the beginning of the following line excludes that line',async()=>{
  const e=editor('a();\nb();\nc();')
  e.select(1,5)
  await e.key('Tab')
  assert.equal(e.element.value,'    a();\nb();\nc();')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd],[5,9])
})

test('block indentation includes empty lines and supports a backward selection',async()=>{
  const e=editor('a\n\nb')
  e.select(0,4,'backward')
  await e.key('Tab')
  assert.equal(e.element.value,'    a\n    \n    b')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd,e.element.selectionDirection],[0,16,'backward'])
  assert.equal(e.element.scrollTop,72)
  assert.equal(e.element.scrollLeft,24)
  assert.equal(e.run('gutter.value.scrollTop'),72)
  await e.key('Tab',{shiftKey:true})
  assert.equal(e.element.value,'a\n\nb')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd,e.element.selectionDirection],[0,4,'backward'])
})

test('Shift + Tab removes at most four leading spaces or one tab on each selected line',async()=>{
  const value='        a();\n\t\tb();\n  c();\nd();'
  const e=editor(value)
  e.select(0,value.length)
  await e.key('Tab',{shiftKey:true})
  assert.equal(e.element.value,'    a();\n\tb();\nc();\nd();')
  assert.equal(e.element.selectionStart,0)
  assert.equal(e.element.selectionEnd,e.element.value.length)
})

test('Shift + Tab with a cursor unindents the current line and clamps a cursor in removed whitespace',async()=>{
  const e=editor('a();\n    b();\n    c();')
  e.select(7)
  await e.key('Tab',{shiftKey:true})
  assert.equal(e.element.value,'a();\nb();\n    c();')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd],[5,5])
  e.select(e.element.value.length)
  await e.key('Tab',{shiftKey:true})
  assert.equal(e.element.value,'a();\nb();\nc();')
  assert.equal(e.element.selectionStart,e.element.value.length)
})

test('single cursor Tab inserts four spaces without affecting neighboring text',async()=>{
  const e=editor('return x;')
  e.select(7)
  await e.key('Tab')
  assert.equal(e.element.value,'return     x;')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd],[11,11])
})

test('Tab on part of a single line indents the line instead of deleting the selection',async()=>{
  const e=editor('int count = 1;')
  e.select(4,9)
  await e.key('Tab')
  assert.equal(e.element.value,'    int count = 1;')
  assert.equal(e.element.value.slice(e.element.selectionStart,e.element.selectionEnd),'count')
})

test('Enter retains leading indentation and adds a level after an opening brace',async()=>{
  const e=editor('    if (ok) {\n}')
  e.select(13)
  await e.key('Enter')
  assert.equal(e.element.value,'    if (ok) {\n        \n}')
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd],[22,22])
  const beginning=editor('    a();\nb();')
  await beginning.key('Enter')
  assert.equal(beginning.element.value,'\n    a();\nb();')
})

test('indent exceeding the character limit leaves text and selection completely unchanged',async()=>{
  const e=editor('x'.repeat(9998))
  e.select(2,9998,'backward')
  assert.equal(await e.key('Tab'),true)
  assert.equal(e.emitted.length,0)
  assert.equal(e.element.value,'x'.repeat(9998))
  assert.deepEqual([e.element.selectionStart,e.element.selectionEnd,e.element.selectionDirection],[2,9998,'backward'])
  assert.equal(e.element.scrollTop,72)
  const boundary=editor('x'.repeat(9996))
  await boundary.key('Tab')
  assert.equal(boundary.element.value.length,10000)
})

test('a block over the limit is not partially indented and unindent still works at the limit',async()=>{
  const value='    '+('x'.repeat(9994))+'\ny'
  const e=editor(value)
  e.select(0,value.length)
  await e.key('Tab')
  assert.equal(e.emitted.length,0)
  await e.key('Tab',{shiftKey:true})
  assert.equal(e.element.value,value.slice(4))
})

test('disabled and composing edits cannot change code, and Esc then Tab leaves the editor',async()=>{
  const e=editor('int x;',{disabled:true})
  assert.equal(await e.key('Tab'),false)
  assert.equal(e.emitted.length,0)
  e.props.disabled=false
  assert.equal(await e.key('Tab',{isComposing:true}),false)
  assert.equal(await e.key('Tab',{ctrlKey:true}),false)
  await e.key('Escape')
  assert.equal(await e.key('Tab'),false)
  assert.equal(e.emitted.length,0)
  assert.equal(await e.key('Tab'),true)
  assert.equal(e.element.value,'    int x;')
})

test('saved wording depends on explicit save status, never merely on disabled editing',()=>{
  const e=editor('',{disabled:true})
  assert.doesNotMatch(e.run('stateText.value.title'),/已保存/)
  e.props.status='saving'
  assert.equal(e.run('stateText.value.title'),'正在保存代码')
  e.props.status='pending'
  assert.equal(e.run('stateText.value.title'),'等待保存确认')
  e.props.status='readonly'
  assert.equal(e.run('stateText.value.title'),'只读代码')
  e.props.status='saved'
  assert.equal(e.run('stateText.value.title'),'已保存的代码')
  assert.match(source,/stateText\.title/)
  assert.match(source,/Shift \+ Tab/)
})
