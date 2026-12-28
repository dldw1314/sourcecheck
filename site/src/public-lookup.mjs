import {extractQuote} from './quote.mjs';
import { archiveIntent, publisher, preflight, eligibleUrl } from './checks.mjs';
import { createAccount, createClient } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';

const archive = 'https://www.trumpstruth.org';
const profile = 'https://truthsocial.com/@realDonaldTrump';
export async function preview(address,method,args) {
  return preflight(method,args,(name,values)=>simulate(address,name,[crypto.randomUUID().replaceAll('-', ''),...values]));
}
const supportedHost = /(?:^|\.)(?:gov|gov\.uk|edu|europa\.eu|un\.org|who\.int|esa\.int|oecd\.org|worldbank\.org|bbc\.com|bbc\.co\.uk|apnews\.com|reuters\.com|theguardian\.com|cnn\.com|abcnews\.com|abcnews\.go\.com|cnbc\.com|aljazeera\.com|dw\.com|france24\.com|npr\.org|cbc\.ca|nature\.com|science\.org|scientificamerican\.com|space\.com|arstechnica\.com|nodejs\.org|python\.org|rust-lang\.org|premierleague\.com|fifa\.com|uefa\.com|espn\.com|apple\.com|microsoft\.com|google\.com|openai\.com|news\.cn|xinhuanet\.com|people\.com\.cn|cctv\.com|chinanews\.com\.cn|thepaper\.cn|caixin\.com|scmp\.com)$/i;
const verdicts = { SUPPORTED: 'true', CONTRADICTED: 'false', INSUFFICIENT: 'unknown', ANSWER: 'answer' };
const millisPerDay = 86400000;
let network;
let simulation;
import { fixtureRoute, matchFixture } from './fixture.mjs';

async function simulate(address, functionName, args) {
  simulation ??= createClient({ chain: studionet, account: createAccount() });
  const result = await simulation.simulateWriteContract({ address, functionName, args, leaderOnly: true });
  return result instanceof Map ? Object.fromEntries(result) : result;
}

async function discover(compiled, method, args) {
  const result = await simulate(compiled.discovery, method, args);
  if (!result) throw new Error('The public source did not return data.');
  return JSON.parse(result);
}

function dateKey(timestamp, offset = 0) {
  return new Date(timestamp + offset * 60000).toISOString().slice(0, 10);
}

function explicitDay(query, offset) {
  const found = query.match(/\b20\d\d-\d\d-\d\d\b/);
  if (found) return found[0];
  const shift = /\byesterday\b|\blast night\b|昨天|昨晚/i.test(query) ? -1
    : /\btoday\b|\btonight\b|今天|今晚/i.test(query) ? 0 : null;
  return shift === null ? null : dateKey(Date.now() + shift * millisPerDay, offset);
}

function normalize(text) {
  return text.normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
}

function publishedUrl(link) {
  try {
    let url = new URL(link, 'https://lite.duckduckgo.com/');
    const publisher = url.searchParams.get('uddg') || (url.hostname === 'www.bing.com' && url.searchParams.get('url'));
    if (publisher) url = new URL(publisher);
    if (url.protocol !== 'https:' || url.username || url.password || url.port || !url.hostname.includes('.')) return '';
    url.hash = '';
    for (const key of [...url.searchParams.keys()]) {
      if (/^(?:utm_|fbclid$|gclid$)/.test(key)) url.searchParams.delete(key);
    }
    return url.href.length <= 430 ? url.href : '';
  } catch {
    return '';
  }
}

function terms(value) {
  const excluded = new Set(['the', 'was', 'did', 'with', 'and', 'for', 'has', 'are', 'that', 'this', 'is', 'in', 'on', 'to', 'at', 'of', 'it']);
  return new Set((value.toLowerCase().match(/[a-z0-9]{2,}|[\u4e00-\u9fff]{2}/g) ?? []).filter((word) => !excluded.has(word)));
}

function officialSources(query) {
  const nodeRelease = query.match(/\bnode\.js\s+v?(\d+\.\d+\.\d+)\b/i);
  if (nodeRelease) return [[`Node.js ${nodeRelease[1]} release notes`, `https://nodejs.org/en/blog/release/v${nodeRelease[1]}`]];
  if (/\bartemis (?:ii|2)\b/i.test(query)) return [['NASA Artemis II mission', 'https://www.nasa.gov/mission/artemis-ii/']];
  if (/\bjames webb\b|\bjwst\b/i.test(query)) return [['NASA Science: Webb’s launch', 'https://science.nasa.gov/mission/webb/launch/']];
  if (/\biphone 17\b/i.test(query)) return [['Apple Newsroom: iPhone 17 debut', 'https://www.apple.com/newsroom/2025/09/apple-debuts-iphone-17/']];
  return [];
}

async function webLookup(compiled, query, day) {
  const office = query.match(/^(特朗普|川普|唐纳德·特朗普|拜登|乔·拜登|奥巴马|哈里斯|万斯)(?:现在|目前)?(?:是|是不是|是否是|担任)(?:现任)?美国(?:现任)?总统(?:吗|么|嘛)?[？?。]*$/);
  const names = {特朗普:'Donald Trump',川普:'Donald Trump','唐纳德·特朗普':'Donald Trump',拜登:'Joe Biden','乔·拜登':'Joe Biden',奥巴马:'Barack Obama',哈里斯:'Kamala Harris',万斯:'JD Vance'};
  if (office) query = names[office[1]] + ' is the current President of the United States';
  if (/^(?:is .+ (?:the )?(?:current )?(?:us|u\.s\.|american) president|is .+ (?:the )?(?:current )?president of the (?:us|u\.s\.|united states)|.+ is (?:the )?(?:current )?(?:us president|president of the united states))[?.!]*$/i.test(query)) {
    const claim = query.replace(/[?!.]+$/, '');
    const urls = ['https://www.usa.gov/presidents', 'https://www.whitehouse.gov/administration/'];
    return {kind:'web', question:false, chain:[claim,urls,false]};
  }
  const question = /^(?:what|when|why|who|where|which|how)\b|什么|是谁|谁是|何时|哪里|为何|为什么|怎么回事/i.test(query);
  const claim = (day ? query.replace(/\byesterday\b|\blast night\b|\btoday\b|\btonight\b|昨天|昨晚|今天|今晚/gi, day) : query)
    .replace(/^(?:is it true that\s+|fact check\s*:?\s*)/i, '').replace(/[?？]+$/, '').trim();
  const search = claim.replace(/^(?:what|when|why|who|where|which|how)\s+(?:did\s+|was\s+|is\s+)?/i, '').trim();
  const topic = search.split(/\b(?:was launched|launched|landed|returned|introduced|released|announced|confirmed|reported|won|lost|died|resigned|approved|signed|banned)\b/i)[0].trim();
  const official = officialSources(claim);
  const searches = [[search || claim, 'news'], [topic.length >= 5 ? topic : search || claim, 'web']];
  const feeds = await Promise.allSettled(searches.map((args) => discover(compiled, 'search', args)));
  if (!official.length && feeds.every((feed) => feed.status === 'rejected' || !feed.value.length)) {
    const [fallback] = await Promise.allSettled([discover(compiled, 'search', [search || claim, 'index'])]);
    feeds.push(fallback);
  }
  if (!official.length && feeds.every((feed) => feed.status === 'rejected')) {
    throw new Error('Public search is temporarily unavailable. Please try again.');
  }
  feeds.unshift({ status: 'fulfilled', value: official });
  const wanted = terms(search || claim);
  const found = new Map();
  for (const feed of feeds) {
    if (feed.status !== 'fulfilled') continue;
    for (const [title, raw] of feed.value) {
      const url = publishedUrl(raw);
      if (!url || !eligibleUrl(url,query) || !title.trim() || found.has(url)) continue;
      const parsed = new URL(url);
      const matches = [...terms(title + ' ' + url)].filter((word) => wanted.has(word)).length;
      if (!matches) continue;
      const score = matches * 3 + Math.min(2, parsed.pathname.split('/').length - 2);
      const primary = official.some(([, reference]) => reference === url);
      found.set(url, { url, title, publisher: parsed.hostname, score: primary ? score + 100 : score });
    }
  }
  const sources = [...found.values()].sort((a, b) => b.score - a.score);
  const chosen = [];
  for (const source of sources) {
    if (supportedHost.test(source.publisher) && !chosen.some((item) => publisher(item.url) === publisher(source.url))) chosen.push(source);
    if (chosen.length === 2) break;
  }
  const officialUrls = official.map(([, url]) => url);
  const urls = [...officialUrls];
  for (const {url} of chosen) {
    if (urls.length<2 && !urls.some(ref=>publisher(ref)===publisher(url))) urls.push(url);
  }
  const chain = urls.length ? [claim, urls, question] : null;
  const display = [...chosen, ...sources.filter((source) => !chosen.includes(source))].slice(0, 8);
  let verdict = 'unknown';
  let answer;
  let message = 'The search did not find enough suitable evidence. Try adding a date, place, or name.';
  if (chain && !question) return {kind:"web", question, chain};
  if (chain) {
    try {
      const preview = await simulate(compiled.address, 'verify_web', [crypto.randomUUID().replaceAll('-', ''), ...chain]);
      verdict = verdicts[preview?.verdict] ?? 'unknown';
      answer = preview?.answer;
      for (const source of display) source.cited = source.url === urls[Number(preview?.source) - 1];
      message = verdict === 'unknown' ? 'The GenLayer preview found insufficient evidence in the available sources.'
        : 'GenLayer single-node preview based on the cited publisher.';
    } catch {
      verdict = 'pending';
      message = 'The GenLayer preview is temporarily unavailable. Candidate sources are listed below.';
    }
  }
  return { kind: 'web', verdict, message, answer, question, sources: display, chain };
}

export async function fixtureData() {
  network ??= fetch('./network.json',{cache:'no-cache'}).then(response => response.json());
  return discover(await network, 'football', []);
}

async function postsLookup(compiled, query, day, offset) {
  const today = dateKey(Date.now(), offset);
  const when = Date.parse(day ?? today);
  const exact = extractQuote(query);
  if (exact === null) return {kind:'posts',verdict:'unknown',profile,source:archive,count:0,posts:[],
    message:'Use one complete quote with 8–180 visible characters and include letters or numbers.'};
  const rows = await discover(compiled, 'posts', [dateKey(when - millisPerDay), dateKey(when + 2 * millisPerDay)]);
  const posts = [];
  for (const [link, original, published, content] of rows) {
    const id = link.match(/^https:\/\/(?:www\.)?trumpstruth\.org\/statuses\/(\d+)$/)?.[1];
    const timestamp = Date.parse(published);
    if (!id || !Number.isFinite(timestamp) || !content || (day && dateKey(timestamp, offset) !== day)) continue;
    if (!day && dateKey(timestamp, offset) > today) continue;
    const position = exact ? normalize(content).indexOf(normalize(exact)) : 0;
    if (position < 0) continue;
    posts.push({
      archive: link, original, published: new Date(timestamp).toISOString(),
      excerpt: content.slice(Math.max(0, position - 20)).split(/\s+/).slice(0, 25).join(' ').slice(0, 220),
      chain: exact ? [id, dateKey(timestamp), exact] : null,
    });
  }
  posts.sort((a, b) => b.published.localeCompare(a.published));
  return {
    kind: 'posts', verdict: posts.length ? exact ? 'true' : 'posts' : 'unknown', profile, source: archive,
    message: posts.length ? exact ? 'The archive contains the quoted words.' : `Found ${posts.length} archived original posts.`
      : 'The archive did not return a matching post for this period.',
    count: posts.length, posts: posts.slice(0, 12),
  };
}

export async function lookupPublic(query, offset) {
  network ??= fetch('./network.json',{cache:'no-cache'}).then((response) => response.json());
  const compiled = await network;
  const day = explicitDay(query, offset);
  if (archiveIntent(query)) {
    try {
      return await postsLookup(compiled, query, query.match(/\d{4}-\d{2}-\d{2}[.?？]?$/)?.[0].slice(0,10), 0);
    } catch {
      return {kind:'posts',posts:[],verdict:'unknown',message:'The archive is unavailable. No post could be checked.'};
    }
  }
  const route = fixtureRoute(query);
  if (route !== 'web') {
    if (route === 'league') {
      const result = matchFixture(query, await fixtureData());
      if (result) return result;
    }
    return {kind:'football', verdict:'unknown', chain:null,
      message:'No exact supported fixture. Use Premier League: Team A vs Team B 2–1 on YYYY-MM-DD (UTC). Only completed matches can be recorded.'};
  }
  return webLookup(compiled, query, day);
}
