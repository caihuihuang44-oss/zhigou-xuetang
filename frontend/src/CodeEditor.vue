<template>
  <div class="code-editor" :class="{readonly:disabled}">
    <div class="editor-heading"><b>{{ language || 'C' }}</b><span role="status" aria-live="polite">{{ stateText.title }}</span><small>{{ modelValue.length }} / 10000 字符</small></div>
    <div class="editor-body">
      <pre ref="gutter" class="line-numbers" aria-hidden="true">{{ lineNumbers }}</pre>
      <textarea :value="modelValue" :disabled="disabled" :aria-label="label" maxlength="10000" spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" wrap="off" placeholder="在这里编写你的代码…" @input="$emit('update:modelValue',$event.target.value)" @keydown="editKey" @scroll="syncScroll" />
    </div>
    <small class="editor-help">{{ stateText.help }}</small>
  </div>
</template>

<script setup>
import { computed, ref, nextTick } from 'vue'
const props=defineProps({modelValue:{type:String,default:''},disabled:Boolean,status:{type:String,default:'editing'},language:{type:String,default:'C'},label:{type:String,default:'编写代码'}})
const emit=defineEmits(['update:modelValue'])
const gutter=ref(null)
const lineNumbers=computed(()=>Array.from({length:props.modelValue.split('\n').length},(_,index)=>index+1).join('\n'))
const stateText=computed(()=>({
  saving:{title:'正在保存代码',help:'正在确认提交结果，请稍候。'},
  pending:{title:'等待保存确认',help:'本次代码已保留，重试保存后再继续修改。'},
  saved:{title:'已保存的代码',help:'提交记录保留原始缩进与换行。'},
  readonly:{title:'只读代码',help:'当前代码仅供查看。'},
}[props.status] || (props.disabled
  ? {title:'暂时无法编辑',help:'当前代码暂不可编辑，尚未确认保存。'}
  : {title:'代码编辑区',help:'Tab 缩进 · Shift + Tab 取消缩进 · Enter 保留缩进 · 按 Esc 后 Tab 离开编辑区'})))
let leaveEditor=false
function syncScroll(event) { if(gutter.value)gutter.value.scrollTop=event.target.scrollTop }
function lineStart(value,offset) { return offset>0?value.lastIndexOf('\n',offset-1)+1:0 }
function changeIndent(value,start,end,unindent) {
  const first=lineStart(value,start), last=lineStart(value,end>start?end-1:end), edits=[]
  for(let at=first;at<=last;) {
    const remove=unindent?(value.slice(at).match(/^(?:\t| {1,4})/)?.[0].length || 0):0
    if(!unindent || remove)edits.push({at,remove,text:unindent?'':'    '})
    const next=value.indexOf('\n',at)
    if(next<0)break
    at=next+1
  }
  let changed=value
  for(const edit of [...edits].reverse())changed=changed.slice(0,edit.at)+edit.text+changed.slice(edit.at+edit.remove)
  function position(offset,isStart) {
    let delta=0
    for(const edit of edits) {
      if(offset<edit.at || (isStart && offset===edit.at && !edit.remove))break
      if(offset<edit.at+edit.remove)return edit.at+delta
      delta+=edit.text.length-edit.remove
    }
    return offset+delta
  }
  return {changed,start:position(start,true),end:position(end,false)}
}
async function editKey(event) {
  if(props.disabled)return
  if(event.key==='Escape'){leaveEditor=true;return}
  if(event.key==='Tab' && leaveEditor){leaveEditor=false;return}
  leaveEditor=false
  if(event.ctrlKey || event.metaKey || event.altKey || event.isComposing)return
  const element=event.target, start=element.selectionStart, end=element.selectionEnd, value=element.value
  let changed, nextStart, nextEnd
  if(event.key==='Tab' && (event.shiftKey || end>start)) {
    ({changed,start:nextStart,end:nextEnd}=changeIndent(value,start,end,event.shiftKey))
  }
  else if(event.key==='Tab') {
    changed=value.slice(0,start)+'    '+value.slice(end)
    nextStart=nextEnd=start+4
  }
  else if(event.key==='Enter') {
    const prefix=value.slice(lineStart(value,start),start)
    const insertion='\n'+(prefix.match(/^[\t ]*/)?.[0] || '')+(prefix.trimEnd().endsWith('{')?'    ':'')
    changed=value.slice(0,start)+insertion+value.slice(end)
    nextStart=nextEnd=start+insertion.length
  } else return
  event.preventDefault()
  if(changed.length>10000)return
  const direction=element.selectionDirection || 'none', scrollTop=element.scrollTop, scrollLeft=element.scrollLeft
  emit('update:modelValue',changed)
  await nextTick()
  element.setSelectionRange(nextStart,nextEnd,direction)
  element.scrollTop=scrollTop
  element.scrollLeft=scrollLeft
  syncScroll(event)
}
</script>

<style scoped>
.code-editor{border:1px solid #d5e3dd;border-radius:14px;overflow:hidden;background:#fbfdfb;min-width:0}.editor-heading{display:flex;align-items:center;gap:12px;padding:12px 16px;background:#eef5f1;font-size:12px;color:#688479}.editor-heading b{color:#347d6c;font-size:14px}.editor-heading small{margin-left:auto}.editor-body{display:flex;height:360px;min-width:0}.line-numbers,.editor-body textarea{font:14px/24px Consolas,'Courier New',monospace;margin:0;padding:16px 12px;tab-size:4;box-sizing:border-box}.line-numbers{color:#9aaea2;background:#f3f7f3;min-width:48px;text-align:right;overflow:hidden;user-select:none}.editor-body textarea{display:block;flex:1;min-width:0;width:100%;height:100%;resize:none;border:0;border-radius:0;color:#29483e;background:transparent;white-space:pre;overflow:auto;outline-offset:-3px;outline-color:#79a895}.editor-body textarea:disabled{opacity:1;-webkit-text-fill-color:#52695f;background:#f6f8f5}.editor-help{display:block;padding:9px 14px;border-top:1px solid #e3ece5;color:#81988b;font-size:11px}.readonly .editor-heading{background:#f2f5f0}@media(max-width:650px){.editor-body{height:300px}.editor-heading{gap:8px;padding:10px}.editor-body textarea{font-size:13px}}
</style>
