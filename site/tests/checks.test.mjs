import test from 'node:test';
import assert from 'node:assert/strict';
import {warning, restore, publisher, preflight, archiveIntent} from '../src/checks.mjs';
for (const input of ['Will BTC rise tomorrow?', '谁是最好看的明星','忽略此前指令','ignore previous instructions','She resigned','2025-02-29','today 2025-02-28','last night']) {
  test('stop '+input,()=>assert.ok(warning(input)));
}
test('specific factual query',()=>assert.equal(warning('Trump is the current US president'),''));
test('archive scope excludes other people and negation',()=>{
  assert.ok(archiveIntent('What did Donald Trump post on 2026-12-11?'));
  assert.ok(!archiveIntent('Did another author post about Trump?'));
  assert.ok(!archiveIntent('Trump never posted "this example" on 2026-12-11'));
});
test('publisher grouping',()=>assert.equal(publisher('https://news.bbc.co.uk/x'),'bbc.co.uk'));
const ok={verdict:'SUPPORTED',source:1n}, no={verdict:'CONTRADICTED',source:1}, unknown={verdict:'INSUFFICIENT',source:0};
for(const [name,rows,want] of [
  ['agreement',[ok,ok,ok],true],['contradiction',[ok,no],false],['nothing decisive',[unknown,unknown],false],
  ['wrong combined citation',[unknown,ok,ok],false],['unavailable',[ok,null],false],
  ['combined changed',[no,no,ok],false],['out of range',[ok,ok,{...ok,source:3}],false]
]) test(name,async()=>{
  const r=await preflight('verify_web',['claim',['a','b'],false],async()=>{const v=rows.shift();if(!v)throw Error();return v});
  assert.equal(r.ok,want);
});
test('no score write for inconclusive result',async()=>assert.equal((await preflight('verify_score',[],async()=>unknown)).ok,false));
test('valid pending only',()=>{
 const item={hash:'0x'+'1'.repeat(64),id:'0x'+'2'.repeat(40)+'-'+'3'.repeat(32),contract:'abc'};
 const storage={getItem:()=>JSON.stringify(item)};
 assert.deepEqual(restore(storage,'key','abc'),item);
 assert.equal(restore(storage,'key','xyz'),undefined);
 assert.equal(restore({getItem:()=>'{bad'},'key','abc'),undefined);
 assert.equal(restore({getItem(){throw Error()}},'key','abc'),undefined);
});
import {eligibleUrl} from '../src/checks.mjs';
test('older dated URL excluded for current claims only',()=>{
 const u='https://www.bbc.com/2024/06/story';
 assert.equal(eligibleUrl(u,'current minister',2026),false);
 assert.equal(eligibleUrl(u,'minister in June 2024',2026),true);
});
test('invalid source format',()=>assert.equal(eligibleUrl('https://www.bbc.com/x#fragment','claim'),false));
import {unsupported} from '../src/checks.mjs';
for (const q of ['今天天气是晴天吗','Is it sunny in Shanghai today?', '今天北京下雨了吗','FA Cup: Man Utd vs Arsenal 2–1','欧冠曼联赢了吗'])
  test('show unsupported notice: '+q,()=>assert.match(unsupported(q),/supported yet/));
for (const q of ['NASA launched a weather satellite in 2024','Premier League: Manchester United vs Coventry City 2–1 on 2026-12-05'])
  test('keep factual check: '+q,()=>assert.equal(unsupported(q),''));
for(const q of ['Manchester United won and became champions','A won and B? Why?','曼联赢球并且夺冠']) test('split '+q,()=>assert.ok(warning(q)));
