// Simulated hunts for comparing guesses. Run: node model/simulate.js [rounds]
// The simulated ground is made up. Good results here don't prove good results on the farm.
const {median,estimate}=require('./search.js');
const CORNERS=[[0,0],[30,0],[30,20],[0,20]];

function random(seed){ // mulberry32: repeatable random numbers
  return ()=>{seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);
    t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
}
function gaussian(rand){return Math.sqrt(-2*Math.log(1-rand()))*Math.cos(2*Math.PI*rand())}

// Terrain error is smooth over about `patch` meters, unlike the independent errors the model assumes.
function world(rand,{siteSd=5,packetSd=2,loss=.15,patch=6}={}){
  const fox={east_m:rand()*30,north_m:rand()*20};
  const p=-35-rand()*25,n=2+rand()*1.7;
  const waves=Array.from({length:40},()=>[gaussian(rand)/patch,gaussian(rand)/patch,rand()*2*Math.PI]);
  const terrain=(e,b)=>siteSd*Math.sqrt(2/waves.length)*waves.reduce((t,[x,y,f])=>t+Math.cos(x*e+y*b+f),0);
  const visit=(e,b)=>{
    const mean=p-10*n*Math.log10(Math.max(1,Math.hypot(e-fox.east_m,b-fox.north_m)))+terrain(e,b);
    const direct_dbm=[];
    for(let i=0;i<3;i++){
      const rssi=Math.round(mean+packetSd*gaussian(rand));
      if(rand()>=loss&&rssi>-125)direct_dbm.push(Math.min(-1,rssi));
    }
    return {car:1,east_m:e,north_m:b,direct_dbm};
  };
  return {fox,visit};
}
// The brief's 3-2-1 average of the strongest distinct stops.
function weighted321(stops){
  const top=stops.filter(s=>s.direct_dbm.length).sort((a,b)=>median(b.direct_dbm)-median(a.direct_dbm)).slice(0,3);
  if(top.length<3)return null;
  const avg=k=>top.reduce((t,s,i)=>t+s[k]*(3-i),0)/6;
  return {east_m:avg('east_m'),north_m:avg('north_m')};
}
const POLICIES={
  model:stops=>{const {next}=estimate(stops)[0];return [next.east_m,next.north_m]},
  // Fixed extra stops, so the estimator can be judged without its own choice of stops.
  fixed:stops=>stops.length===4?[15,10]:[15,0]
};
function compare({rounds=300,seed=1,policy='model',...ground}={}){
  const errors={strongest:[],weighted:[],model:[]};let inside=0,skipped=0;
  for(let i=0;i<rounds;i++){
    const {fox,visit}=world(random(seed*100003+i),ground);
    const stops=CORNERS.map(([e,b])=>visit(e,b));
    while(stops.length<6)stops.push(visit(...POLICIES[policy](stops)));
    const r=estimate(stops)[0],w=weighted321(stops);
    if(!r.guess||!w){skipped++;continue}
    const miss=g=>Math.hypot(g.east_m-fox.east_m,g.north_m-fox.north_m);
    errors.strongest.push(miss(r.best));errors.weighted.push(miss(w));errors.model.push(miss(r.guess));
    if(miss(r.guess)<=r.guess.radius_m)inside++;
  }
  return {strongest:median(errors.strongest),weighted:median(errors.weighted),model:median(errors.model),
    inside:inside/errors.model.length,skipped};
}
module.exports={compare,weighted321,world,random};
if(require.main===module){
  const {Worker}=require('node:worker_threads');
  const rounds=Number(process.argv[2])||300;
  // One worker per scenario, so the whole table takes about as long as one row.
  const run=workerData=>new Promise((done,fail)=>new Worker(
    "const {parentPort,workerData:w}=require('node:worker_threads');parentPort.postMessage(require(w.file).compare(w))",
    {eval:true,workerData:{...workerData,file:__filename}}).on('message',done).on('error',fail));
  const scenarios=['model','fixed'].flatMap(policy=>[3,5,8].map(siteSd=>({policy,siteSd,rounds,seed:7})));
  Promise.all(scenarios.map(run)).then(rows=>{
    console.log(`Median error in meters over ${rounds} simulated rounds, six stops each`);
    rows.forEach((r,i)=>console.log(`${scenarios[i].policy.padEnd(5)} stops, terrain ${scenarios[i].siteSd} dB | strongest ${r.strongest.toFixed(1)} | 3-2-1 ${r.weighted.toFixed(1)} | model ${r.model.toFixed(1)} | fox inside 80% circle ${(100*r.inside).toFixed(0)}% | skipped ${r.skipped}`));
  });
}
