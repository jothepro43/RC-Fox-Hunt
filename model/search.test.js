// Run: node --test model/search.test.js
const test=require('node:test'),assert=require('node:assert/strict');
const {estimate}=require('./search.js'),{compare,weighted321}=require('./simulate.js');
const practice=require('../examples/practice.json').stops;
const stop=(east_m,north_m,...direct_dbm)=>({car:1,east_m,north_m,direct_dbm});

test('baseline fields are unchanged',()=>{
  const [r]=estimate(practice);
  assert.equal(r.car,1);assert.equal(r.best.signal,-73);
  assert.equal(r.best.east_m,30);assert.equal(r.best.north_m,20);assert.equal(r.unique,4);
  assert.deepEqual(estimate([]),[]);
});
test('3-2-1 average matches the brief',()=>{
  const g=weighted321(practice);
  assert.equal(g.east_m,25);assert.equal(g.north_m.toFixed(1),'13.3');
});
test('noiseless readings recover the fox',()=>{
  const fox=[21,7],at=(e,b)=>stop(e,b,-45-27*Math.log10(Math.max(1,Math.hypot(e-fox[0],b-fox[1]))));
  const {guess}=estimate([at(0,0),at(30,0),at(30,20),at(0,20),at(15,10),at(25,5)],{siteSd:.5,packetSd:.1})[0];
  assert.ok(Math.hypot(guess.east_m-fox[0],guess.north_m-fox[1])<1,JSON.stringify(guess));
});
test('a constant receiver offset barely moves the guess',()=>{
  const a=estimate(practice)[0].guess;
  const b=estimate(practice.map(s=>({...s,direct_dbm:s.direct_dbm.map(x=>x-10)})))[0].guess;
  assert.ok(Math.hypot(a.east_m-b.east_m,a.north_m-b.north_m)<1.5,JSON.stringify([a,b]));
});
test('fewer than three heard positions gives a next stop but no guess',()=>{
  for(const stops of [[stop(0,0)],[stop(0,0,-90),stop(0,0,-91),stop(30,0,-80),stop(30,20)]]){
    const [r]=estimate(stops);
    assert.equal(r.guess,null);assert.ok(r.next);assert.ok(r.reason);
  }
});
test('next stop is on the course and not a repeat, even where nothing was heard',()=>{
  const stops=[...practice];
  for(let i=0;i<8;i++){
    const {next}=estimate(stops)[0];
    assert.ok(next.east_m>=0&&next.east_m<=30&&next.north_m>=0&&next.north_m<=20);
    assert.ok(stops.every(s=>Math.hypot(s.east_m-next.east_m,s.north_m-next.north_m)>=3));
    stops.push(stop(next.east_m,next.north_m));
  }
});
test('a very large course still returns finite numbers',()=>{
  const {guess,next}=estimate([stop(0,0,-110),stop(5000,0,-100),stop(5000,5000,-95)])[0];
  assert.ok([guess.east_m,guess.north_m,guess.radius_m,next.east_m,next.north_m].every(Number.isFinite));
});
test('guess and next stop use the chosen area',()=>{
  const course={east_m:80,north_m:60},at=(e,b)=>stop(e,b,Math.round(-45-27*Math.log10(Math.max(1,Math.hypot(e-62,b-41)))));
  const {guess,next}=estimate([at(0,0),at(80,0),at(80,60),at(0,60),at(60,30),at(50,50)],{course,siteSd:1})[0];
  assert.ok(Math.hypot(guess.east_m-62,guess.north_m-41)<4,JSON.stringify(guess));
  assert.ok(next.east_m<=80&&next.north_m<=60);
  const small=estimate([stop(0,0,-60),stop(10,0,-55),stop(10,8,-50)],{course:{east_m:10,north_m:8}})[0];
  assert.ok(small.guess.east_m<=10&&small.guess.north_m<=8&&small.next.east_m<=10&&small.next.north_m<=8);
});
test('beats both baselines in simulation, with either choice of stops',()=>{
  for(const policy of ['model','fixed']){
    const r=compare({rounds:300,policy});
    assert.ok(r.model<r.strongest&&r.model<r.weighted,policy+JSON.stringify(r));
  }
});
