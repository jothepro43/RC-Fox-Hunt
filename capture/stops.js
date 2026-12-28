// Capture interface. Accept only a packet from the known transmitter with positive
// starting hop count and reliable hop metadata. Reject ambiguous zero-start cases,
// except Range Test pings: those are sent with no hops, so no radio relays them.
function directReading(packet, foxId) {
  if(!packet || typeof foxId!=='string' || !foxId || packet.fromId!==foxId || packet.viaMqtt || packet.viaMQTT) return null;
  const {hopStart,hopLimit,rxRssi}=packet;
  const zeroHopPing=(packet.portnum||packet.decoded?.portnum)==='RANGE_TEST_APP'&&!hopStart&&!hopLimit;
  if(!zeroHopPing&&(!Number.isInteger(hopStart)||hopStart<1||hopStart>7||hopLimit!==hopStart)) return null;
  return Number.isInteger(rxRssi)&&rxRssi<0&&rxRssi>=-160?rxRssi:null;
}
function validateStop(s){
  if(!s||!Number.isInteger(s.car)||s.car<1||s.car>3)throw Error('Use car 1, 2 or 3.');
  if(![s.east_m,s.north_m].every(x=>Number.isFinite(x)&&x>=0&&x<=5000))throw Error('Offsets must be between 0 and 5,000 meters.');
  if(!Array.isArray(s.direct_dbm)||s.direct_dbm.length>100||!s.direct_dbm.every(x=>Number.isInteger(x)&&x<0&&x>=-160))throw Error('Enter negative whole dBm readings or leave empty for no direct signal.');
  return {car:s.car,east_m:s.east_m,north_m:s.north_m,direct_dbm:[...s.direct_dbm]};
}
function parseLog(data){
  if(data?.version!==1||!['practice','field'].includes(data.mode)||!Array.isArray(data.stops)||data.stops.length>500)throw Error('Expected a v1 hunt log with 500 stops or fewer.');
  return data.stops.map(validateStop);
}
if(typeof module!=='undefined')module.exports={directReading,validateStop,parseLog};
