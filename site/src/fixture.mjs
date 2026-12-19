const aliases = {
  arsenal: ['阿森纳'], liverpool: ['利物浦'], chelsea: ['切尔西'], 'man utd': ['manchester united', 'man united', '曼联'],
  'man city': ['manchester city', '曼城'], spurs: ['tottenham', '热刺'], newcastle: ['纽卡斯尔'],
  'coventry city': ['coventry', '考文垂'], 'aston villa': ['维拉'], 'crystal palace': ['水晶宫'],
};

// Only a complete, explicit proposition may reach verify_score.
const pattern = /^Premier League: (.+?) vs (.+?) ([0-9]{1,2})[-–:]([0-9]{1,2}) on (20[0-9]{2}-[0-9]{2}-[0-9]{2})$/i;
export function fixtureRoute(query) {
  if (pattern.test(query)) return 'league';
  if (/premier league|英超|曼联|manchester united|man utd|man united|fa cup|champions league|欧冠|足总杯|\bucl\b/i.test(query)
      && /\b(?:won|win|lost|drew|score|result|beat|vs)\b|比分|赢|输|\d\s*[-:–比]\s*\d/i.test(query)) return 'decline';
  return 'web';
}

export function matchFixture(query, {teams, fixtures}) {
  const parsed = query.match(pattern);
  if (!parsed) return null;
  const [,first,second,x,y,day] = parsed;
  function resolve(text) {
    const found = teams.filter(([,name,short]) =>
      [name,short,...(aliases[name.toLowerCase()] ?? [])].some(a => a.toLowerCase() === text.toLowerCase()));
    return found.length === 1 ? found[0][0] : null;
  }
  const a = resolve(first), b = resolve(second);
  if (!a || !b || a === b) return null;
  const matches = fixtures.filter(([, , ,h,v,k]) =>
    ((a === h && b === v) || (a === v && b === h)) && k && k.endsWith('Z') && k.slice(0,10) === day);
  if (matches.length !== 1) return null;
  const [round,id,code,,,kickoff,hs,vs,finished] = matches[0];
  if (!round || finished !== true || !Number.isInteger(hs) || !Number.isInteger(vs)) return null;
  return {kind:'football', chain:[round,id,code,a,kickoff,[Number(x),Number(y)],3,b,[a,b].map(id=>teams.find(t=>t[0]===id)[1])]};
}

// Never reuse the search string, even for a restored pending transaction.
export function proposition(record, data) {
  if (record.kind !== 'football') return record.query || '';
  const team = Number(record.team);
  const home = Number(record.home), away = Number(record.away);
  const exact = data?.fixtures.some(([, , ,h,v,k]) => h===home && v===away && k===record.kickoff);
  const name = id => record.names?.[id===team?0:1] || (exact && data.teams.find(([n])=>n===id)?.[1]) || 'team #'+id;
  const opponent = Number(record.opponent ?? (team===home ? away : home));
  const pair = record.kickoff ? name(team)+' vs '+name(opponent)+' · '+record.kickoff : name(team)+' · fixture unavailable';
  const score = record.claimed_scores?.join('–');
  const outcome = record.claimed_outcome == null ? '' : ({'-1':'loss',0:'draw',1:'win'})[String(record.claimed_outcome)];
  return 'Premier League · '+pair+' · '+[score,outcome].filter(Boolean).join(' · ')+' (first team perspective)';
}
