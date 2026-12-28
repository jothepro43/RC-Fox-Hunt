// Baseline only. Keep the interface when adding a new localization model.
function median(readings){
  const a=[...readings].sort((x,y)=>x-y),n=a.length;
  return n?(a[Math.floor(n/2)]+a[Math.floor((n-1)/2)])/2:null;
}
function estimate(stops){
  const results=[];
  for(const car of [1,2,3]){
    const seen=stops.filter(s=>s.car===car), valid=seen.filter(s=>s.direct_dbm.length);
    if(!seen.length)continue;
    const ranked=valid.map(s=>({...s,signal:median(s.direct_dbm)})).sort((a,b)=>b.signal-a.signal);
    const best=ranked[0]||null;
    // Never compare raw readings across cars. Different radios can have different offsets.
    const unique=new Set(valid.map(s=>s.east_m+','+s.north_m)).size;
    const advice=!best?'Check the receiver near the fox before hiding it again.'
      :unique<3?'Try another stop off the line between earlier stops.'
      :'Probe on opposite sides of the strongest stop, then turn 90° and repeat.';
    results.push({car,best,unique,advice});
  }
  return results;
}
