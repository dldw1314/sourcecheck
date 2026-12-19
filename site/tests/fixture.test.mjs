import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtureRoute,matchFixture,proposition} from '../src/fixture.mjs';

const kickoff='2026-12-05T23:30:00Z';
const row=[14,100,200,16,7,kickoff,3,1,true];
const data={teams:[[16,'Man Utd','MUN'],[7,'Coventry City','COV'],[3,'Arsenal','ARS']],fixtures:[row]};
const query='Premier League: Manchester United vs Coventry City 2–1 on 2026-12-05';
for(const competition of ['FA Cup','Champions League','UEFA Champions League','欧冠','足总杯']) {
  test(competition+' cannot use a league fixture',()=>{
    const q=query.replace('Premier League',competition);
    assert.equal(fixtureRoute(q),'decline');
    assert.equal(matchFixture(q,data),null);
  });
}
for(const q of [
  'Manchester United won 2–1 on 2026-12-05',
  'Manchester United won 2–1 in the FA Cup',
  query.replace('12-05','12-06'),query.replace('12-05','12-04'),
  query.replace('Coventry City','Arsenal'),query.replace('Coventry City','Unknown'),
  query.replace('Coventry City','Man Utd'),query.split(' on ')[0],
  query+' in the Champions League',query+' after penalties'
]) test('reject '+q,()=>assert.equal(matchFixture(q,data),null));
test('unfinished or ambiguous',()=>{
  for(const fixtures of [[row,row],[[...row.slice(0,8),false]],[]])
    assert.equal(matchFixture(query,{...data,fixtures}),null);
});
test('exact scope and reversed team perspective',()=>{
  assert.deepEqual(matchFixture(query,data).chain,[14,100,200,16,kickoff,[2,1],3,7,['Man Utd','Coventry City']]);
  assert.equal(matchFixture(query.replace('Manchester United vs Coventry City','Coventry City vs Manchester United'),data).chain[3],7);
});
test('stored scope beats an unrelated original query',()=>{
  const r={kind:'football',team:16n,home:16n,away:7n,kickoff,claimed_scores:[2n,1n],claimed_outcome:1n,query:'FA Cup'};
  assert.match(proposition(r,data),/^Premier League · Man Utd vs Coventry City · 2026-12-05T23:30:00Z · 2–1 · win/);
  assert.match(proposition(r),/team #16 vs team #7/);
  assert.doesNotMatch(proposition(r),/FA Cup/);
  assert.equal(proposition({kind:'web',query:'Actual claim'}),'Actual claim');
});
test('uncertain after preflight retains both names and UTC time without a live feed',()=>{
 const record={kind:'football',team:16,opponent:7,names:['Man Utd','Coventry City'],kickoff,claimed_scores:[2,1],verdict:'INSUFFICIENT',reason:'kickoff_changed'};
 for(const feed of [undefined,{teams:[],fixtures:[]},{...data,fixtures:[[...row.slice(0,5),'2026-12-06T00:00:00Z']]}])
  assert.match(proposition(record,feed),/Man Utd vs Coventry City · 2026-12-05T23:30:00Z · 2–1/);
});
