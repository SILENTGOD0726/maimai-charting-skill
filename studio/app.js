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
  if(typeof offlineApi!=="undefined")return offlineApi(path,body);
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
  endPreview();message();document.querySelectorAll('section').forEach(x=>x.hidden=x.id!==id);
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
function warnLeave(){return (projectDirty||dirty||changed||$('evidence').value.trim()||$('advice').value.trim())&&!confirm('尚有未保存的项目、谱面修改或复盘记录。确定放弃并退出吗？')}
window.addEventListener('beforeunload',e=>{if(projectDirty||changed||dirty||$('advice')?.value.trim()||$('evidence')?.value.trim()){e.preventDefault();e.returnValue=''}});
$('quit').onclick=async()=>{
  if(warnLeave())return;
  endPreview();
  try{await api('quit');$('audio').pause();projectDirty=changed=dirty=false;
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
// Map only checked notes, never a guessed tempo or a different difficulty.
let noteRanges=[],selectedEnd=null,repeatWindow=null,loopFrame=0,playUntil=null;
function stopLoop(){
  if(repeatWindow||playUntil!==null)$('audio').pause();
  playUntil=null;
  repeatWindow=null;cancelAnimationFrame(loopFrame);
  $('loopAt').setAttribute('aria-pressed','false');
  $('loopAt').textContent='循环选段';
}
function selection(start=null,end=null,description=''){
  stopLoop();
  selectedTime=start;selectedEnd=end;
  $('playAt').disabled=$('loopAt').disabled=!song||start===null;
  $('selectionInfo').textContent=description||
    (result?'点击音符或框选一段，可连同滑尾、长押一起循环。':'单谱检查后，点一个音符或选中一段谱面回听。');
}
function indexNotes(d){
  const source=$('source').value,lines=source.split('\n'),starts=[0];
  for(const row of lines)starts.push(starts.at(-1)+row.length+1);
  const ends=new Map();
  for(const e of d.events)ends.set(e.cell,Math.max(ends.get(e.cell)??-Infinity,e.end));
  noteRanges=Object.values(d.source_cells).map(p=>{
    const a=starts[p.line-1]+p.column-1;
    const comma=source.indexOf(',',a);
    return {a,b:comma<0?source.length:comma,cell:p.cell,t:p.cell_s,end:ends.get(p.cell)};
  }).sort((a,b)=>a.a-b.a);
}
function fromCursor(){
  if(!result||!noteRanges.length)return;
  const {selectionStart:a,selectionEnd:b}=$('source');
  const hits=noteRanges.filter(p=>a===b?p.a<=a&&a<=p.b:p.a<b&&a<p.b);
  if(!hits.length)return selection(null,null,'此处没有当前难度的音符。请点音符，或框选含音符的片段。');
  const t=hits[0].t,end=hits.reduce((x,p)=>Math.max(x,p.end),t);
  const label='格 '+hits[0].cell+(hits.length>1?' 至 '+hits.at(-1).cell:'');
  selection(t,end,label+' · '+sec(t)+(end>t?' 至 '+sec(end):'')+(song?'':' · 请选择配套音频'));
}
for(const event of ['click','keyup','pointerup'])$('source').addEventListener(event,fromCursor);
$('loopAt').onclick=()=>{
  if(repeatWindow)return stopLoop();
  const audio=$('audio');
  if(selectedTime===null||!song)return;
  const a=Math.max(0,selectedTime-1.0),b=Math.min(audio.duration,Math.max(selectedEnd,selectedTime+.4)+.75);
  if(!Number.isFinite(b)||b<=a||selectedTime>=audio.duration||selectedEnd<0)
    return message('选段不在音频范围内，请检查音源、偏移和难度。');
  message();
  const active=repeatWindow={a,b};
  $('loopAt').setAttribute('aria-pressed','true');
  $('loopAt').textContent='停止循环';
  function tick(){
    if(repeatWindow!==active)return;
    if(audio.currentTime>=b-.015&&!audio.paused)audio.currentTime=a;
    loopFrame=requestAnimationFrame(tick);
  }
  audio.currentTime=a;
  audio.play().catch(()=>{if(active===repeatWindow){stopLoop();message('无法播放选段，请检查音频。')}});
  tick();
};
$('audio').addEventListener('ended',()=>{
  if(repeatWindow){
    $('audio').currentTime=repeatWindow.a;
    $('audio').play().catch(stopLoop);
  }
});
function finishExcerpt(){
  const audio=$('audio');
  if(playUntil===null)return;
  if(audio.currentTime>=playUntil||audio.ended){
    const end=playUntil;
    stopLoop();
    if(!audio.ended)audio.currentTime=end;
  }
}
$('audio').addEventListener('timeupdate',finishExcerpt);
function play(t,end=null){
  stopLoop();
  if(!song)return message('请先在音频起谱页选择配套音源。');
  const audio=$('audio');
  if(t>=audio.duration)return message('该时刻超出音频，请检查剪辑和偏移。');
  audio.currentTime=Math.max(t-1.5,0);
  if(Number.isFinite(end)&&end>t){
    playUntil=end;
    const tick=()=>{
      finishExcerpt();
      if(playUntil!==null)loopFrame=requestAnimationFrame(tick);
    };
    loopFrame=requestAnimationFrame(tick);
  }
  audio.play().catch(()=>message('浏览器无法播放此音频，请换用支持的格式。'));
}
function setSong(file){
  if(!file||busy||projectBusy)return;
  if(!file.type.startsWith('audio/')&&!/\.(wav|mp3|ogg|aac|m4a|flac|aiff)$/i.test(file.name))return message('这里请选择音频。maidata.txt 请在自制谱检查页打开。');
  if(!file.size||file.size>160*1024*1024)return message('请选择有效音频文件，最大 160 MB。');
  if(song){
    if((projectDirty||changed||historyDrafts.length||$('source').value||$('brief').value||$('prompt').value)&&
        !confirm('换歌会清空这首歌的设置、创意、初稿和编辑稿。复盘记录会保留。已保存项目或确定放弃吗？'))return;
    changed=false;replaceScore('',false);
    restoreSettings({values:{scope:'full',startS:'',tempo:'',anchor:'',style:'balanced',rests:'',endRest:'0',brief:''},slots:[],levels:{},noSlides:false});
    $('quickNote').textContent='只选歌也能开始。想自己定难度，请用「本地生成并检查初稿」。';
    $('prompt').value='';$('prompt').dataset.edited='no';
  }
  endPreview();
  message();plan=null;measured=null;song=file;projectDirty=!!($('brief').value||$('prompt').value);
  $('saveProject').disabled=$('loadProject').disabled=false;
  $('projectStatus').textContent='保存设置、初稿、编辑内容和复盘。恢复时先选原音频。';
  $('startS').value='';
  historyDrafts.length=0;$('recent').replaceChildren();$('generated').replaceChildren();
  $('tempo').value=$('anchor').value='';$('tempo').placeholder=$('anchor').placeholder='自动估计';controls();$('songName').textContent=file.name;
  $('briefBox').hidden=$('plan').hidden=true;$('player').hidden=false;
  if(songURL)URL.revokeObjectURL(songURL);
  $('audio').src=songURL=URL.createObjectURL(file);
  $('analyze').disabled=!config;
  $('playAt').disabled=$('loopAt').disabled=selectedTime===null;
}
$('track').onchange=e=>{const f=e.target.files[0];e.target.value='';setSong(f)};
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('over')};
$('drop').ondragleave=()=>$('drop').classList.remove('over');
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('over');setSong(e.dataTransfer.files[0])};
// A read-only timeline driven by the local audio clock. No scoring or simulated input.
let previewFrame=0;
function endPreview(){
  stopLoop();
  cancelAnimationFrame(previewFrame);
  const old=$('handPreview');
  if(old){old.remove();$('audio').playbackRate=1}
}
function watchHands(root,timeline){
  endPreview();
  const audio=$('audio'),panel=el('div',undefined,'hand-preview');
  panel.id='handPreview';
  const stamp=el('strong'),row=el('div',undefined,'row'),tracks=el('div',undefined,'tracks');
  row.append(stamp,btn('暂停 / 继续',()=>audio.paused?audio.play().catch(()=>message('无法播放该格式')):audio.pause()),
    btn('0.75×',()=>audio.playbackRate=.75),btn('原速',()=>audio.playbackRate=1),
    btn('收起',()=>{audio.pause();endPreview()},'link'));
  const lanes=['L','R'].map((side,i)=>{
    const lane=el('div'),line=el('b'),next=el('small');
    lane.append(el('span',i?'右手':'左手'),line,next);tracks.append(lane);
    return {line,next,events:timeline.filter(e=>e[2]===side)};
  });
  const names={tap:'TAP',hold:'HOLD',touch:'TOUCH',head:'星头',slide:'滑动'};
  const describe=e=>{
    if(e[3]==='slide'&&e[6]?.length){
      const shapes={'-':'直线','^':'短弧',v:'过中心折线',p:'p 形',q:'q 形'};
      const route=e[6].length===1?shapes[e[6][0].slice(1,-1)]:null;
      return '滑动 · '+(route||'滑轨')+' '+e[6].join(' → ');
    }
    return names[e[3]]+' '+e[4]+(e[5]?' → '+e[5]:'');
  };
  const ticks=[...new Set(timeline.flatMap(e=>e.slice(0,2)))].sort((a,b)=>a-b);
  function step(sign){
    audio.pause();
    const pos=audio.currentTime;
    const at=sign>0?ticks.find(x=>x>pos+.0005):ticks.slice().reverse().find(x=>x<pos-.0005);
    if(at!==undefined)audio.currentTime=Math.max(0,at+.0001);
  }
  const arrows=el('div',undefined,'row');
  arrows.append(btn('← 上一处',()=>step(-1)),btn('下一处 →',()=>step(1)));
  panel.append(row,tracks,arrows,el('small','按手标显示 · 逐步查看拍点、起滑与收尾。实机感应和走位仍需试玩。'));
  root.append(panel);
  const seek=el('input');seek.type='range';seek.min=0;seek.max=timeline.reduce((v,e)=>Math.max(v,e[1]+1),0);seek.step=.01;
  seek.setAttribute('aria-label','手顺回听进度');seek.oninput=()=>{audio.pause();audio.currentTime=Number(seek.value)};
  panel.insertBefore(seek,tracks);
  let last=-1;
  function tick(){
    if(!panel.isConnected)return;
    const t=audio.currentTime;
    if(t!==last){
      last=t;seek.value=t;stamp.textContent=t.toFixed(2)+' s';
      for(const {line,next,events} of lanes){
        let lo=0,hi=events.length;
        while(lo<hi){const mid=(lo+hi)>>1;if(events[mid][0]<=t)lo=mid+1;else hi=mid}
        const e=events[lo-1],f=events[lo];
        const active=e&&(e[1]>e[0]?t<e[1]:t<e[0]+.10);
        line.textContent=active?describe(e):'空闲';
        line.classList.toggle('active',!!active);
        next.textContent=f?'下一步 '+describe(f)+' · '+(f[0]-t).toFixed(2)+' 秒后':'已结束';
      }
    }
    previewFrame=requestAnimationFrame(tick);
  }
  tick();panel.scrollIntoView({block:'nearest'});
}
function restIntervals(raw,duration){
  if(!raw.trim())return [];
  const spans=raw.split(/[,，、;；]/).map(s=>{
    const m=s.match(/^\s*(\d+(?:\.\d+)?)\s*[-–—~至]\s*(\d+(?:\.\d+)?)\s*$/);
    if(!m||+m[1]>=+m[2]||+m[2]>duration)throw Error('休息区间请用起止秒数，如 32–34, 68–69。范围不能超过音频长度。');
    return [+m[1],+m[2]];
  });
  return spans;
}
function listening(box,x,open=false){
  if(!x)return;
  const names={lighter:'较疏的 8 秒',busier:'较密的 8 秒',turn:'转圈候选',arc:'独立短扫候选',slide:'起滑',moving_tap:'滑动中接 TAP',touch_cluster:'成组 TOUCH',gap:'双手空闲'};
  const concerns={hand_cycle:'单手长时间重复一组键位',alternation:'短间隔单点几乎都在左右交替',long_alternation:'连续跨半圈的单点较长',one_shape:'滑轨形状单一',turn_repeat:'整圈出现较频繁',flat_density:'连续多个区间的输入密度接近'};
  const d=el('details',undefined,'audition');d.open=open||!!x.warnings.length;
  d.append(el('summary','回听关键句 · '+x.pairs+' 处同时输入 · '+x.turns+' 串转圈候选'));
  if(x.turn_runs?.length){
    const longest=x.turn_runs.reduce((a,b)=>a.keys>=b.keys?a:b);
    d.append(el('small','最长一串从 '+longest.time.toFixed(2)+' 秒开始，连续 '+longest.keys+' 键，含 '+longest.groups_of_eight+' 组完整八键。需结合手标确认交接。'));
  }
  if(x.hand_cycles?.length){
    const c=x.hand_cycles.reduce((a,b)=>a.hits>=b.hits?a:b);
    d.append(el('p',(c.hand==='L'?'左手':'右手')+'在 '+c.time.toFixed(2)+'–'+c.end.toFixed(2)+' 秒连续 '+c.hits+' 次沿 '+c.pattern.join(' → ')+' 重复。回听是否有意呼应音乐。','muted'));
  }
  if(x.adjacent_pairs)d.append(el('p','间隔不超过 350 毫秒的连续单 TAP 中，'+x.opposite_pct+'% 跨左右半圈。键位不能直接证明手顺。','muted'));
  const row=el('div',undefined,'listen-row');
  if(x.timeline)row.append(btn(x.trial_start?'从试写段看手顺':'从头看手顺',()=>{if(song)watchHands(d,x.timeline);play(x.trial_start||0,x.trial_end)}));
  const jump=(s,t,end=x.trial_end)=>btn('▶ '+s+'　'+Number(t).toFixed(2)+' s',()=>{
    if(song&&x.timeline)watchHands(d,x.timeline);
    play(t,end);
  });
  if(x.figures?.length){
    const card=el('div',undefined,'passage');
    card.append(el('b','这几句怎么打'));
    const types={weave:['跨区交互','一手借到对侧相邻键，另一手先让开，再各自回位。'],
      sweep_answer:['短扫接错拍','扫键保持方向，另一只手接中间的重音。'],
      hold_answer:['长押配点','一手按住，另一手在松开前接两颗 TAP。'],
      open:['开合交互','双手错拍移动，听后半句重音是否接得住。'],
      parallel:['同向交互','双手沿外圈同向移动，注意两条线的先后。']};
    for(const [kind,[label,note]] of Object.entries(types)){
      const group=x.figures.filter(f=>f.kind===kind);
      if(!group.length)continue;
      const f=group.reduce((a,b)=>(a.high||0)+(a.low||0)>=(b.high||0)+(b.low||0)?a:b);
      const line=el('div',undefined,'passage-row');
      const hands=f.hands.map(v=>v.replace('L','左').replace('R','右').replace('h','按住')).join(' → ');
      line.append(jump(label+' × '+group.length,f.start,Math.min(x.trial_end??Infinity,f.end+.75)),
        el('span',hands+'。'+note));
      card.append(line);
    }
    const c=x.tone_counts||{};
    card.append(el('small','点按回听各类代表句。取音中有 '+(c.low||0)+' 处低频起音突出、'+(c.high||0)+' 处高频起音突出。频段不能确定乐器或人声。'));
    d.append(card);
  }
  if(x.lift_pair){
    const contrast=el('div',undefined,'passage');
    contrast.append(el('b','起伏对照 · 每段 16 拍'));
    x.lift_pair.forEach((s,i)=>{
      const line=el('div',undefined,'passage-row');
      line.append(jump(i?'增强后':'增强前',s.start,s.end),
        el('span',s.inputs+' 个拍点 · '+s.pairs+' 处双押 · 持续占手 '+s.hand_seconds.toFixed(2)+' 手秒 · 最长空隙 '+s.free_s.toFixed(2)+' 秒'));
      contrast.append(line);
    });
    contrast.append(el('small','持续占手按两手的长押和滑动时间相加。空隙已扣除星头等待。增强位置按音频估计。'));
    d.append(contrast);
  }
  if(x.return_counts){
    const c=x.return_counts;
    d.append(el('p',(x.return_beats>8?'连续呼应':'局部呼应')+' · 两句各 '+(x.return_beats||8)+' 拍，共有 '+c.shared+' 个相同拍点。其中 '+c.changed_action+' 处改变了音符、时值或滑轨，'+c.position_only+' 处仅起点键位不同。另有 '+c.first_only+' 处只在 A，'+c.second_only+' 处只在 B。','muted'));
  }
  if(x.return_pair)x.return_pair.forEach((t,i)=>row.append(jump(i?'呼应 B':'原句 A',t,t+x.return_seconds)));
  for(const c of x.checkpoints)row.append(jump(names[c.code]+(c.count!==undefined?' · '+c.count+' 拍点':c.duration?' · '+c.duration+' 秒':''),c.time));
  for(const w of x.warnings)row.prepend(jump('复核 · '+concerns[w.code],w.time));
  d.append(row,el('small',song?'点按从该处前 1.5 秒开始播放。疏密按输入时刻统计，仍需检查持续占手。':'到音频起谱页选配套歌曲，再点时间回听。'));
  box.append(d);
}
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
  p.append(bars,info);
  if(plan.listening_pairs?.length){
    p.append(el('h3','回听节奏相似的两句'),el('small','每段 16 拍。听听同一句回来时，哪些声音适合换一种打法。'));
    for(const pair of plan.listening_pairs){
      const row=el('div',undefined,'chips');
      row.append(btn('▶ A　'+sec(pair.a_s),()=>play(pair.a_s)),btn('▶ B　'+sec(pair.b_s),()=>play(pair.b_s)),el('small','响度差 '+pair.level_change_db+' dB'));
      p.append(row);
    }
  }
  p.append(btn('保存分析 JSON',()=>jsonSave('audio-plan.json',plan)));
}
const colors=['','#52627a','#147149','#946000','#bd3345','#783db4','#83477c','#a22f70'];
const targets=new Set(),levels={};
let measured=null,multi=null;
const selected=()=>[...targets].sort((a,b)=>a-b);
const historyDrafts=[];
// A project is a user-owned file. Never persist audio or executable content.
const fields=['scope','startS','tempo','anchor','style','rests','endRest','brief'];
let projectDirty=false,projectBusy=false,ideaBase=null;
function settings(){
  return {values:Object.fromEntries(fields.map(id=>[id,$(id).value])),
    slots:selected(),levels:{...levels},noSlides:$('noSlides').checked,ideaBase};
}
function checkSettings(s){
  if(s?.ideaBase!=null&&(!validLimits(s.ideaBase.before)||!validLimits(s.ideaBase.after)))throw Error('创意约束记录无效。');
  if(!s||!Array.isArray(s.slots)||s.slots.some(n=>!Number.isInteger(n)||n<1||n>7)||
     new Set(s.slots).size!==s.slots.length||typeof s.noSlides!=='boolean'||
     !s.levels||!Object.entries(s.levels).every(([k,v])=>/^[1-7]$/.test(k)&&typeof v==='string'&&[...$('level').options].some(o=>o.value===v))||
     fields.some(id=>typeof s.values?.[id]!=='string'||s.values[id].length>20000)||
     !['scope','style'].every(id=>[...$(id).options].some(o=>o.value===s.values[id])))
    throw Error('项目设置不完整，未替换当前内容。');
}
function restoreSettings(s){
  targets.clear();s.slots.forEach(n=>targets.add(n));
  for(const k of Object.keys(levels))delete levels[k];
  Object.assign(levels,s.levels);
  for(const id of fields)$(id).value=s.values[id];
  $('noSlides').checked=s.noSlides;ideaBase=s.ideaBase??null;
  $('trialControl').hidden=$('scope').value!=='custom';
  $('ideas').open=!!$('brief').value;
  controls();readIdea();
}
function markProject(){
  projectDirty=true;
  if(!song)return;
  $('projectStatus').textContent='有未保存的改动。项目文件不含音频，请保留原曲。';
}
async function songKey(file){
  if(!globalThis.crypto?.subtle)throw Error('当前浏览器不能核实原曲，请使用新版桌面浏览器。');
  const bytes=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
  return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
}
function savedDraft(item){
  const {data,label,options}=item;
  return {label,options,data:{text:data.text,drafts:data.drafts,trial:data.trial,
    reports:data.reports.map(r=>({slot:r.slot}))}};
}
function checkDraft(item){
  const d=item?.data;
  checkSettings(item.options);
  if(!d||typeof item.label!=='string'||typeof d.text!=='string'||!d.text||d.text.length>500000||
     !Array.isArray(d.reports)||!d.reports.length||d.reports.length>7||
     d.reports.some(r=>!Number.isInteger(r.slot)||!item.options.slots.includes(r.slot)||
       typeof d.drafts?.[r.slot]!=='string'||d.drafts[r.slot].length>500000))throw Error('项目里的初稿无效。');
}
async function projectAction(work){
  if(!song||busy||projectBusy)return;
  projectBusy=true;
  $('saveProject').disabled=$('loadProject').disabled=true;
  const current=song;
  try{
    message();
    const key=await songKey(current);
    if(current!==song||busy)throw Error('歌曲或任务已变化，请重试。');
    await work(key);
  }catch(e){message(friendly(e))}
  finally{projectBusy=false;$('saveProject').disabled=$('loadProject').disabled=false}
}
$('saveProject').onclick=()=>projectAction(async audioKey=>{
  const snapshot={format:'maimai-project-1',audioKey,settings:settings(),prompt:$('prompt').value,
    history:historyDrafts.map(savedDraft),source:$('source').value,draft:$('draft').checked,
    lessons,form:{advice:$('advice').value,evidence:$('evidence').value,state:$('state').value,
      trigger:$('trigger').value,editing}};
  checkSettings(snapshot.settings);snapshot.history.forEach(checkDraft);
  if(snapshot.prompt.length>100000)throw Error('给 AI 的要求超过 10 万字符，请另存 TXT 后缩短。');
  const content=JSON.stringify(snapshot);
  if(new Blob([content]).size>12000000||snapshot.source.length>500000)
    throw Error('项目过大，请先单独保存编辑稿。');
  save(song.name.replace(/\.[^.]+$/,'')+'.maimai.json',content,'application/json');
  projectDirty=false;
  $('projectStatus').textContent='已请求下载项目。确认文件保存后再切歌或关闭。';
});
$('loadProject').onclick=()=>{if(!busy&&!projectBusy)$('projectFile').click()};
$('projectFile').onchange=e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  projectAction(async key=>{
    if(file.size>12000000)throw Error('项目文件过大。');
    const data=JSON.parse(await file.text());
    if(data?.format!=='maimai-project-1'||data.audioKey!==key)throw Error('项目与当前音频不匹配。请先选择保存项目时使用的原文件。');
    const f=data.form;
    checkSettings(data.settings);
    if(typeof (data.prompt??'')!=='string'||(data.prompt??'').length>100000||typeof data.source!=='string'||data.source.length>500000||typeof data.draft!=='boolean'||
       !Array.isArray(data.history)||data.history.length>2||!Array.isArray(data.lessons)||
       !['advice','evidence'].every(id=>typeof f?.[id]==='string'&&f[id].length<=500)||
       !['trigger','state'].every(id=>[...$(id).options].some(o=>o.value===f[id]))||
       !(f.editing===null||Number.isInteger(f.editing)&&f.editing>=0&&f.editing<data.lessons.length))
      throw Error('项目格式不正确，当前内容已保留。');
    data.history.forEach(checkDraft);
    await api('validate',data.lessons);
    if(busy)throw Error('请等当前检查完成后再恢复。');
    if((projectDirty||changed||dirty||historyDrafts.length||$('source').value||$('brief').value||$('prompt').value||lessons.length||$('advice').value||$('evidence').value)&&
       !confirm('恢复将替换本页的初稿、设置、编辑区和复盘。继续吗？'))return;
    historyDrafts.splice(0,historyDrafts.length,...data.history.map(i=>({...i,imported:true})));
    changed=dirty=false;prev=null;
    replaceScore(data.source,data.draft);
    lessons=data.lessons;resetRecord();showRecords();
    for(const id of ['advice','evidence','state','trigger'])$(id).value=f[id];
    editing=f.editing;
    if(editing!==null){$('noteHeading').textContent='编辑这条经验';$('add').textContent='保存修改'}
    restoreSettings(data.settings);projectDirty=false;
    $('prompt').value=data.prompt??'';$('prompt').dataset.edited=data.prompt?'yes':'no';$('briefBox').hidden=!$('prompt').value;
    $('copy').textContent='复制要求';
    $('projectStatus').textContent='已恢复 '+historyDrafts.length+' 份初稿和 '+lessons.length+' 条经验。编辑区请重新检查后导出。';
    if(historyDrafts.length)$('history').scrollIntoView({block:'nearest'});
  });
};

function limits(){
  return {rests:$('rests').value,noSlides:$('noSlides').checked,tail:$('endRest').value};
}
function validLimits(x){
  return typeof x?.rests==='string'&&x.rests.length<=420&&typeof x.noSlides==='boolean'&&
    typeof x.tail==='string'&&x.tail.length<=40&&Number.isFinite(Number(x.tail))&&Number(x.tail)>=0;
}
function readIdea(){
  const text=$('brief').value.trim();
  const notes=[],manual=[],rests=[];
  let noSlides=false,tail=null;
  for(const raw of text.split(/[，,。；;！!\n]+/)){
    const s=raw.replace(/\s/g,'');
    if(!s)continue;
    const range=s.match(/^(\d+(?:\.\d+)?)秒?(?:到|至|[-–—~])(\d+(?:\.\d+)?)秒(?:双手)?(?:完全)?(?:休息|留白|不放音符)$/);
    const ending=s.match(/^(?:结尾|尾部|最后)(?:留白|休息)(\d+(?:\.\d+)?)秒$/)||
      s.match(/^(?:结尾|尾部|最后)(\d+(?:\.\d+)?)秒(?:留白|休息)$/);
    if(/^(?:全程|全曲|整首|整首歌)?(?:不写|不要|不放|禁用|禁止|禁)(?:滑星|星星|滑条|slide)$/i.test(s))noSlides=true;
    else if(range)rests.push(Number(range[1])+'–'+Number(range[2]));
    else if(ending&&tail===null)tail=ending[1];
    else manual.push(raw.trim());
  }
  if(noSlides)notes.push('全程不写滑星');
  if(rests.length)notes.push('双手休息 '+rests.join('、')+' 秒');
  if(tail!==null)notes.push('结尾留白 '+tail+' 秒');
  $('applyIdea').disabled=!notes.length&&!ideaBase;
  $('applyIdea').textContent=notes.length||!ideaBase?'应用到本地设置':'撤销上次创意设置';
  const preview=$('ideaPreview');
  preview.textContent=text?[(notes.length?'可应用 · '+notes.join('，'):''),manual.length?'留给 AI 判断 · '+manual.join('，'):''].filter(Boolean).join('。'):'例如「72 到 84 秒完全休息，全曲不写滑星」。先确认识别结果，再应用到本地初稿。';
  return {notes,rests,tail,noSlides,manual};
}
$('brief').addEventListener('input',readIdea);
$('applyIdea').onclick=()=>{
  if(busy)return;
  const idea=readIdea();
  try{
    const duration=Number.isFinite($('audio').duration)?$('audio').duration:900;
    // Only replace settings still equal to the previous text-derived value.
    const before=limits();
    if(ideaBase)for(const k of Object.keys(before)){
      if(before[k]===ideaBase.after[k])before[k]=ideaBase.before[k];
    }
    const spans=restIntervals([before.rests,...idea.rests].filter(Boolean).join(','),duration);
    const merged=[...new Set(spans.map(([a,b])=>a+'–'+b))];
    if(merged.length>32||merged.join(', ').length>420)throw Error('休息区间过多，请合并相邻区间。');
    if(idea.tail!==null&&Number(idea.tail)>=duration)throw Error('结尾留白不能达到整首歌曲的长度。');
    $('noSlides').checked=idea.noSlides||before.noSlides;
    $('endRest').value=idea.tail??before.tail;
    $('rests').value=merged.join(', ');
    const x=limits();
    ideaBase=idea.notes.length?{before,after:x}:null;
    message();invalidateMusic();markProject();readIdea();
    $('ideaPreview').textContent='已应用 · '+(x.noSlides?'禁滑星':'允许滑星')+'，'+(x.rests?'休息 '+x.rests+' 秒':'没有区间留白')+'，曲尾留白 '+Number(x.tail)+' 秒'+(idea.manual.length?'。留给 AI 判断 · '+idea.manual.join('，'):'');
    $('compose').scrollIntoView({block:'nearest'});
  }catch(e){message(friendly(e));$('error').scrollIntoView({block:'nearest'})}
};
function recommend(){
  const rate=measured.attacks.filter(([,w])=>w>=.48).length/measured.duration;
  const n=rate<1.7?3:rate<3.1?4:5;
  targets.add(n);
  $('quickNote').textContent='较明显的起音约每秒 '+rate.toFixed(1)+' 个，先试 '+names[n]+'。可另选难度，等级留给试玩校准。';
  controls();
}
$('quick').onclick=()=>compose(null,true);

function showHistory(){
  const recent=$('recent');
  recent.replaceChildren();
  const skip=$('generated').hidden?0:1;
  $('history').hidden=historyDrafts.length<=skip;
  for(const [i,item] of historyDrafts.entries()){
    if(i<skip)continue;
    const row=el('div',undefined,'row');
    if(!item.imported)row.append(btn('下载这份谱',()=>save('maidata.txt',item.data.text)));
    row.append(btn('打开检查',()=>{if(replaceScore(item.data.text,false)){tab('review');checkAll()}}));
    if(item.data.trial)row.append(btn('保留这段写完整曲',()=>extendDraft(item),'secondary'));
    for(const r of item.data.reports){
      row.append(btn(names[r.slot]+' 手标稿',()=>{
        if(replaceScore(item.data.drafts[r.slot],true)){tab('review');check()}
      },'link'));
    }
    recent.append(el('p',(i?'上一次':'最近一次')+' · '+item.label),row);
  }
}
function invalidateMusic(){
  endPreview();$('generated').hidden=true;
  if($('prompt').dataset.edited!=='yes')$('briefBox').hidden=true;
  showHistory();
}
function controls(){
  for(const b of $('targets').children)b.setAttribute('aria-pressed',String(targets.has(+b.value)));
  $('level').disabled=targets.size!==1;
  $('level').value=targets.size===1?levels[selected()[0]]||'':'';
  $('singleLevel').hidden=targets.size>1;
  const group=$('levels');
  group.hidden=targets.size<=1;
  group.replaceChildren();
  if(!group.hidden)for(const n of selected()){
    const label=el('label',names[n]);
    const select=$('level').cloneNode(true);
    select.id='level'+n;select.disabled=false;
    select.value=levels[n]||'';
    select.onchange=()=>{levels[n]=select.value;invalidateMusic()};
    label.style.setProperty('--tone',colors[n]);
    label.append(select);group.append(label);
  }
  $('quick').disabled=busy||!config||!song;
  $('quick').textContent=targets.size?'按所选难度起稿':'帮我选难度并起稿';
  $('compose').disabled=busy||!config||!song||!targets.size;
  $('compose').textContent=song&&!targets.size?'先选择难度':'本地生成并检查初稿';
  invalidateMusic();
}
for(const n of [2,3,4,5,6,7,1]){
  const b=btn(names[n],()=>{if(targets.has(n))targets.delete(n);else targets.add(n);controls()});
  b.value=n;b.style.setProperty('--tone',colors[n]);$('targets').append(b);
}
for(let i=1;i<=15;i++)for(const suffix of ['','+'])$('level').add(new Option(i+suffix,i+suffix));
$('five').onclick=()=>{targets.clear();for(let n=2;n<=6;n++)targets.add(n);controls()};
$('level').onchange=()=>{if(targets.size===1)levels[selected()[0]]=$('level').value;invalidateMusic()};
$('scope').onchange=()=>{$('trialControl').hidden=$('scope').value!=='custom';invalidateMusic()};
$('useTime').onclick=()=>{
  if(!song)return message('请先选择一首歌。');
  $('startS').value=$('audio').currentTime.toFixed(3);invalidateMusic();
};
for(const id of ['tempo','anchor','scope','startS','noSlides','endRest','style','rests'])$(id).addEventListener('input',invalidateMusic);
controls();
$('music').addEventListener('input',e=>{if(!['track','projectFile','audio'].includes(e.target.id))markProject()});
$('targets').addEventListener('click',markProject);
$('five').addEventListener('click',markProject);
$('useTime').addEventListener('click',markProject);
async function analyze(){
  if(!song||busy||projectBusy)return;
  busy=true;message();invalidateMusic();$('quick').disabled=true;
  $('analyze').disabled=$('compose').disabled=$('track').disabled=true;$('analyze').textContent='分析中…';
  try{
    if(config.browser||config.missing.length){
      measured=await measureSong(song);plan=browserPlan(measured);
    }else{try{plan=await api('audio',song)}catch{measured=await measureSong(song);plan=browserPlan(measured)}}
    renderPlan();
    if(plan.grid){
      $('tempo').placeholder=String(plan.grid.bpm);$('anchor').placeholder=String(plan.grid.anchor_s);
    }
  }finally{busy=false;$('analyze').disabled=$('track').disabled=false;$('analyze').textContent='重新分析';controls()}
}
$('analyze').onclick=async()=>{try{await analyze();$('plan').scrollIntoView({block:'nearest'})}catch(e){message(friendly(e))}};
function extendDraft(item){
  if(busy||projectBusy)return;
  if(item!==historyDrafts[0]||$('generated').hidden||JSON.stringify(settings())!==JSON.stringify(item.options)){
    if(!confirm('将使用这份试写时的拍速、难度、留白和创意设置续写。继续吗？'))return;
    restoreSettings(item.options);markProject();
  }
  compose(item);
}
$('compose').onclick=()=>compose();
async function compose(keep=null,auto=false){
  if(!song||busy||projectBusy||(!targets.size&&!auto))return;
  if(!keep&&$('brief').value.trim()){
    const idea=readIdea(),x=limits();
    if((idea.noSlides&&!x.noSlides)||(idea.tail!==null&&Number(idea.tail)!==Number(x.tail))||
        idea.rests.some(r=>!x.rests.replace(/\s/g,'').replace(/[-~至—]/g,'–').split(/[,，、;；]/).includes(r))){
      $('ideas').open=true;
      $('ideaPreview').textContent+='。这些要求还未全部应用，请先确认设置。';
      $('applyIdea').scrollIntoView({block:'center'});
      if(!confirm('创意中有尚未应用的限制。只按当前表单设置起稿吗？取消可返回应用创意。'))return;
    }
  }
  message();invalidateMusic();
  try{
    if(!plan)await analyze();
    busy=true;
    if(!targets.size&&auto){
      if(!measured)measured=await measureSong(song);
      recommend();
    }
    $('compose').textContent='正在逐谱查手顺…';
    const lock=['quick','brief','analyze','track','compose','level','scope','startS','useTime','tempo','anchor','five','noSlides','endRest','style','rests'].map($).concat([...$('targets').children]);
    lock.push(...$('levels').querySelectorAll('select'));
    lock.forEach(x=>x.disabled=true);
    const bpm=Number($('tempo').value||plan.grid?.bpm);
    if(!(bpm>=30&&bpm<=360))throw Error('无法确认拍速。请回听后填写 BPM，或换用节拍清晰的音频。');
    if(!measured)measured=await measureSong(song);
    if(!$('anchor').value&&!plan.grid)throw Error('自动拍位证据不足。请回听后同时填写 BPM 和一个正拍拍点。');
    const anchor=Number($('anchor').value||plan.grid?.anchor_s||0);
    if(!(anchor>=0&&anchor<measured.duration))throw Error('正拍拍点必须在这首歌的时间范围内。');
    const duration=measured.duration,trial=$('scope').value;
    const start_s=$('startS').value===''?null:Number($('startS').value);
    if(trial==='custom'&&!(start_s!==null&&start_s>=0&&start_s<duration))
      throw Error('请填原曲内的试写起点，或点「取当前播放位置」。');
    const rests=restIntervals($('rests').value,duration);
    const data=await api('generate',{extend:!!keep,expected:keep?.data.text,style:$('style').value,rests,brightness:measured.timbre,band_attacks:measured.band_attacks,bpm,anchor,duration,trial,start_s,slots:selected(),levels,no_slides:$('noSlides').checked,end_rest:Number($('endRest').value),
      energy_db:measured.energy.map(x=>Math.round(10*Math.log10(Math.max(1e-12,x)))),title:song.name.replace(/\.[^.]+$/,''),attacks:measured.attacks.filter(([t])=>t<duration)});
    const span=data.trial;
    if(keep){
      $('scope').value='full';$('trialControl').hidden=true;$('startS').value='';
    }
    const label=[bpm+' BPM',data.kept?'整曲 · 保留 '+sec(data.kept.start)+'–'+sec(data.kept.end):$('scope').selectedOptions[0].textContent,span?sec(span.start)+'–'+sec(span.end):'',$('style').selectedOptions[0].textContent,
      selected().map(n=>names[n]+' '+(levels[n]||'')).join(' / '),
      $('noSlides').checked?'禁滑星':'',$('rests').value?'休息 '+$('rests').value+' 秒':'',
      Number($('endRest').value)?'结尾留白 '+$('endRest').value+' 秒':''].filter(Boolean).join(' · ');
    const item={data,label,options:settings()};
    historyDrafts.unshift(item);markProject();
    if(historyDrafts.length>2)historyDrafts.pop();
    const box=$('generated');
    box.hidden=false;box.replaceChildren(el('h2','初稿已生成 · '+data.reports.length+' 张谱'));
    box.append(el('p',bpm+' BPM · 已按手标检查。仍需听审对轴、复核滑轨和实际试玩。等级为创作目标。'));
    if(!config.geometry&&data.reports.some(r=>r.counts.slide))
      box.append(el('small','初稿未做完整轨迹采样。打开查谱区可复查单段直星交点与中心 C。'));
    if(span){
      box.append(el('p','试写范围 '+sec(span.start)+' 至 '+sec(span.end)+' · '+span.beats+' 拍'+(span.beats<32?'（已到曲尾）':'')+'。保留原曲时间，搭配完整音频使用。','fine'));
    }
    if(plan.warnings?.length)box.append(el('p',plan.warnings.map(w=>warnings[w]).join(' '),'warn'));
    box.append(btn('下载 maidata.txt',()=>save('maidata.txt',data.text),'primary'),
      btn('在查谱区打开',()=>{if(replaceScore(data.text,false)){tab('review');checkAll()}}));
    if(span)box.append(btn('▶ 回听试写段',()=>play(span.start,span.end),'secondary'),
      btn('保留这段写完整曲',()=>extendDraft(item),'primary'));
    if(data.kept){
      const k=data.kept;
      box.append(el('p','已保留 '+sec(k.start)+' 至 '+sec(k.end)+' 的音符、手标和空拍。为衔接前后句，各难度在段外让出 '+data.reports.map(r=>names[r.slot]+' '+r.experience.trimmed_boundary_cells+' 格').join('、')+'。','fine'),
        btn('▶ 听入口',()=>play(k.start,Math.min(k.end,k.start+3))),
        btn('▶ 听出口',()=>play(k.end-.3,Math.min(duration,k.end+3))));
    }
    if($('brief').value.trim())box.append(el('p','本地按设置起稿 · '+($('noSlides').checked?'禁滑星':'允许滑星')+' · '+($('rests').value?'休息 '+$('rests').value+' 秒':'未指定区间留白')+' · 结尾留白 '+Number($('endRest').value)+' 秒。文字创意请核对「应用到本地设置」及待 AI 判断的部分。','muted'));
    for(const r of data.reports){
      box.append(el('p',names[r.slot]+(levels[r.slot]?' '+levels[r.slot]:'')+'　'+Object.entries(r.counts).map(([k,n])=>k.toUpperCase()+' × '+n).join('　')+'　手顺提示 '+r.flags),
        btn('查看 '+names[r.slot]+' 手标稿',()=>{if(replaceScore(data.drafts[r.slot],true)){tab('review');check()}}));
      listening(box,r.experience,data.reports.length===1);
    }
    showHistory();box.scrollIntoView({block:'nearest'});
  }catch(e){message(friendly(e))}
  finally{
    busy=false;
    for(const id of ['quick','brief','analyze','track','scope','startS','useTime','tempo','anchor','five','noSlides','endRest','style','rests'])$(id).disabled=false;
    for(const b of [...$('targets').children,...$('levels').querySelectorAll('select')])b.disabled=false;
    $('quick').textContent=targets.size?'按所选难度起稿':'帮我选难度并起稿';
    $('level').disabled=targets.size!==1;$('compose').disabled=!targets.size||!song;
    $('compose').textContent=targets.size?'本地生成并检查初稿':'先选择难度';
  }
};
for(const id of ['brief','scope','level'])$(id).oninput=()=>{if($('prompt').dataset.edited!=='yes')$('briefBox').hidden=true};
$('makeBrief').onclick=()=>{
  const x=plan?.grid;
  const timing=$('tempo').value||$('anchor').value?'指定 BPM '+($('tempo').value||'待确认')+'，正拍拍点（秒）'+($('anchor').value||'待确认')+'。请保留标注并回听确认。':x?'本地候选 BPM '+x.bpm+'，拍点相位 '+x.anchor_s+' 秒。请回听确认拍位、偏移和变速，不能把相位当作 &first。':'请自行识别 BPM、偏移与变速。';
  if($('prompt').dataset.edited==='yes'&&!confirm('整理后将替换手动编辑的写谱要求。继续吗？'))return;
  $('prompt').dataset.edited='no';
  $('prompt').value=['请用 $maimai-charting 为我上传的'+(song?song.name:'音频')+'写谱。目标为 '+(selected().map(n=>names[n]+(levels[n]?' '+levels[n]:'')).join('、')||'请自行判断难度')+'，范围为'+$('scope').selectedOptions[0].textContent+($('scope').value==='custom'&&$('startS').value?'，从原曲 '+$('startS').value+' 秒起':'')+'。',timing,'手感偏好为'+$('style').selectedOptions[0].textContent+'。',$('rests').value.trim()?'以下秒数区间双手完全留白，之前的长押与滑星也要收完。'+$('rests').value.trim():'',$('noSlides').checked?'全程不写滑星。':'',Number($('endRest').value)>0?'结尾留白 '+$('endRest').value+' 秒，确保双手都已释放。':'',...(plan?.warnings||[]).map(w=>warnings[w]),...(plan?.checkpoints||[]).map(c=>sec(c.start_s)+' 至 '+sec(c.end_s)+'，局部 BPM '+(c.local_bpm??'待核对')+'，相位差 '+(c.phase_delta_ms==null?'不确定':c.phase_delta_ms+' ms')),$('brief').value.trim()||'请按曲风安排代表配置、休息段与高潮，重复句保留辨识度。','交付可编辑的 maidata.txt。复核双手接续、蹭键和撞尾，分别说明已验证和待试听、试玩的部分。'].filter(Boolean).join('\n');
  markProject();$('briefBox').hidden=false;$('briefBox').scrollIntoView({block:'nearest'});$('copy').textContent='复制要求';
};
$('sendHint').onclick=async()=>{try{await navigator.clipboard.writeText($('hint').value);$('sendHint').textContent='已复制'}catch{$('hint').select();message('已选中问题，请按 Ctrl+C 复制。')}};
$('prompt').oninput=()=>{$('prompt').dataset.edited='yes';$('copy').textContent='复制要求'};
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText($('prompt').value);$('copy').textContent='已复制'}catch{$('prompt').select();message('已选中全文，请按 Ctrl+C 复制。')}};
$('saveBrief').onclick=()=>save('chart-request.txt',$('prompt').value);
// Editing a note or changing a chart slot must invalidate every export and time link.
let editRevision=0,checked=null;
function checkedNow(){
  if(!checked||checked.revision!==editRevision||checked.text!==$('source').value||
     checked.draft!==$('draft').checked||checked.slot!==$('slot').value){
    stale();message('编辑稿或难度已变化，请重新检查后再导出。');return false;
  }
  return true;
}
function stale(){
  editRevision++;checked=null;$('coverage').hidden=true;
  endPreview();$('askBox').hidden=true;result=null;multi=null;selectedTime=null;$('export').disabled=$('report').disabled=$('playAt').disabled=true;
  noteRanges=[];selection();
  $('results').replaceChildren(el('h2','待检查'),el('p','内容或选项已变更，请重新检查。','muted'));
}
function replaceScore(text,draft){
  if(busy){message('请等当前检查完成后再打开另一张谱。');return false}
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
function coverage(mode){
  const p=$('coverage');p.hidden=false;
  p.className=mode==='sampled'?'fine':'warn';
  p.textContent=mode==='sampled'?'已采样轨迹，感应仍需实测。':
    mode==='partial'?'直线检查达到上限，部分交点与其他滑形未查。':
    '时序已查 · 仅估算单段直星相交和经过中心 C。弧线、连星、其他感应区需另查。';
}
function render(d){
  const box=$('results');box.replaceChildren(el('h2','检查结果'));
  indexNotes(d);
  const groups={block:[],risk:[],info:[],learn:[]};
  const eventsByCell=new Map();
  for(const event of d.events){
    if(!eventsByCell.has(event.cell))eventsByCell.set(event.cell,[]);
    eventsByCell.get(event.cell).push(event);
  }
  for(const f of d.flags)groups[f.level].push(f);
  for(const r of d.lessons.matches)for(const o of r.occurrences)groups.learn.push({...o,code:r.trigger,advice:r.check,evidence:r.evidence});
  coverage(d.geometry);
  const summary=d.blocked?'当前手顺或结尾需要修改。':'没有触发阻断规则，仍需确认取音和手感。';
  box.append(el('div',summary,d.blocked?'warn':'fine'));
  const diff=prev&&prev.selected===d.selected&&prev.hands_labelled===d.hands_labelled;
  if(diff){
    const count=(r,l)=>r.flags.filter(x=>x.level===l).length;
    box.append(el('p','上次 → 本次　阻断 '+count(prev,'block')+' → '+groups.block.length+'　复查 '+count(prev,'risk')+' → '+groups.risk.length,'muted'));
  }
  box.append(el('p','末个动作 '+sec(d.last_action)+' · '+(d.hands_labelled?'已按手标检查':'未指定左右手')+' · '+(d.geometry==='sampled'?'已采样轨迹':d.geometry==='straight_only'?'已估算直星交点':'未做完整轨迹采样')+(d.first_assumed?' · 缺 &first，暂按 0 秒':''),'muted'));
  if(d.pseudo_each_cells?.length||d.comment_lines?.length||d.instant_hold_cells?.length||d.alternate_break_cells?.length)
    box.append(el('p','兼容读取　伪 EACH '+d.pseudo_each_cells.length+' 格 · 整行注释 '+d.comment_lines.length+' 行 · 简写 HOLD '+d.instant_hold_cells.length+' 格 · 特殊 BREAK '+d.alternate_break_cells.length+' 格。保留原文，请在目标播放器复核。','muted'));
  if(d.lessons.unavailable.length)box.append(el('p','条件不足，无法匹配 '+d.lessons.unavailable.length+' 条经验。请核对手标或轨迹采样。','muted'));
  if(d.hands_labelled&&d.experience){
    if(d.first>1.5)d.experience.trial_start=d.first;
    d.experience.timeline=d.events.map(e=>[e.start,e.end,e.hand,e.kind,e.pad,e.target||'',e.parts||[]]);
  }
  listening(box,d.experience,d.hands_labelled&&!d.blocked);
  const tabs=el('div',undefined,'chips'),list=el('div',undefined,'list');
  box.append(tabs,list);
  for(const [k,name] of Object.entries({block:'阻断',risk:'复查',info:'提示',learn:'经验'})){
    const items=groups[k].sort((a,b)=>a.time-b.time);
    const b=btn(name+' '+items.length,()=>{
      for(const q of tabs.children)q.classList.toggle('active',q===b);
      list.replaceChildren();$('askBox').hidden=true;selection();
      if(!items.length)list.append(el('p',k==='learn'?'当前没有匹配的复测记录。可在试玩复盘页导入。':'这一类没有提示。','muted'));
      for(const f of items){
        const lines=[...new Set((f.source||[]).map(s=>s.line))];
        const loc=lines.length?'第 '+lines.join('、')+' 行':'格 '+f.cells.join(' → ');
        const item=btn('',()=>{
          for(const q of list.children)q.classList.toggle('selected',q===item);
          selection(f.time,ev.reduce((t,e)=>Math.max(t,e.end),f.time),loc+' · 问题位置 '+sec(f.time));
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
async function checkAll(){
  if(busy)return;
  if($('draft').checked)return check();
  message();stale();busy=true;
  const src=$('source').value,box=$('results'),revision=editRevision;
  const lock=['checkAll','check','slot','source','draft','example','problem','open','demo','goReview'].map($);
  lock.forEach(b=>b.disabled=true);
  try{
    box.replaceChildren(el('h2','正在逐张检查…'));
    const d=await api('all',{text:src,lessons});
    if(revision!==editRevision||src!==$('source').value||$('draft').checked)return;
    multi=d;coverage(d.geometry);
    slotOptions({slots:d.rows.map(r=>r.slot),selected:d.rows[0].slot});
    checked={revision,text:src,draft:false,slot:$('slot').value};
    box.replaceChildren(el('h2','全部难度 · '+d.rows.length+' 张'),el('p',d.blocked?'存在阻断或未完成的难度，请逐张查看。':'未发现阻断项。点击难度查看细节。',d.blocked?'warn':'fine'));
    for(const r of d.rows){
      const b=btn('',()=>{$('slot').value=r.slot;check()},'item '+(r.blocked?'block':''));
      b.append(el('b',names[r.slot.slice(6)]||r.slot),el('span',r.error?friendly(r.error):'阻断 '+r.counts.block+'　复查 '+r.counts.risk+'　提示 '+r.counts.info));
      box.append(b);
    }
    $('export').disabled=d.blocked;$('report').disabled=false;
  }catch(e){box.replaceChildren(el('h2','未完成检查'),el('div',friendly(e),'warn'))}
  finally{busy=false;lock.forEach(b=>b.disabled=false)}
}
$('checkAll').onclick=checkAll;
async function check(){
  if(busy)return message('请等当前分析完成。');
  if(!$('slot').value&&!$('draft').checked&&($('source').value.match(/^[ \t]*&inote_\d+=/gm)||[]).length>1)return checkAll();
  message();stale();busy=true;
  const controls=['check','draft','source','slot','example','problem','open','add','openLessons','demo','goReview','analyze'];
  const old=controls.map(k=>$(k).disabled);controls.forEach(k=>$(k).disabled=true);
  $('check').textContent='检查中…';
  try{
    const revision=editRevision,text=$('source').value,draft=$('draft').checked,slot=$('slot').value;
    const d=await api('check',{text,draft,slot,lessons});
    if(revision!==editRevision||text!==$('source').value||draft!==$('draft').checked||slot!==$('slot').value)return;
    slotOptions(d);
    checked={revision,text,draft,slot:d.selected};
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
    result=d;render(d);$('export').disabled=d.blocked||d.slots.length>1;
    if(d.slots.length>1)$('results').prepend(el('p','仅查看 '+(names[d.selected.slice(6)]||d.selected)+'。整包导出前请点“检查全部难度”。','muted'));$('report').disabled=false;
  }catch(e){$('results').replaceChildren(el('h2','未完成检查'),el('div',friendly(e),'warn'))}
  finally{busy=false;controls.forEach((k,i)=>$(k).disabled=old[i]);$('check').textContent='检查谱面'}
}
$('source').oninput=()=>{
  if($('source').value.startsWith('\uFEFF'))$('source').value=$('source').value.slice(1);
  changed=true;markProject();
  if(($('source').value.match(/^[ \t]*&inote_\d+=/gm)||[]).length>1&&$('slot').options.length<2)$('slot').replaceChildren(new Option('全部难度',''));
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
    if(replaceScore(text,/(?:^|[\s,}/])(?:L|R)(?:>[LR])?:/.test(text))){if((text.match(/^\s*&inote_\d+=/gm)||[]).length>1&&!$('draft').checked)await checkAll();else await check()}
  }catch(e){message('请选择 UTF-8 谱面。'+friendly(e))}
};
$('example').onclick=()=>{if(config&&replaceScore(config.example,true))check()};
$('demo').onclick=()=>{tab('review');$('example').click()};
$('problem').onclick=()=>{if(replaceScore('&title=回位练习\n&first=0\n&inote_5=\n(120){4}L:1h[4:1],\nL:5,,,\nE',true))check()};
$('check').onclick=check;
$('export').onclick=()=>{if(!checkedNow())return;if(multi&&!multi.blocked){save('maidata.txt',$('source').value);changed=false;return}if(!result||result.blocked||result.slots.length>1)return;save('maidata.txt',result.plain??$('source').value);if(!result.hands_labelled)changed=false};
$('rawSave').onclick=()=>{if(!$('source').value.trim())return message('编辑区还是空的。');save('editing.draft.txt',$('source').value);changed=false};
$('report').onclick=()=>{if(!checkedNow())return;if(result||multi)jsonSave('chart-review.json',result||multi)};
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
$('saveLessons').onclick=()=>{
  const text=JSON.stringify(lessons,null,2);
  if(new Blob([text]).size>256000)return message('复盘文件过大，请先缩短记录。');
  save('lessons.json',text,'application/json');dirty=false;
};
$('goReview').onclick=()=>{tab('review');if($('source').value.trim())check()};
$('status').textContent='正在启动…';
api('start').then(d=>{
  $('status').textContent='本机运行';
  config=d;showRecords();
  if(d.browser||d.missing.length)$('dep').textContent='浏览器本地分析 · 无需 Python 音频库或 FFmpeg。解码格式取决于浏览器。';
  if(d.browser)$('status').textContent='离线运行';
  controls();
  $('analyze').disabled=!song;
  $('reviewInfo').textContent=d.geometry?'已启用本机 MaiMuriDX 轨迹采样，感应仍需上机复核。':'可估算单段直星相交和中心 C。完整轨迹与沿途蹭键请在播放器复核。';
}).catch(e=>message(friendly(e)));
