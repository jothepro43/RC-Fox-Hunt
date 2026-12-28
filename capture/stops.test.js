// Run: node --test capture/stops.test.js
const test=require('node:test'),assert=require('node:assert/strict');
const {directReading}=require('./stops.js');
for(const c of require('./packet-cases.json'))test(c.name,()=>assert.equal(directReading(c.packet,'!f0'),c.dbm));
