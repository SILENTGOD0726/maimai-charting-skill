"use strict";
// Same centered 128 ms spectrum and 20 ms hop as pitch_evidence.py.
function measurePitch(a,b){
  const size=2048, half=size/2, hop=320, rate=16000;
  const real=new Float64Array(size), imag=new Float64Array(size);
  const reversed=new Uint16Array(size), window=new Float64Array(size);
  const cos=new Float64Array(half), sin=new Float64Array(half);
  for(let i=0;i<size;i++){
    reversed[i]=(reversed[i>>1]>>1)|((i&1)*half);
    window[i]=.5-.5*Math.cos(2*Math.PI*i/(size-1));
    if(i<half){
      cos[i]=Math.cos(-2*Math.PI*i/size);
      sin[i]=Math.sin(-2*Math.PI*i/size);
    }
  }
  const start=Math.ceil(195*size/rate), stop=Math.floor(980*size/rate);
  const frames=[];
  for(let center=0;center<a.length;center+=hop){
    let energy=0;
    for(let i=0;i<size;i++){
      const j=center+i-half;
      const x=j<0||j>=a.length?0:window[i]*(a[j]+b[j])*.5;
      real[reversed[i]]=x;
      energy+=x*x;
    }
    if(energy<.000014)continue;
    imag.fill(0);
    for(let width=2;width<=size;width*=2){
      const middle=width/2, stride=size/width;
      for(let i=0;i<size;i+=width){
        for(let j=0;j<middle;j++){
          const left=i+j, right=left+middle, k=j*stride;
          const x=real[right]*cos[k]-imag[right]*sin[k];
          const y=imag[right]*cos[k]+real[right]*sin[k];
          real[right]=real[left]-x;
          imag[right]=imag[left]-y;
          real[left]+=x;
          imag[left]+=y;
        }
      }
    }
    let sum=0, bandSum=0, peak=start;
    for(let k=0;k<=half;k++){
      real[k]=real[k]**2+imag[k]**2;
      sum+=real[k];
      if(k>=2)bandSum+=real[k];
      if(start<=k&&k<=stop&&real[k]>real[peak])peak=k;
    }
    if(sum<.015||real[peak]<=Math.max(real[peak-1],real[peak+1]))continue;
    if(real[peak-1]+real[peak]+real[peak+1]<.09*bandSum)continue;
    let rival=0;
    for(let k=start;k<=stop;k++)if(Math.abs(k-peak)>2)rival=Math.max(rival,real[k]);
    if(rival>.76*real[peak])continue;
    const l=Math.log(real[peak-1]+1e-12), m=Math.log(real[peak]+1e-12), r=Math.log(real[peak+1]+1e-12);
    const hz=(peak+.5*(l-r)/(l-2*m+r))*rate/size;
    frames.push([center/hop*2,Math.round(69+12*Math.log2(hz/440))]);
  }
  return frames;
}
// Offline Web Audio path. Match peaks from 10 ms energy changes in two bands.
async function measureSong(file){
  const Context=window.OfflineAudioContext||window.webkitOfflineAudioContext;
  if(!Context)throw Error('此浏览器不支持本地音频解码，请换用新版桌面浏览器。');
  const ctx=new Context(1,1,16000);
  let decoded;
  try{decoded=await ctx.decodeAudioData(await file.arrayBuffer())}
  catch{throw Error('浏览器无法解码此文件，请试用 WAV 或 MP3。')}
  const duration=decoded.duration;
  if(duration<8||duration>900)throw Error('音频需为 8 秒至 15 分钟。');
  const a=decoded.getChannelData(0),b=decoded.numberOfChannels>1?decoded.getChannelData(1):a;
  const flux=[],energy=[],timbre=[],bands=[];
  let bass=0,body=0;
  const db=x=>Math.max(-120,Math.min(30,Math.round(10*Math.log10(Math.max(1e-12,x/160)))));
  let prev=0,low=0,high=0;
  for(let i=0;i<a.length;i+=160){
    let sum=0,edge=0,lo=0,mid=0,hi=0;
    for(let j=i;j<Math.min(i+160,a.length);j++){
      const s=(a[j]+b[j])*.5;
      sum+=s*s;edge+=(s-prev)**2;prev=s;
      bass=.08*s+.92*bass;body=.6*s+.4*body;
      lo+=bass*bass;mid+=(body-bass)**2;hi+=(s-body)**2;
    }
    energy.push(sum/160);bands.push([db(lo),db(mid),db(hi)]);
    // Difference energy relative to signal energy. A brightness cue, not source separation.
    timbre.push(Math.max(-60,Math.min(6,Math.round(10*Math.log10((edge+1e-9)/(sum+1e-9))))));
    const l=Math.log1p(100*sum),h=Math.log1p(300*edge);
    flux.push(Math.max(0,l-low)+Math.max(0,h-high));
    low=l;high=h;
  }
  const peaks=[];
  for(let i=0;i<flux.length;i++){
    if(flux[i]<.035||flux[i]<(flux[i-1]||0)||flux[i]<=(flux[i+1]||0))continue;
    const last=peaks[peaks.length-1];
    if(last&&i-last[0]<5){if(last[1]<flux[i])peaks.pop();else continue}
    peaks.push([i,flux[i]]);
  }
  const scale=peaks.map(p=>p[1]).sort((x,y)=>x-y)[Math.floor(peaks.length*.93)]||1;
  const attacks=peaks.map(([i,v])=>[i/100,Math.min(1,v/scale)]);
  const band_attacks=peaks.map(([i])=>[i,...[0,1,2].map(j=>{
    const pre=Math.max(-72,...bands.slice(Math.max(0,i-4),i).map(z=>z[j]));
    const post=Math.max(...bands.slice(i,i+3).map(z=>z[j]));
    return Math.max(-60,Math.min(72,post-pre));
  })]);
  return {duration,energy,attacks,timbre,band_attacks,pitch_frames:measurePitch(a,b)};
}
// Score regular onset alignments. Keep competing half and double time interpretations.
function estimate(attacks,seconds){
  if(seconds<7.99||attacks.length<8)return [];
  const top=attacks.slice().sort((a,b)=>b[1]-a[1]).slice(0,900);
  function score(bpm){
    const f=bpm*Math.PI/30;
    let x=0,y=0,u=0,v=0;
    for(const [t,w] of top){
      const c=Math.cos(f*t),s=Math.sin(f*t);
      x+=w*c;y+=w*s;u+=w*(2*c*c-1);v+=w*2*c*s;
    }
    const strength=Math.hypot(x,y)+.55*Math.hypot(u,v);
    return {bpm:+bpm.toFixed(3),value:strength*(bpm>220?.65:1),anchor_s:((Math.atan2(y,x)/f)%(60/bpm)+60/bpm)%(60/bpm)};
  }
  const grid=[],step=Math.min(.5,15/seconds);
  for(let b=60;b<300;b+=step)grid.push(score(b));
  const result=[];
  for(const item of grid.sort((a,b)=>b.value-a.value)){
    if(result.some(q=>Math.abs(q.bpm-item.bpm)<2))continue;
    let best=item;
    for(let j=-10;j<=10;j++){
      const s=score(item.bpm+j*step/10);
      if(s.value>best.value)best=s;
    }
    if(best.value<top.reduce((s,p)=>s+p[1],0)*.10)break;
    result.push(best);
    if(result.length===4)break;
  }
  return result;
}
// Compare phase residuals in three independent time slices. Avoid rounding
// fractional tempos unless the alternative also holds at the end of the file.
function refineGrid(attacks,duration,candidate){
  const {bpm,anchor_s}=candidate;
  function fit(rate){
    const beat=60/rate,bins=[[],[],[]];
    for(const [t,w] of attacks){
      if(w<.65)continue;
      const dt=(t-anchor_s+beat*1.5)%beat-beat/2;
      if(Math.abs(dt)<=Math.min(.058,beat*.225))bins[Math.min(2,Math.floor(t*3/duration))].push(dt);
    }
    if(bins.some(b=>b.length<6))return null;
    const offsets=bins.map(b=>b.sort((x,y)=>x-y)[Math.floor(b.length/2)]);
    const spread=Math.max(...offsets)-Math.min(...offsets);
    const delta=offsets.sort((x,y)=>x-y)[1];
    const residuals=bins.flat().map(t=>Math.abs(t-delta)).sort((x,y)=>x-y);
    if(spread>.020||residuals[Math.floor(residuals.length/2)]>.021)return null;
    return {bpm:rate,anchor_s:(anchor_s+delta+beat)%beat,spread};
  }
  const raw=fit(bpm);
  const rounded=Math.abs(Math.round(bpm)-bpm)<.06?fit(Math.round(bpm)):null;
  const use=rounded&&rounded.spread<.012&&(!raw||rounded.spread<=raw.spread+.003)?rounded:raw;
  return use||candidate;
}
function browserPlan(data){
  const {duration,energy,attacks}=data,candidates=estimate(attacks,duration);
  const p={duration_s:duration,engine:'browser',tempo_candidates:candidates,grid:null,warnings:[],checkpoints:[],spans:[]};
  if(!candidates.length){p.warnings.push(attacks.length<8?'insufficient_onsets':'weak_periodicity');return p}
  const {bpm,anchor_s}=refineGrid(attacks,duration,candidates[0]),beat=60/bpm;
  p.grid={bpm,anchor_s:+anchor_s.toFixed(5)};
  for(let i=0;i<3;i++){
    const a=i*duration/3,b=(i+1)*duration/3;
    const local=estimate(attacks.filter(([t])=>t>=a&&t<b),b-a)[0];
    const delta=local&&Math.abs(local.bpm-bpm)<.15?Math.round(1000*((local.anchor_s-anchor_s+beat*1.5)%beat-beat*.5)):null;
    p.checkpoints.push({start_s:a,end_s:b,local_bpm:local?.bpm??null,phase_delta_ms:delta});
  }
  if(p.checkpoints.some(x=>!x.local_bpm))p.warnings.push('insufficient_local_tempo');
  if(p.checkpoints.some(x=>x.local_bpm&&Math.abs(x.local_bpm/bpm-1)>.025))p.warnings.push('local_tempo_disagreement');
  if(p.checkpoints.some(x=>x.phase_delta_ms===null||Math.abs(x.phase_delta_ms)>45))p.warnings.push('check_alignment_or_tempo_changes');
  p.warnings.push('verify_half_or_double_time');
  for(let a=0;a<duration;a+=32*beat){
    const b=Math.min(duration,a+32*beat),part=energy.slice(Math.round(a*100),Math.round(b*100));
    const power=part.reduce((s,v)=>s+v,0)/Math.max(part.length,1);
    const cues=attacks.filter(([t])=>t>=a&&t<b).sort((x,y)=>y[1]-x[1]).slice(0,3);
    p.spans.push({start_s:a,end_s:b,rms_dbfs:power?10*Math.log10(power):null,listen_s:cues.map(x=>x[0]).sort((x,y)=>x-y)});
  }
  return p;
}
