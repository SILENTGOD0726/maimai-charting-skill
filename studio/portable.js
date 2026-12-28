"use strict";
// The browser package runs the same Python checkers as the skill in a dedicated worker.
const offlineApi=(()=>{
  let seq=0, fail=null;
  const pending=new Map();
  const src=document.querySelector('#worker-code');
  const url=URL.createObjectURL(new Blob([src.textContent],{type:'text/javascript'}));
  const worker=new Worker(url);
  src.remove();
  function stop(s){
    fail=Error('离线引擎启动失败，请用新版桌面 Chrome、Edge 或 Firefox 打开解压后的 HTML。'+s);
    for(const {reject} of pending.values())reject(fail);
    pending.clear();
  }
  worker.onerror=e=>stop(e.message||'');
  worker.onmessage=({data})=>{
    const pair=pending.get(data.id);
    if(!pair)return;
    pending.delete(data.id);
    if(data.error)pair.reject(Error(data.error));else pair.resolve(data.value);
  };
  return (path,body)=>{
    if(fail)return Promise.reject(fail);
    if(path==='quit'){worker.terminate();URL.revokeObjectURL(url);return Promise.resolve({ok:true})}
    return new Promise((resolve,reject)=>{
      const id=++seq;pending.set(id,{resolve,reject});worker.postMessage({id,path,body});
    });
  };
})();
