// Fox search model. estimate(stops) keeps the baseline fields (car, best, unique, advice)
// and adds guess, next and reason. The car uses next to choose where to drive.
//
// Each grid cell is scored as a possible fox position, assuming
//   RSSI = P - 10 * n * log10(distance) + noise
// P (signal at 1 m) is unknown and integrated out, so no radio calibration is needed.
// Stops with no packets are not used as evidence: a missed packet has many causes.
const SEARCH={
  course:{east_m:30,north_m:20}, // Grows if a stop lies outside it.
  falloffs:[2,2.5,3,3.5],        // Path-loss exponents n to average over.
  siteSd:5,                      // dB. Terrain and reflections: fixed at one position.
  packetSd:2,                    // dB. Packet-to-packet: shrinks with more packets.
  pMean:-40,pSd:20,              // Broad prior for P, in dBm.
  minStops:3,                    // Distinct positions needed before guessing.
  minMove:3                      // Meters between a proposed stop and any earlier one.
};
function median(readings){
  const a=[...readings].sort((x,y)=>x-y),n=a.length;
  return n?(a[Math.floor(n/2)]+a[Math.floor((n-1)/2)])/2:null;
}
// Combine readings from repeat visits. Parking twice in one place doesn't average out terrain.
function byPosition(stops){
  const spots=new Map();
  for(const s of stops){
    const key=s.east_m+','+s.north_m;
    if(!spots.has(key))spots.set(key,{east_m:s.east_m,north_m:s.north_m,readings:[]});
    spots.get(key).readings.push(...s.direct_dbm);
  }
  return [...spots.values()];
}
function pathLoss(n,e1,n1,e2,n2){return 10*n*Math.log10(Math.max(1,Math.hypot(e1-e2,n1-n2)))}
function locate(stops,options={}){
  const o={...SEARCH,...options},spots=byPosition(stops),heard=spots.filter(s=>s.readings.length);
  const width=Math.max(o.course.east_m,...spots.map(s=>s.east_m));
  const height=Math.max(o.course.north_m,...spots.map(s=>s.north_m));
  // 0.5 m cells on the normal course, coarser on a big one so the page stays responsive.
  const step=Math.max(.5,Math.sqrt(width*height/2400));
  const obs=heard.map(s=>({...s,signal:median(s.readings),weight:1/(o.siteSd**2+o.packetSd**2/s.readings.length)}));
  const priorWeight=1/o.pSd**2,total=obs.reduce((t,s)=>t+s.weight,priorWeight);
  const cells=[];let top=-Infinity;
  for(let i=0;i<=Math.floor(width/step+1e-9);i++)for(let j=0;j<=Math.floor(height/step+1e-9);j++)for(const n of o.falloffs){
    const e=i*step,b=j*step;
    // r is what each stop implies P would be if the fox were here. Good cells agree on it.
    const r=obs.map(s=>s.signal+pathLoss(n,s.east_m,s.north_m,e,b));
    const p=r.reduce((t,v,k)=>t+v*obs[k].weight,o.pMean*priorWeight)/total;
    const score=-.5*(r.reduce((t,v,k)=>t+obs[k].weight*(v-p)**2,0)+priorWeight*(p-o.pMean)**2);
    top=Math.max(top,score);cells.push({e,b,n,p,score});
  }
  let sum=0;for(const c of cells){c.w=Math.exp(c.score-top);sum+=c.w}
  let ge=0,gn=0;for(const c of cells){c.w/=sum;ge+=c.w*c.e;gn+=c.w*c.b}

  let guess=null;
  if(heard.length>=o.minStops){
    const away=cells.map(c=>[Math.hypot(c.e-ge,c.b-gn),c.w]).sort((a,b)=>a[0]-b[0]);
    let mass=0,radius=0;for(const [d,w] of away){mass+=w;radius=d;if(mass>=.8)break}
    // radius_m: the model puts 80% of its belief inside this circle. Unproven until field-tested.
    guess={east_m:+ge.toFixed(1),north_m:+gn.toFixed(1),radius_m:+radius.toFixed(1)};
  }

  // Next stop: where the remaining fox positions disagree most about the signal we'd hear.
  // Candidates sit on a 5 m lattice (coarser on a big course) so they are easy to mark out.
  const pitch=Math.max(5,Math.ceil(Math.max(width,height)/12));
  const likely=cells.filter(c=>c.w>1e-7);
  let next=null,most=-1;
  for(let e=0;e<=width;e+=pitch)for(let b=0;b<=height;b+=pitch){
    if(spots.some(s=>Math.hypot(s.east_m-e,s.north_m-b)<o.minMove))continue;
    let mean=0,square=0,weight=0;
    for(const c of likely){const v=c.p-pathLoss(c.n,e,b,c.e,c.b);mean+=c.w*v;square+=c.w*v*v;weight+=c.w}
    const spread=square/weight-(mean/weight)**2;
    if(spread>most){most=spread;next={east_m:e,north_m:b}}
  }
  const reason=!next?'No untested stops left on the course.'
    :'Predicted signal here varies by about ±'+Math.sqrt(Math.max(0,most)).toFixed(0)+' dB across likely fox positions, the most of any untested stop.';
  // options.map also returns the belief for each cell, for drawing.
  return o.map?{guess,next,reason,map:{step,cells}}:{guess,next,reason};
}
function estimate(stops,options){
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
    results.push({car,best,unique,advice,...locate(seen,options)});
  }
  return results;
}
if(typeof module!=='undefined')module.exports={SEARCH,median,locate,estimate};
