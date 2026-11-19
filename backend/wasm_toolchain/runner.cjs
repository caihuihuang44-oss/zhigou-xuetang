'use strict';
// Student C is compiled and executed only as WebAssembly. It never becomes JS
// and has no Node/WASI host filesystem, environment, process or network imports.
const {Worker, isMainThread, parentPort, workerData} = require('node:worker_threads');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const {limitMemory} = require('./limits.cjs');
const ROOT = __dirname;
const OUTPUT_LIMIT = 16384;

function asset(name) {
  const allowed = new Set(['clang','lld','memfs','sysroot.tar','shared.js']);
  if (!allowed.has(name)) throw Error('Unknown toolchain asset');
  const file = path.join(ROOT, name==='shared.js'?'vendor':'.runtime', name);
  return fs.readFileSync(file);
}
function buffer(name) {const b=asset(name);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);}
function verifyAssets() {
  const manifest=JSON.parse(fs.readFileSync(path.join(ROOT,'manifest.json'),'utf8'));
  for(const name of ['clang','lld','memfs','sysroot.tar','shared.js']) {
    if(crypto.createHash('sha256').update(asset(name)).digest('hex')!==manifest.files[name].sha256) throw Error('Toolchain integrity check failed');
  }
}
function supervise(data, timeout) {
  return new Promise(resolve=>{
    const worker=new Worker(__filename,{workerData:data,resourceLimits:{maxOldGenerationSizeMb:128,stackSizeMb:4}});
    let settled=false;
    const done=result=>{if(settled)return;settled=true;clearTimeout(timer);worker.terminate().finally(()=>resolve(result));};
    const timer=setTimeout(()=>done({status:'timeout',output:'',message:'运行超时，检查循环和递归的终止条件。'}),timeout);
    worker.once('message',done);
    worker.once('error',()=>done({status:'runtime_error',output:'',message:'运行超出内存限制或发生异常。'}));
    worker.once('exit',()=>done({status:'runtime_error',output:'',message:'隔离进程提前退出。'}));
  });
}
async function work() {
  let output='',stdout='',stderr='',writtenBytes=0;
  const write=s=>{if(output.length+s.length>OUTPUT_LIMIT)throw Error('OUTPUT_LIMIT');output+=s;};
  // This is fixed, hash-verified vendor JS, never student text.
  const vendor=asset('shared.js').toString('utf8').replace('return API;','API.MemFS = MemFS; return API;');
  const API=vm.runInNewContext(vendor+'\nAPI;',{
    WebAssembly,ArrayBuffer,Uint8Array,Uint32Array,console:{log(){}},canvas:null,ctx2d:null,
  });
  const decoders={1:new TextDecoder(),2:new TextDecoder()};
  API.MemFS.prototype.host_write=function(fd,iovs,iovsLen,written){
    if(fd!==1 && fd!==2)return 8;
    this.hostMem_.check();
    const bytes=this.hostMem_.u8,view=new DataView(bytes.buffer);
    iovs>>>=0;iovsLen>>>=0;written>>>=0;
    if(iovsLen>1024 || iovs+8*iovsLen>bytes.length || written+4>bytes.length)throw Error('Invalid output buffer');
    let size=0;
    for(let i=0;i<iovsLen;i++){
      const pointer=view.getUint32(iovs+8*i,true),length=view.getUint32(iovs+8*i+4,true);
      if(pointer+length>bytes.length)throw Error('Invalid output buffer');
      if(writtenBytes+length>OUTPUT_LIMIT)throw Error('OUTPUT_LIMIT');
      writtenBytes+=length;size+=length;
      const text=decoders[fd].decode(bytes.subarray(pointer,pointer+length),{stream:true});
      if(fd===1)stdout+=text;else stderr+=text;
    }
    view.setUint32(written,size,true);return 0;
  };
  const api=new API({readBuffer:async name=>workerData.stage==='compile'?buffer(name):new ArrayBuffer(0),
    compileStreaming:async name=>WebAssembly.compile(limitMemory(buffer(name),workerData.stage==='compile'?8192:1024)),hostWrite:write});
  api.hostLog=()=>{};
  api.hostLogAsync=async(_label,promise)=>promise;
  try {
    if(workerData.stage==='compile') {
      await api.ready;
      api.memfs.addFile('student.c',new TextEncoder().encode(workerData.code));
      api.memfs.addFile('harness.c',new TextEncoder().encode(workerData.harness));
      const clang=await api.getModule('clang');
      const flags=['-cc1','-emit-obj','-isysroot','/','-internal-isystem','/include','-internal-isystem','/lib/clang/8.0.1/include','-ferror-limit','8','-std=c11','-O0','-x','c'];
      const defines=(workerData.linkFlags || []).map(flag=>flag==='--wrap=malloc'?'-Dmalloc=__wrap_malloc':'-Dfree=__wrap_free');
      await api.run(clang,'clang',...flags,...defines,'-o','student.o','student.c');
      await api.run(clang,'clang',...flags,'-o','harness.o','harness.c');
      const lld=await api.getModule('lld');
      await api.run(lld,'wasm-ld','--no-threads','-z','stack-size=1048576','--max-memory=67108864',
        '-Llib/wasm32-wasi','lib/wasm32-wasi/crt1.o','student.o','harness.o','-lc','-o','program.wasm');
      const wasm=Uint8Array.from(api.memfs.getFileContents('program.wasm'));
      parentPort.postMessage({status:'compiled',output:(stderr+stdout+output).trim(),wasm});
    } else {
      // A fresh in-memory filesystem per case contains no project/user files.
      await api.ready;
      // Runtime does not need the compiler's headers or libraries in its filesystem.
      api.memfs.setStdinStr(workerData.stdin || '');
      const module=await WebAssembly.compile(limitMemory(workerData.wasm,1024));
      const app=await api.run(module,'program.wasm',String(workerData.caseInput));
      if(app)throw Error('Unsupported asynchronous execution');
      stdout+=decoders[1].decode();stderr+=decoders[2].decode();
      parentPort.postMessage({status:'finished',output:stdout.trim(),stderr:stderr.trim(),message:''});
    }
  } catch(error) {
    const status=error.message==='OUTPUT_LIMIT'?'output_limit':workerData.stage==='compile'?'compile_error':'runtime_error';
    // No native stack/path is returned to the caller.
    parentPort.postMessage({status,output:(workerData.stage==='compile'?stderr+stdout+output:stdout).slice(0,OUTPUT_LIMIT).replace(/\x1b\[[0-9;]*m/g,'').split('\n    at ')[0].trim(),stderr:stderr.slice(0,OUTPUT_LIMIT),
      message:status==='output_limit'?'输出超过限制，请检查循环或调试打印。':status==='compile_error'?'编译未通过，请按行号修改代码。':'运行异常，检查指针、数组边界和递归。'});
  }
}
async function main() {
  let input='';
  for await(const part of process.stdin){input+=part;if(input.length>200000)throw Error('Input too large');}
  const payload=JSON.parse(input);verifyAssets();
  const linkFlags=(payload.link_flags || []).map(flag=>flag.replace(/^-Wl,/,''));
  if(linkFlags.some(flag=>!['--wrap=malloc','--wrap=free'].includes(flag)))throw Error('Unsupported linker option');
  const compile=await supervise({stage:'compile',code:payload.code,harness:payload.harness,linkFlags},30000);
  if(compile.status!=='compiled'){process.stdout.write(JSON.stringify({...compile,status:compile.status==='timeout'?'compile_timeout':compile.status,cases:[]}));return;}
  const cases=[];
  for(let index=0;index<payload.cases.length;index++) {
    const test=payload.cases[index];
    const run=await supervise({stage:'run',wasm:compile.wasm,stdin:test.stdin || '',caseInput:test.input ?? String(index)},2000);
    cases.push({...run,passed:run.status==='finished' && run.output===test.expected.trim()});
  }
  process.stdout.write(JSON.stringify({status:'tested',compiler_output:compile.output,cases}));
}
if(isMainThread)main().catch(()=>{process.stdout.write(JSON.stringify({status:'unavailable',cases:[],message:'隔离编译环境暂时不可用。'}));process.exitCode=1;});
else work().catch(()=>parentPort.postMessage({status:'runtime_error',output:'',message:'隔离环境无法初始化。'}));
