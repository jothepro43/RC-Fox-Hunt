const el=id=>document.getElementById(id);
const sample={
  "version": 1,
  "mode": "practice",
  "stops": [
    {"car": 1, "east_m": 0,  "north_m": 0,  "direct_dbm": [-93, -90, -92]},
    {"car": 1, "east_m": 30, "north_m": 0,  "direct_dbm": [-81, -84, -82]},
    {"car": 1, "east_m": 30, "north_m": 20, "direct_dbm": [-75, -71, -73]},
    {"car": 1, "east_m": 0,  "north_m": 20, "direct_dbm": [-88, -87, -85]}
  ]
};
let log={version:1,mode:'field',stops:[]};
const msg=t=>el('msg').textContent=t;
function draw(){
  const canvas=el('map'),ctx=canvas.getContext('2d'),d=devicePixelRatio||1;
  const w=canvas.clientWidth,h=canvas.clientHeight;
  canvas.width=w*d;canvas.height=h*d;ctx.scale(d,d);
  const rows=log.stops,xmax=Math.max(30,...rows.map(s=>s.east_m)),ymax=Math.max(20,...rows.map(s=>s.north_m));
  const unit=Math.min((w-78)/xmax,(h-76)/ymax);
  const x=a=>40+(w-78-unit*xmax)/2+a*unit,y=b=>34+(h-76+unit*ymax)/2-b*unit;
  ctx.fillStyle='#45615f';ctx.strokeStyle='#c9dad1';ctx.font='12px Segoe UI, sans-serif';
  for(let i=0;i<=4;i++){
    const a=i*xmax/4,b=i*ymax/4;
    ctx.beginPath();ctx.moveTo(x(a),y(0));ctx.lineTo(x(a),y(ymax));
    ctx.moveTo(x(0),y(b));ctx.lineTo(x(xmax),y(b));ctx.stroke();
    ctx.textAlign='center';ctx.fillText(+a.toFixed(1),x(a),y(0)+30);
    ctx.textAlign='right';ctx.fillText(+b.toFixed(1),x(0)-20,y(b)+4);
  }
  ctx.textAlign='left';ctx.fillText('N ↑',6,16);ctx.textAlign='right';ctx.fillText('E →',w-4,h-6);
  ctx.beginPath();rows.forEach((s,i)=>ctx[i?'lineTo':'moveTo'](x(s.east_m),y(s.north_m)));
  ctx.strokeStyle='#79968c';ctx.setLineDash([5,4]);ctx.stroke();ctx.setLineDash([]);
  const best=estimate(rows)[0]?.best;
  rows.forEach((s,i)=>{
    const a=x(s.east_m),b=y(s.north_m),m=median(s.direct_dbm);
    if(best&&m===best.signal){ctx.beginPath();ctx.arc(a,b,16,0,7);ctx.strokeStyle='#c36804';ctx.lineWidth=2;ctx.stroke()}
    ctx.beginPath();ctx.arc(a,b,12,0,7);ctx.fillStyle=m===null?'#766e65':'#006759';ctx.fill();
    ctx.fillStyle='white';ctx.font='bold 12px Segoe UI, sans-serif';ctx.textAlign='center';ctx.fillText(m===null?'×':i+1,a,b+4);
  });
}
function render(){
  const rows=log.stops;
  el('mode').textContent=log.mode.toUpperCase();
  el('count').textContent=rows.length+' stops · meters';
  el('list').replaceChildren();
  rows.forEach((s,i)=>{
    const tr=document.createElement('tr');
    for(const v of [i+1,s.car,s.east_m,s.north_m,s.direct_dbm.length,median(s.direct_dbm)??'—']){
      const td=document.createElement('td');td.textContent=v;tr.append(td);
    }
    el('list').prepend(tr);
  });
  const result=estimate(rows)[0], b=result?.best;
  el('summary').textContent=(b?'Strongest stop · '+b.east_m+' m east, '+b.north_m+' m north ('+b.signal+' dBm). ':'')+(result?.advice||'Start at the southwest marker (0, 0) or try the practice lap.');
  el('undo').disabled=el('export').disabled=!rows.length;
  draw();
}
function replace(data){
  if(log.stops.length&&!confirm('Replace the current round? Save JSON first if you need these readings.'))return;
  log=structuredClone(data);el('form').reset();msg('');render();
}
el('practice').onclick=()=>replace(sample);
el('reset').onclick=()=>replace({version:1,mode:'field',stops:[]});
el('undo').onclick=()=>{log.stops.pop();msg('');render()};
el('form').onsubmit=e=>{
  e.preventDefault();
  try{
    const raw=el('rssi').value.trim();
    if(raw&&!/^-\d+(?:(?:\s*,\s*|\s+)-\d+)*$/.test(raw))throw Error('Use negative whole numbers separated by spaces or commas.');
    if(raw&&!el('verified').checked)throw Error('Verify the fox ID and direct path before adding readings.');
    if(log.stops.length>=500)throw Error('Save and start a new round after 500 stops.');
    log.stops.push(validateStop({car:1,east_m:el('east').valueAsNumber,north_m:el('north').valueAsNumber,direct_dbm:raw?raw.split(/[\s,]+/).map(Number):[]}));
    el('form').reset();msg('');render();el('east').focus();
  }catch(err){msg(err.message)}
};
el('file').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  try{
    if(f.size>2000000)throw Error('File too large.');
    const obj=JSON.parse(await f.text()),items=parseLog(obj);
    if(!items.length||items.some(s=>s.car!==1))throw Error('Use a nonempty log for car 1.');
    if(log.stops.length&&obj.mode!==log.mode)throw Error('Keep practice and field data separate. Start a new round first.');
    if(log.stops.length+items.length>500)throw Error('500 stops maximum.');
    if(log.stops.length&&!confirm('Append '+items.length+' stops? Check that these are from the same round and have not already been added.'))return;
    log.mode=obj.mode;log.stops.push(...items);msg('');render();
  }catch(err){msg(err.message)}finally{e.target.value=''}
};
el('export').onclick=()=>{
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(log,null,2)],{type:'application/json'}));
  a.download='fox-'+log.mode+'-'+Date.now()+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
window.addEventListener('resize',draw);render();
