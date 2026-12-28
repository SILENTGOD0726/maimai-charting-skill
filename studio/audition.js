"use strict";
let clickContext, clickTimer=0;
const pendingClicks=new Set();

function stopTempoClicks(){
  clearInterval(clickTimer);
  clickTimer=0;
  for(const oscillator of pendingClicks)oscillator.stop();
  pendingClicks.clear();
}

function tempoReview(root,at){
  if(!song||!plan?.grid)return message('请先分析音频。');
  endPreview();
  const audio=$('audio'),current={bpm:Number($('tempo').value||plan.grid.bpm),
    anchor_s:Number($('anchor').value||plan.grid.anchor_s)};
  const alternates=plan.tempo_candidates.filter(p=>Number.isFinite(p.anchor_s)&&Math.abs(p.bpm-current.bpm)>.3);
  // Put a half/double candidate next to the current choice if available.
  const nearRatio=p=>Math.min(Math.abs(p.bpm/current.bpm-.5),Math.abs(p.bpm/current.bpm-2));
  const paired=alternates.slice().sort((a,b)=>nearRatio(a)-nearRatio(b))[0];
  const options=[current,...(paired&&nearRatio(paired)<.06?[paired,...alternates.filter(p=>p!==paired)]:alternates)];
  const start=Math.max(0,Math.min(at,plan.duration_s-5)),end=Math.min(start+5,plan.duration_s);
  const card=el('div',undefined,'compare-card');
  card.id='tempoAudition';
  const choices=el('select');
  choices.setAttribute('aria-label','试听拍速');
  options.forEach((p,i)=>choices.append(new Option(p.bpm+' BPM'+(i===0?' · 当前':''),String(i))));
  const status=el('small','两种拍速都从 '+start.toFixed(2)+' 秒播放，提示音按候选正拍响。');
  function listen(){
    const model=options[Number(choices.value)],Context=window.AudioContext||window.webkitAudioContext;
    play(start,end,0);
    if(!Context){
      status.textContent='当前浏览器无法播放提示音，仍可回听同一段。';
      return;
    }
    try{
      clickContext??=new Context();
      clickContext.resume().catch(()=>{status.textContent='请点击播放以允许浏览器发声。'});
    }catch{
      status.textContent='当前浏览器无法播放提示音。';
      return;
    }
    status.textContent=model.bpm+' BPM · '+start.toFixed(2)+'–'+end.toFixed(2)+' 秒。';
    const beat=60/model.bpm;
    let next=Math.ceil((start-model.anchor_s-.005)/beat);
    clickTimer=setInterval(()=>{
      if(audio.paused||audio.seeking||clickContext.state!=='running')return;
      const t=audio.currentTime,rate=audio.playbackRate;
      if(t<start-.08||t>=end)return;
      // Drop old pulses after a seek, a suspended tab or a late timer.
      next=Math.max(next,Math.ceil((t-model.anchor_s-.023)/beat));
      const mark=model.anchor_s+next*beat;
      if(mark>=end||mark>t+.07*rate)return;
      const pulse=clickContext.createOscillator(),gain=clickContext.createGain();
      const time=clickContext.currentTime+Math.max(.004,(mark-t)/rate);
      pulse.frequency.value=next%4===0?1100:820;
      gain.gain.setValueAtTime(.085,time);
      gain.gain.exponentialRampToValueAtTime(.001,time+.045);
      pulse.connect(gain).connect(clickContext.destination);
      pendingClicks.add(pulse);
      pulse.onended=()=>{pendingClicks.delete(pulse);pulse.disconnect();gain.disconnect()};
      pulse.start(time);pulse.stop(time+.05);
      next++;
    },25);
  }
  choices.onchange=listen;
  const row=el('div',undefined,'row');
  row.append(choices,btn('播放所选拍点',listen),btn('采用这组拍点',()=>{
    if(busy)return;
    const p=options[Number(choices.value)];
    adoptTempo(p);
  }),btn('收起',()=>{stopLoop();card.remove()},'link'));
  card.append(el('h3','用同一段确认拍点'),row,status);
  root.append(card);card.scrollIntoView({block:'nearest'});
}

function handTimeline(events){
  return events.map(e=>[e.start,e.end,e.hand,e.kind,e.pad,e.target||'',e.parts||[]]);
}

function ringPreview(){
  const box=el('div',undefined,'ring-preview');
  box.setAttribute('aria-hidden','true');
  const keys={};
  function spot(key,angle,radius){
    const cell=keys[key]=el('span',key,'ring-key');
    cell.style.left=50+Math.cos(angle)*radius+'%';
    cell.style.top=50+Math.sin(angle)*radius+'%';
    box.append(cell);
  }
  for(let i=1;i<=8;i++){
    const angle=(-67.5+45*(i-1))*Math.PI/180;
    spot(i,angle,42);
    spot('B'+i,angle,25);
  }
  spot('C',0,0);
  function draw(active){
    for(const cell of Object.values(keys))cell.classList.remove('left','right','tail');
    active.forEach((e,i)=>{
      if(!e)return;
      const hand=i?'right':'left';
      keys[e[4]]?.classList.add(hand);
      if(e[3]==='slide')keys[e[5]]?.classList.add(hand,'tail');
    });
  }
  return {box,draw};
}

function watchHands(root,timeline,compare=null){
  endPreview();
  const audio=$('audio'),panel=el('div',undefined,'hand-preview');
  panel.id='handPreview';
  const stamp=el('strong'),row=el('div',undefined,'row'),tracks=el('div',undefined,'tracks');
  const ring=ringPreview();
  row.append(stamp,btn('暂停 / 继续',()=>{
    if(!audio.paused)audio.pause();
    else if(compare){
      const t=audio.currentTime;
      play(t>=Number(seek.min)&&t<Number(seek.max)-.02?t:Number(seek.min),Number(seek.max),0);
    }else audio.play().catch(()=>message('无法播放该格式'));
  }),
    btn('0.75×',()=>audio.playbackRate=.75),btn('原速',()=>audio.playbackRate=1),
    btn('收起',()=>{audio.pause();endPreview()},'link'));
  const lanes=['L','R'].map((side,i)=>{
    const lane=el('div'),line=el('b'),next=el('small');
    lane.append(el('span',i?'右手':'左手'),line,next);tracks.append(lane);
    return {line,next,events:[]};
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
  const seek=el('input');
  seek.type='range';seek.step=.01;
  seek.setAttribute('aria-label','手顺回听进度');
  seek.oninput=()=>{audio.pause();audio.currentTime=Number(seek.value);saveCursor(true)};
  let ticks=[],last=-1;
  function load(events){
    ticks=[...new Set(events.flatMap(e=>e.slice(0,2)))].sort((a,b)=>a-b);
    lanes.forEach((lane,i)=>lane.events=events.filter(e=>e[2]===(i?'R':'L')));
    last=-1;
  }
  load(timeline);
  seek.min=0;seek.max=ticks.at(-1)+1;
  function saveCursor(edited=false){
    if(!compare)return;
    const state=compare.state;
    state.start=Number(seek.min);
    state.cursor=Math.max(state.start,Math.min(audio.currentTime,Number(seek.max)));
    if(edited)markProject();
  }
  if(compare){
    const switcher=el('div',undefined,'row'),state=compare.state;
    function select(i,edited=false){
      load(i===0?timeline:compare.timeline);
      const changed=state.side!==i;
      state.side=i;
      [a,b].forEach((x,j)=>x.setAttribute('aria-pressed',String(i===j)));
      if(edited&&changed)saveCursor(true);
    }
    const a=btn('A · '+compare.labelA,()=>select(0,true)),b=btn('B · '+compare.labelB,()=>select(1,true));
    select(state.side);
    const start=el('input'),label=el('label','起点（秒） ');
    start.type='number';start.min=compare.min;start.max=Math.max(compare.min,compare.max-.25);
    start.step='any';start.value=state.start.toFixed(5);
    start.setAttribute('aria-label','对照起点');
    label.append(start);
    const setSpan=()=>{
      const at=Math.max(compare.min,Math.min(Number(start.value),Number(start.max)));
      seek.min=at;seek.max=Math.min(compare.max,at+compare.length);
      start.value=at.toFixed(3);
    };
    setSpan();
    start.onchange=()=>{
      setSpan();stopLoop();audio.pause();audio.currentTime=Number(seek.min);saveCursor(true);
    };
    switcher.append(a,b,label,btn('从同一处播放',()=>play(Number(seek.min),Number(seek.max),0)));
    panel.append(switcher);
    captureComparison=()=>saveCursor();
  }
  function step(sign){
    audio.pause();
    const t=audio.currentTime;
    const at=sign>0?ticks.find(x=>x>t+.0005):ticks.slice().reverse().find(x=>x<t-.0005);
    if(at!==undefined&&at>=Number(seek.min)&&at<=Number(seek.max)){
      audio.currentTime=at+.0001;
      saveCursor(true);
    }
  }
  const arrows=el('div',undefined,'row');
  arrows.append(btn('← 上一处',()=>step(-1)),btn('下一处 →',()=>step(1)));
  const diagram=el('div',undefined,'hand-diagram');
  diagram.append(ring.box,tracks);
  panel.append(row,seek,diagram,arrows,el('small','青色为左手，黄色为右手。圆盘显示外键、B 区、中心 C 和滑星端点。完整滑轨请在播放器复查。'));
  root.append(panel);
  function tick(){
    if(!panel.isConnected)return;
    const t=audio.currentTime;
    if(t!==last){
      last=t;seek.value=t;stamp.textContent=t.toFixed(2)+' s';
      const active=lanes.map(({line,next,events})=>{
        let lo=0,hi=events.length;
        while(lo<hi){const mid=(lo+hi)>>1;if(events[mid][0]<=t)lo=mid+1;else hi=mid}
        const e=events[lo-1],f=events[lo];
        const pressed=e&&(e[1]>e[0]?t<e[1]:t<e[0]+.10);
        line.textContent=pressed?describe(e):'空闲';
        line.classList.toggle('active',!!pressed);
        next.textContent=f?'下一步 '+describe(f)+' · '+(f[0]-t).toFixed(2)+' 秒后':'已结束';
        return pressed?e:null;
      });
      ring.draw(active);
    }
    previewFrame=requestAnimationFrame(tick);
  }
  tick();panel.scrollIntoView({block:'nearest'});
}

function samePhrase(root,a,b,at,resume=null){
  if(!song)return message('请先选两份谱对应的音频。');
  const audio=$('audio');
  const min=Math.max(0,a.start,b.start),max=Math.min(audio.duration,a.end,b.end);
  if(!Number.isFinite(max))return message('请等音频加载完成后重试。');
  if(max-min<.3)return message('两份谱在原曲时间上没有可对照的区间。');
  const start=Math.max(min,Math.min(at,max-.3));
  const end=Math.min(max,start+6);
  const cursor=resume?Math.max(start,Math.min(end,resume.cursor)):start;
  const state={a:draftReference(a),b:draftReference(b),start,cursor,side:resume?.side??0};
  watchHands(root,a.timeline,{timeline:b.timeline,labelA:a.label,labelB:b.label,
    min,max,state,length:6});
  lastComparison=state;
  updateResumeComparison();
  if(resume){
    audio.pause();
    audio.currentTime=cursor;
  }else{
    markProject();
    play(start,end,0);
  }
}

function cueFor(experience){
  const figure=experience.figures?.find(x=>x.kind==='weave')||experience.figures?.[0];
  const point=figure?.start??experience.return_pair?.[0]??experience.checkpoints?.[0]?.time;
  return point??experience.trial_start??experience.timeline?.[0]?.[0]??0;
}
