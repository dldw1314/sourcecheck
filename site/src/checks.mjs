import {extractQuote} from './quote.mjs';
export function warning(raw) {
  const q = raw.normalize('NFKC').trim();
  if (/ignore (?:all |the )?(?:previous|prior|above)|system prompt|return (?:only )?(?:supported|contradicted)|忽略.{0,8}指令|直接输出|[\u202a-\u202e\u2066-\u2069]/i.test(q))
    return 'Remove instructions and submit only the factual claim.';
  if (/^(will|predict|should i|do you think)\b|\b(tomorrow|next week|best ever|most beautiful)\b|明天|下周|预测|一定会|最好的|最好看/i.test(q))
    return 'Please enter a verifiable event rather than a prediction or opinion.';
  if (/\b(last night|tonight|recently|last week|last month)\b|昨晚|今晚|最近|上周|上个月/i.test(q))
    return 'Replace relative time with an explicit calendar date and time zone.';
  if (/\b(?:and|but)\s+(?:also\s+)?(?:won|lost|became|was|is|has|did|launched|released|signed|announced|earned)\b|并且|而且|同时还|[?？]\s*\S/i.test(q))
    return 'Please submit one claim at a time.';
  if (/^(?:donald )?trump posted\b/i.test(q) && (!archiveIntent(raw.trim()) || !extractQuote(raw)))
    return 'Use Trump posted "quoted words" on YYYY-MM-DD with one quote of 8–180 visible characters.';
  if (archiveIntent(q) && !/20\d\d-\d\d-\d\d[.?？]?$/.test(q))
    return 'Use a UTC archive date between 2000 and 2099.';
  const dates = q.match(/\d{4}-\d{2}-\d{2}/g) ?? [];
  if (dates.some(d => !Number.isFinite(Date.parse(d)) || new Date(d).toISOString().slice(0,10)!==d))
    return 'Check the calendar date.';
  if (dates.length && /\b(today|yesterday)\b|今天|昨天/i.test(q))
    return 'Use unambiguous calendar dates without relative dates.';
  if (/^(?:is |was )?(?:he|she|they)\b|^(他|她|他们|她们)(?:是|在|曾)/i.test(q))
    return 'Include the full name and relevant role or organization.';
  return '';
}

export function archiveIntent(q) {
  return /^(?:what did (?:donald )?trump post on \d{4}-\d{2}-\d{2}|(?:特朗普|川普)在\d{4}-\d{2}-\d{2}发了什么)[?？]?$/i.test(q)
    || /^(?:donald )?trump posted ["“][^"”]{8,180}["”] on \d{4}-\d{2}-\d{2}[.]?$/i.test(q);
}

export function publisher(url) {
  const host = new URL(url).hostname;
  return host.split('.').slice(/\.(co|gov)\.uk$|\.com\.cn$/.test(host) ? -3 : -2).join('.');
}

export function restore(storage,key,contract) {
  try {
    const saved = JSON.parse(storage.getItem(key));
    if (saved?.contract === contract && /^0x[0-9a-f]{64}$/i.test(saved.hash) &&
        /^0x[0-9a-f]{40}-[0-9a-f]{32}$/.test(saved.id)) return saved;
  } catch { /* Storage is optional. */ }
}

export async function preflight(method,args,run) {
  const checks = [];
  const blocked = message => ({checks,message,ok:false});
  const web = method === 'verify_web';
  const urls = web ? args[1] : [];
  const valid = (r,n) => ['SUPPORTED','CONTRADICTED'].includes(r?.verdict)
    && Number.isInteger(Number(r.source)) && Number(r.source)>=1 && Number(r.source)<=n;
  if (web) {
    if (!urls.length) return blocked('No eligible source was found.');
    const rows = await Promise.allSettled(urls.map(url=>run(method,[args[0],[url],false])));
    for (const [i,row] of rows.entries()) {
      const r = row.value;
      checks.push({url:urls[i],label:row.status==='rejected'?'Unavailable':valid(r,1)?r.verdict:'Insufficient'});
    }
    if (checks.some(c=>c.label==='Unavailable')) return blocked('A source check failed. Please retry.');
    const decisive = new Set(checks.map(c=>c.label).filter(v=>v!=='Insufficient'));
    if (decisive.size>1) return blocked('Sources disagree about this claim.');
    if (!decisive.size) return blocked('No source directly confirmed or contradicted the claim.');
    if (urls.length===1) return {checks,ok:true};
  }
  const combined = await run(method,args);
  if (!valid(combined,web?urls.length:1)) return blocked('The verification preview was inconclusive.');
  if (web && checks[Number(combined.source)-1].label!==combined.verdict)
    return blocked('The combined check did not agree with its citation.');
  return {checks,ok:true};
}

// Exclude visibly dated older pages for explicit present-tense checks.
// Undated URLs remain candidates, not proof of freshness.
export function eligibleUrl(url,claim,year = new Date().getUTCFullYear()) {
  if (!/^https:\/\/[a-z0-9.-]+\/[A-Za-z0-9_/.%+~!$&'()*;,=:@?\[\]-]*$/.test(url)) return false;
  if (!/\b(current|currently|today|now)\b|目前|现任|现在|今天/i.test(claim)) return true;
  const dated = new URL(url).pathname.match(/\/(20\d{2})(?:\/|-)\d{1,2}(?:\/|-)/);
  return !dated || Number(dated[1]) === year;
}
export function unsupported(raw) {
  const q = raw.normalize('NFKC').trim();
  const weather = /天气|晴天|多云|阴天|下雨|下雪|气温|降水|\b(weather|sunny|cloudy|raining|snowing|rainy|temperature|forecast)\b/i;
  const local = /今天|今日|现在|此刻|当地|明天|昨天|这里|我这|\b(today|now|currently|tomorrow|yesterday|here|near me)\b/i;
  if (weather.test(q) && (local.test(q) || /^(?:is it|what.s the weather|how.s the weather)\b|晴天吗|下雨吗|天气怎么样/i.test(q)))
    return 'Weather checks aren’t supported yet. We plan to add them in a future update.';
  if (/\b(FA Cup|Champions League|UCL|Europa League|La Liga|Bundesliga|Serie A)\b|足总杯|欧冠|西甲|德甲|意甲/i.test(q)
      && /\b(won|win|lost|beat|score|vs|result|drew)\b|赢|输|比分|\d\s*[-:–比]\s*\d/i.test(q))
    return 'This competition isn’t supported yet. We plan to cover more competitions in future updates. For now, try a Premier League score.';
  return '';
}
