"use strict";
const $=id=>document.getElementById(id), el=(tag,text,cls)=>{
  const x=document.createElement(tag); if(text!==undefined)x.textContent=text;
  if(cls)x.className=cls;return x;
};
const btn=(s,fn,cls)=>{const b=el("button",s,cls); b.onclick=fn;return b};
let config, song, songURL, plan, result, prev, selectedTime=null, lessons=[], editing=null, changed=false, dirty=false, busy=false;
// The session key is issued by the loopback server. No browser storage or remote API.
const key=document.querySelector('meta[name=studio-key]').content;
async function api(path,body={}) {
  const response=await fetch('/'+path,{method:'POST',headers:{'X-Studio-Key':key},
    body:body instanceof File?body:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw Error(data.error||"本机服务已关闭，请重新启动。");
  return data;
}
function message(s=''){$('error').hidden=!s;$('error').textContent=s}
function friendly(e){
  const s=String(e.message||e);
  const mapping=[
    ['Failed to fetch','本机服务未连接。请重新打开写谱室，先将未保存的内容导出。'],
    ['missing standalone E','谱面末尾缺少独立的 E。先确认 HOLD 和滑星已结束，留出空拍后再补 E。'],
    ['empty pseudo EACH','反引号之间有空组，无法确定这列的延迟。请回原编辑器确认，避免把两颗音当成同一拍。'],
    ['positive value required','时值必须大于零。请核对本格的分母和时值，保留原件，不要把未知写法直接删掉。'],
    ['unsupported slide segment','无法解析这段连锁滑星，请核对每段时值及 BREAK 标记的位置。'],
    ['unsupported note','这处记法暂时无法解析。请核对原文，特殊记法需用对应编辑器确认。'],
    ['explicit grid','请在开头给出 BPM 和分音，例如 (120){4}。'],
    ['draft note','手标模式要求每颗音都有 L: 或 R:。普通谱请取消勾选。'],
    ['drafts must','多难度文件请关闭手标模式，或单独粘贴一张手标稿。'],
    ['8 to 900','音频需要 8 秒到 15 分钟，请检查所选文件。'],
    ['ffmpeg could','FFmpeg 解码失败，请确认音频可以播放且格式受支持。'],
    ['duplicate lesson','经验编号重复，或复测状态不受支持。'],
    ['unknown lesson','找不到对应的配置类型，请检查 trigger。'],
    ['lesson','请检查经验文件字段与长度。'],
    ['unsupported','这个写法暂未支持，请在配套编辑器中复核。']
  ];
  const found=mapping.find(([token])=>s.includes(token));
  return found?found[1]+'\n'+s.slice(0,230):s.slice(0,350);
}
function tab(id){
  message();document.querySelectorAll('section').forEach(x=>x.hidden=x.id!==id);
  document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('active',x.dataset.tab===id));
  (id==='review'?$('playerReview'):$('drop').parentNode).insertBefore($('player'),id==='review'?null:$('dep'));
  if(id==='notes')$('audio').pause();
  window.scrollTo(0,0);
}
document.querySelectorAll('nav button').forEach(x=>x.onclick=()=>tab(x.dataset.tab));
function save(name,body,type='text/plain'){
  const a=el('a');a.href=URL.createObjectURL(new Blob([body],{type:type+';charset=utf-8'}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
function jsonSave(name,data){save(name,JSON.stringify(data,null,2),'application/json')}
function warnLeave(){return (dirty||changed||$('evidence').value.trim()||$('advice').value.trim())&&!confirm('尚有未导出的谱面修改或复盘记录。确定放弃并退出吗？')}
window.addEventListener('beforeunload',e=>{if(changed||dirty||$('advice')?.value.trim()||$('evidence')?.value.trim()){e.preventDefault();e.returnValue=''}});
$('quit').onclick=async()=>{
  if(warnLeave())return;
  try{await api('quit');$('audio').pause();changed=dirty=false;
  document.body.replaceChildren(el('p','已关闭本机写谱室，可以关闭此页。','fine'))}catch(e){message(friendly(e))}
};
const labels={duplicate_tap:"同一外键重复放置 TAP",run_into_pair:'单点串接双押',slide_into_pair:'滑尾接双押',hand_overlap:'同一只手被重复占用',
  impossible_transfer:'同手零时间跨键',cut_by_E:'结束标记截断动作',no_tail_margin:'末尾没有余量',
  zero_transfer:'松手与下一拍同刻',hold_tail_contact:'长押释放时同区输入',short_transfer:'回位距离较远',
  task_pressure:'可能同时占用三只手',repeat_or_overlap:'同区连续输入',launch_contact:'同点拍划',
  path_launch:'起滑处有输入',near_tail:'滑尾附近有输入',path_contact:'轨迹可能蹭键',path_pair:'两条滑轨接近',fan_manual:'扇形滑星需复核'};
const tips={duplicate_tap:"同一拍同一键写了两颗 TAP。删去重复键，或确认另一颗本应放在哪一键。",hand_overlap:'先查另一只手是否空闲，再决定换手或删减副任务。',impossible_transfer:'换手接下一颗，或调整上一动作的结束位置和时值。',cut_by_E:'延后 E，确保最后一个动作完整结束。',no_tail_margin:'在 E 前补空拍，再按播放器验证。',
zero_transfer:'核对松手重打和掌形，确认能否合为一个动作。',near_tail:'核对到尾时机和下一颗 TAP 的感应区。',task_pressure:'逐手核对长押、滑动和同拍输入，近区多点需实测。',repeat_or_overlap:'先区分有意的纵连和被占用的键位。',short_transfer:'确认上一个出口能否接到新位置。',launch_contact:'检查能否顺势拍划，不必一律删键。',path_contact:'沿滑轨核对掌形和经过时间，确认是否提前触发。'};
const names={1:'EASY',2:'BASIC',3:'ADVANCED',4:'EXPERT',5:'MASTER',6:'Re:MASTER',7:'宴'};
const warnings={weak_periodicity:'周期性偏弱，暂不自动定 BPM。',insufficient_onsets:'有效起音太少，请检查静音或音源。',weak_beat_phase:'强拍位置不明确。',possible_offbeat_accent:'局部可能突出反拍，请回听后再决定偏移。',local_tempo_disagreement:'局部速度有分歧，需分段对轴。',verify_half_or_double_time:'发现半速或倍速候选，请听实际乐句分组。',check_alignment_or_tempo_changes:'前中后拍位需复查。',insufficient_local_tempo:'部分片段太短或节奏不明显，无法确认速度是否稳定。'};
const sec=t=>Number(t).toFixed(3)+' 秒';
// Audio stays in the browser for playback. Analysis receives the selected file only.
function play(t){
  if(!song)return message('请先在音频起谱页选择配套音源。');
  const audio=$('audio');
  if(t>=audio.duration)return message('该时刻超出音频，请检查剪辑和偏移。');
  audio.currentTime=Math.max(t-1.5,0);audio.play().catch(()=>message('浏览器无法播放此音频，请换用支持的格式。'));
}
function setSong(file){
  if(!file||busy)return;
  if(!file.type.startsWith('audio/')&&!/\.(wav|mp3|ogg|aac|m4a|flac|aiff)$/i.test(file.name))return message('这里请选择音频。maidata.txt 请在自制谱检查页打开。');
  if(!file.size||file.size>160*1024*1024)return message('请选择有效音频文件，最大 160 MB。');
  message();plan=null;song=file;$('songName').textContent=file.name;
  $('briefBox').hidden=$('plan').hidden=true;$('player').hidden=false;
  if(songURL)URL.revokeObjectURL(songURL);
  $('audio').src=songURL=URL.createObjectURL(file);
  $('analyze').disabled=!config||!!config.missing.length;
  $('playAt').disabled=selectedTime===null;
}
$('track').onchange=e=>setSong(e.target.files[0]);
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('over')};
$('drop').ondragleave=()=>$('drop').classList.remove('over');
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('over');setSong(e.dataTransfer.files[0])};
function renderPlan(){
  const p=$('plan');p.replaceChildren();p.hidden=false;
  const grid=plan.grid;
  p.append(el('h2','整曲回听 · '+sec(plan.duration_s)));
  if(grid)p.append(el('div',grid.bpm+' BPM 候选','big'),el('p','其他候选　'+(plan.tempo_candidates.slice(1).map(x=>x.bpm).join(' / ')||'无')+'　·　拍点相位 '+sec(grid.anchor_s)+'，不等于首音或 &first。'));
  if(plan.warnings.length)p.append(el('div',plan.warnings.map(x=>warnings[x]||x).join(' '),'warn'));
  if(!grid)return;
  const checks=el('div',undefined,'chips');
  plan.checkpoints.forEach((x,i)=>checks.append(btn(['前段','中段','后段'][i]+'　'+(x.local_bpm??'待核对')+' · '+(x.phase_delta_ms==null?'相位未知':x.phase_delta_ms+' ms'),()=>play(x.start_s))));
  p.append(checks,el('h3','选择一段回听'),el('small','每 32 拍分组，柱高表示相对响度。首尾可不足一组。点击后提前 1.5 秒播放。'));
  const bars=el('div',undefined,'bars'),info=el('div',undefined,'chips');
  const max=Math.max(...plan.spans.map(x=>x.rms_dbfs??-100));
  plan.spans.forEach((x,i)=>{
    let b=btn('',()=>{for(const a of bars.children)a.classList.remove('active');b.classList.add('active');
      info.replaceChildren(el('strong',sec(x.start_s)+' – '+sec(x.end_s)),...x.listen_s.map(t=>btn('▶ '+sec(t),()=>play(t))));play(x.start_s)});
    b.style.height=Math.max(7,100+((x.rms_dbfs??-100)-max)*3)+'%';b.title='第 '+(i+1)+' 组 · '+sec(x.start_s);b.setAttribute('aria-label',b.title);bars.append(b);
  });
  p.append(bars,info,btn('保存分析 JSON',()=>jsonSave('audio-plan.json',plan)));
}
$('analyze').onclick=async()=>{
  if(!song||busy)return;
  $('briefBox').hidden=true;
  busy=true;message();$('analyze').disabled=true;$('analyze').textContent='正在分析…';$('track').disabled=true;
  try{plan=await api('audio',song);renderPlan();$('briefBox').hidden=true;$('plan').scrollIntoView({block:'nearest'})}
  catch(e){message(friendly(e))}finally{busy=false;$('analyze').disabled=false;$('track').disabled=false;$('analyze').textContent='重新分析'}
};
for(const id of ['brief','scope','level'])$(id).oninput=()=>{$('briefBox').hidden=true};
$('makeBrief').onclick=()=>{
  const x=plan?.grid;
  const timing=x?'本地候选 BPM '+x.bpm+'，拍点相位 '+x.anchor_s+' 秒。请回听确认拍位、偏移和变速，不能把相位当作 &first。':'请自行识别 BPM、偏移与变速。';
  $('prompt').value=['请用 $maimai-charting 为我上传的'+(song?song.name:'音频')+'写谱。目标为 '+$('level').value+'，范围为'+$('scope').value+'。',timing,...(plan?.warnings||[]).map(w=>warnings[w]),...(plan?.checkpoints||[]).map(c=>sec(c.start_s)+' 至 '+sec(c.end_s)+'，局部 BPM '+(c.local_bpm??'待核对')+'，相位差 '+(c.phase_delta_ms==null?'不确定':c.phase_delta_ms+' ms')),$('brief').value.trim()||'请按曲风安排代表配置、休息段与高潮，重复句保留辨识度。','交付可编辑的 maidata.txt。复核双手接续、蹭键和撞尾，分别说明已验证和待试听、试玩的部分。'].filter(Boolean).join('\n');
  $('briefBox').hidden=false;$('briefBox').scrollIntoView({block:'nearest'});$('copy').textContent='复制要求';
};
$('sendHint').onclick=async()=>{try{await navigator.clipboard.writeText($('hint').value);$('sendHint').textContent='已复制'}catch{$('hint').select();message('已选中问题，请按 Ctrl+C 复制。')}};
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText($('prompt').value);$('copy').textContent='已复制'}catch{$('prompt').select();message('已选中全文，请按 Ctrl+C 复制。')}};
$('saveBrief').onclick=()=>save('chart-request.txt',$('prompt').value);
// Editing a note or changing a chart slot must invalidate every export and time link.
function stale(){
  $('askBox').hidden=true;result=null;selectedTime=null;$('export').disabled=$('report').disabled=$('playAt').disabled=true;
  $('results').replaceChildren(el('h2','待检查'),el('p','内容或选项已变更，请重新检查。','muted'));
}
function replaceScore(text,draft){
  if(changed&&!confirm('当前编辑尚未另存，确认换一张谱？'))return false;
  changed=false;prev=null;$('source').value=text.replace(/^\uFEFF/,'');$('draft').checked=draft;
  $('slot').replaceChildren(new Option('自动选难度',''));stale();return true;
}
function showLine(line, column){
  if(!line)return;
  const box=$('source'),lines=box.value.split('\n');
  const start=lines.slice(0,line-1).reduce((n,s)=>n+s.length+1,0);
  box.focus({preventScroll:true});const row=lines[line-1]||'';
  const offset=Math.max(0,(column||1)-1), comma=row.indexOf(',',offset);
  box.setSelectionRange(start+offset,start+(column&&comma>=0?comma:row.length));
  const mirror=box.cloneNode();mirror.removeAttribute('id');
  mirror.style.cssText='position:absolute;visibility:hidden;left:0;top:0;padding:10px 12px;font:'+getComputedStyle(box).font+';width:'+box.offsetWidth+'px;height:1px;line-height:'+getComputedStyle(box).lineHeight+';overflow-y:scroll';
  mirror.value=box.value.slice(0,start+offset);document.body.append(mirror);box.scrollTop=Math.max(0,mirror.scrollHeight-box.clientHeight/2);mirror.remove();
}
function slotOptions(d){
  $('slot').replaceChildren(...d.slots.map(s=>new Option(s==='chart'?'当前片段':(names[s.slice(6)]||'难度')+' · '+s.slice(6),s)));
  $('slot').value=d.selected;
}
function render(d){
  const box=$('results');box.replaceChildren(el('h2','检查结果'));
  const groups={block:[],risk:[],info:[],learn:[]};
  const eventsByCell=new Map();
  for(const event of d.events){
    if(!eventsByCell.has(event.cell))eventsByCell.set(event.cell,[]);
    eventsByCell.get(event.cell).push(event);
  }
  for(const f of d.flags)groups[f.level].push(f);
  for(const r of d.lessons.matches)for(const o of r.occurrences)groups.learn.push({...o,code:r.trigger,advice:r.check,evidence:r.evidence});
  const summary=d.blocked?'当前手顺或结尾需要修改。':'没有触发阻断规则，仍需确认取音和手感。';
  box.append(el('div',summary,d.blocked?'warn':'fine'));
  const diff=prev&&prev.selected===d.selected&&prev.hands_labelled===d.hands_labelled;
  if(diff){
    const count=(r,l)=>r.flags.filter(x=>x.level===l).length;
    box.append(el('p','上次 → 本次　阻断 '+count(prev,'block')+' → '+groups.block.length+'　复查 '+count(prev,'risk')+' → '+groups.risk.length,'muted'));
  }
  box.append(el('p','末个动作 '+sec(d.last_action)+' · '+(d.hands_labelled?'已按手标检查':'未指定左右手')+' · '+(d.geometry==='sampled'?'已采样轨迹':'未查沿途感应')+(d.first_assumed?' · 缺 &first，暂按 0 秒':''),'muted'));
  if(d.pseudo_each_cells?.length||d.comment_lines?.length||d.instant_hold_cells?.length||d.alternate_break_cells?.length)
    box.append(el('p','兼容读取　伪 EACH '+d.pseudo_each_cells.length+' 格 · 整行注释 '+d.comment_lines.length+' 行 · 简写 HOLD '+d.instant_hold_cells.length+' 格 · 特殊 BREAK '+d.alternate_break_cells.length+' 格。保留原文，请在目标播放器复核。','muted'));
  if(d.lessons.unavailable.length)box.append(el('p','条件不足，无法匹配 '+d.lessons.unavailable.length+' 条经验。请核对手标或轨迹采样。','muted'));
  const tabs=el('div',undefined,'chips'),list=el('div',undefined,'list');
  box.append(tabs,list);
  for(const [k,name] of Object.entries({block:'阻断',risk:'复查',info:'提示',learn:'经验'})){
    const items=groups[k].sort((a,b)=>a.time-b.time);
    const b=btn(name+' '+items.length,()=>{
      for(const q of tabs.children)q.classList.toggle('active',q===b);
      list.replaceChildren();$('askBox').hidden=true;selectedTime=null;$('playAt').disabled=true;
      if(!items.length)list.append(el('p',k==='learn'?'当前没有匹配的复测记录。可在试玩复盘页导入。':'这一类没有提示。','muted'));
      for(const f of items){
        const lines=[...new Set((f.source||[]).map(s=>s.line))];
        const loc=lines.length?'第 '+lines.join('、')+' 行':'格 '+f.cells.join(' → ');
        const item=btn('',()=>{
          for(const q of list.children)q.classList.toggle('selected',q===item);
          selectedTime=f.time;$('playAt').disabled=!song;
          if(lines.length)showLine(f.source.at(-1).line,f.source.at(-1).column);
          else{
            const src=d.source_cells[f.cells.at(-1)];
            if(src)showLine(src.line);
          }
          const detail=item.querySelector('code');if(detail)detail.hidden=!detail.hidden;
          $('hint').value=['请用 $maimai-charting 检查随附谱面的 '+sec(f.time)+' 附近，'+loc+'。','难度槽 '+d.selected+'，格号 '+f.cells.join('、')+'，涉及音符 '+[...new Set(ev.map(x=>x.note))].join('、')+'。',labels[f.code]||f.code,'请结合前后两拍，先区分实际冲突和可共用的动作，再给改动最小的方案。保留其他已认可的配置。'].join(' ');
          $('sendHint').textContent='复制问题描述';$('askBox').hidden=false;
        },'item '+k);
        item.append(el('b',sec(f.time)+' · '+(labels[f.code]||f.code)),el('span',loc+'　'+(f.notes||f.pads||[]).join(' → ')+(f.gap_s!=null?'　间隔 '+Math.round(f.gap_s*1000)+' ms':'')));
        item.append(el('span',f.advice||tips[f.code]||'结合前后动作，在编辑器里核对。'));
        const ev=f.cells.flatMap(c=>eventsByCell.get(c)||[]);
        if(ev.length||f.evidence){
          const code=el('code',(f.evidence?f.evidence+'\n':'')+ev.slice(0,8).map(e=>(e.hand||'·')+' '+e.note+'  '+sec(e.start)+(e.end>e.start?' → '+sec(e.end):'')).join('\n'));
          code.hidden=true;item.append(code);
        }
        list.append(item);
      }
    });tabs.append(b);
  }
  tabs.children[Math.max(0,Object.values(groups).findIndex(a=>a.length))].click();
  prev=d;
}
async function check(){
  if(busy)return message('请等当前分析完成。');
  message();stale();busy=true;
  const controls=['check','draft','source','slot','example','problem','open','add','openLessons','demo','goReview','analyze'];
  const old=controls.map(k=>$(k).disabled);controls.forEach(k=>$(k).disabled=true);
  $('check').textContent='检查中…';
  try{
    const d=await api('check',{text:$('source').value,draft:$('draft').checked,slot:$('slot').value,lessons});
    slotOptions(d);
    if(d.error){
      const heading=d.line?'第 '+d.line+' 行 · ':''; $('results').replaceChildren(el('h2','未完成检查'),el('div',heading+friendly(d.error),'warn'));
      if(Number.isInteger(d.append_at))$('results').append(btn('仅在编辑区补 E 并重查',()=>{
        const raw=Array.from($('source').value.replace(/^\uFEFF/,''));
        const left=raw.slice(0,d.append_at).join('');
        $('source').value=left+(left.endsWith(',')?'':',')+'\nE'+raw.slice(d.append_at).join('');
        changed=true;check();
      }));
      if(d.line)setTimeout(()=>showLine(d.line),0);return;
    }
    result=d;render(d);$('export').disabled=d.blocked;$('report').disabled=false;
  }catch(e){$('results').replaceChildren(el('h2','未完成检查'),el('div',friendly(e),'warn'))}
  finally{busy=false;controls.forEach((k,i)=>$(k).disabled=old[i]);$('check').textContent='检查谱面'}
}
$('source').oninput=()=>{
  if($('source').value.startsWith('\uFEFF'))$('source').value=$('source').value.slice(1);
  changed=true;
  if($('slot').value&&$('slot').value!=='chart'&&!$('source').value.includes('&'+$('slot').value+'='))$('slot').replaceChildren(new Option('自动选难度',''));
  if($('slot').value==='chart'&&$('source').value.includes('&inote_'))$('slot').replaceChildren(new Option('自动选难度',''));
  stale()
};
$('draft').onchange=stale;$('slot').onchange=stale;
$('open').onclick=()=>$('score').click();
$('score').onchange=async e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return;
  try{
    if(f.size>2000000)throw Error('谱面过长，请拆成单一难度。');
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
    if(replaceScore(text,/(?:^|[\s,}/])(?:L|R)(?:>[LR])?:/.test(text)))await check();
  }catch(e){message('请选择 UTF-8 谱面。'+friendly(e))}
};
$('example').onclick=()=>{if(config&&replaceScore(config.example,true))check()};
$('demo').onclick=()=>{tab('review');$('example').click()};
$('problem').onclick=()=>{if(replaceScore('&title=回位练习\n&first=0\n&inote_5=\n(120){4}L:1h[4:1],\nL:5,,,\nE',true))check()};
$('check').onclick=check;
$('export').onclick=()=>{if(!result||result.blocked)return;save('maidata.txt',result.plain??$('source').value);if(!result.hands_labelled)changed=false};
$('rawSave').onclick=()=>{if(!$('source').value.trim())return message('编辑区还是空的。');save('editing.draft.txt',$('source').value);changed=false};
$('report').onclick=()=>{if(result)jsonSave('chart-review.json',result)};
$('audio').onerror=()=>{if(song)message('浏览器不能直接播放这个文件。可以继续尝试本机分析，或换用 WAV、MP3 回听。')};
$('playAt').onclick=()=>{if(selectedTime!==null)play(selectedTime)};
$('backAudio').onclick=()=>tab('music');
const states={pending:'待验证',retested:'已复测',rejected:'已被反例推翻'};
for(const [k,v] of Object.entries(labels))$('trigger').add(new Option(v,k));
// Practice records live in this tab until the user saves a JSON copy.
function showRecords(){
  const root=$('records');root.replaceChildren();$('saveLessons').disabled=!lessons.length;
  if(!lessons.length)root.append(el('p','还没有记录。可以先用样例看看怎样复用经验。'),btn('加载示例记录',()=>{lessons=structuredClone(config.lessons);showRecords();stale()}));
  for(const [i,r] of lessons.entries()){
    let x=el('div',undefined,'item');
    x.append(el('b',labels[r.trigger]+' · '+states[r.status]),el('span',r.check),el('p',r.evidence,'muted'),btn('编辑',()=>{
      if(($('advice').value||$('evidence').value)&&!confirm('放弃表单中还没保存的修改？'))return;editing=i;$('trigger').value=r.trigger;$('state').value=r.status;$('advice').value=r.check;$('evidence').value=r.evidence;
      $('noteHeading').textContent='编辑这条经验';$('add').textContent='保存修改';$('advice').focus()
    },'link'));root.append(x)
  }
}
function resetRecord(){
  editing=null;$('advice').value=$('evidence').value='';$('state').value='pending';$('noteHeading').textContent='写一条经验';$('add').textContent='加入本次复盘';
}
$('clearRecord').onclick=()=>{if(confirm('清空当前表单？已加入列表的记录不变。'))resetRecord()};
$('add').onclick=async()=>{
  const entry={id:editing==null?'note-'+Date.now():lessons[editing].id,trigger:$('trigger').value,status:$('state').value,check:$('advice').value.trim(),evidence:$('evidence').value.trim()};
  if(!entry.check||!entry.evidence)return message('请写下下次要查什么和本次证据。没有复测时请选“待验证”。');
  const rows=lessons.slice();rows[editing??rows.length]=entry;
  try{await api('validate',rows);lessons=rows;dirty=true;message();resetRecord();showRecords();stale()}catch(e){message(friendly(e))}
};
$('openLessons').onclick=()=>$('loadLessons').click();
$('loadLessons').onchange=async e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return;
  try{if(f.size>256000)throw Error('复盘文件过大。');const rows=JSON.parse(await f.text());
    await api('validate',rows);if((lessons.length||$('advice').value||$('evidence').value)&&!confirm('用文件里的记录替换本页列表及未保存的表单？'))return;
    lessons=rows;dirty=false;message();resetRecord();showRecords();stale()
  }catch(e){message('导入失败，原记录已保留。'+friendly(e))}
};
$('saveLessons').onclick=()=>{jsonSave('lessons.json',lessons);dirty=false};
$('goReview').onclick=()=>{tab('review');if($('source').value.trim())check()};
api('start').then(d=>{
  config=d;showRecords();
  if(d.missing.length)$('dep').textContent='缺少 '+d.missing.join('、')+'，整曲分析暂不可用。仍可查谱和生成 AI 写谱要求。';
  $('analyze').disabled=!song||!!d.missing.length;
  $('reviewInfo').textContent=d.geometry?'已启用本机 MaiMuriDX 轨迹采样，感应仍需上机复核。':'当前检查时序与手顺。未启用轨迹采样，沿途蹭键需在播放器里复核。';
}).catch(e=>message(friendly(e)));
