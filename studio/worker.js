// PYODIDE_RUNTIME
const binary=name=>Uint8Array.from(atob(bundle[name]),c=>c.charCodeAt(0));
self.fetch=async url=>{
  const name=String(url).split('/').pop();
  if(!Object.hasOwn(bundle,name))throw Error('Unavailable offline resource');
  const mime=name.endsWith('.wasm')?'application/wasm':name.endsWith('.json')?'application/json':'application/octet-stream';
  return new Response(binary(name),{headers:{'Content-Type':mime}});
};
const ready=(async()=>{
  const py=await loadPyodide({indexURL:'https://offline.invalid/'});
  for(const name of Object.keys(bundle))if(name.endsWith('.py'))py.FS.writeFile(name,binary(name));
  py.runPython('import json\nfrom studio_core import inspect_score,inspect_all\nfrom local_chart import generate\nfrom studio_core import validate_records');
  return py;
})();
self.onmessage=async({data:{path,body,id}})=>{
  try{
    const py=await ready;
    let value;
    if(path==='start')value={example,lessons,geometry:false,browser:true,missing:[]};
    else{
      const fn={check:'inspect_score',all:'inspect_all',generate:'generate',validate:'validate_records'}[path];
      if(!fn||typeof fn!=='string')throw Error('Invalid operation');
      py.globals.set('raw_request',JSON.stringify(body));
      try{value=JSON.parse(py.runPython('json.dumps('+fn+'(json.loads(raw_request)), allow_nan=False)'))}
      finally{py.globals.delete('raw_request')}
    }
    postMessage({id,value});
  }catch(e){postMessage({id,error:String(e.message||e).trim().split('\n').slice(-1)[0]})}
};
