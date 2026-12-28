import {extractQuote} from './quote.mjs';
import { createClient, isSuccessful } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';
import { assertStudioSigner, isStudioChain, switchToStudio, walletAddress } from './wallet.mjs';
import { proposition } from './fixture.mjs';
import { warning, restore, unsupported } from './checks.mjs';
import { lookupPublic, fixtureData, preview } from './public-lookup.mjs';

const client = createClient({ chain: studionet });
const explorer = 'https://explorer-studio.genlayer.com/transactions/';
const byId = (id) => document.getElementById(id);
const txPattern = /^0x[0-9a-f]{64}$/i;
const casePattern = /^0x[0-9a-f]{40}-[0-9a-f]{32}$/;
const records = 'sourcecheck:pending-v2';
const labels = {
  true: ['True', 'supported'], false: ['False', 'contradicted'],
  unknown: ['Uncertain', 'insufficient'], pending: ['Verification pending', 'insufficient'],
  result: ['Official result', 'supported'], posts: ['Public posts', 'supported'], answer: ['Source summary', 'supported'],
};
const protocolVerdict = { SUPPORTED: 'true', CONTRADICTED: 'false', INSUFFICIENT: 'unknown', ANSWER: 'answer' };
let contract;
const historical = ['0xaeD4987c2b80C952CF4759327DaBcE788d0AAa03','0x5cEc10D0E361a25bA49409Fb52A4bE9D101FBaf6','0xaAA75ADC69950a59b87CC1071028C64E6e78425E'];
let address;
let connecting = false;
let searching = false;
let tracking = false;
let request;
let activeClaim;
let pending;

function node(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function sourceLink(label, href) {
  const element = node('a', label);
  try {
    const url = new URL(href);
    if (url.protocol === 'https:') {
      element.href = url.href;
      element.target = '_blank';
      element.rel = 'noopener noreferrer';
    }
  } catch {
    // A malformed source is rendered as plain text.
  }
  return element;
}

function status(target, message, error = false, hash, stage) {
  const element = byId(target);
  element.classList.remove('unsupported');
  element.replaceChildren();
  if (stage) {
    const style = stage === 'Finalized' ? 'supported' : 'insufficient';
    element.append(node('span', stage, `pill ${style}`), ' ');
  }
  element.append(message);
  if (txPattern.test(hash ?? '')) element.append(' ', sourceLink('View transaction', explorer + hash));
  element.hidden = !message;
  element.classList.toggle('error', error);
}

function verdict(key) {
  const [label, style] = labels[key] ?? labels.unknown;
  return node('span', label, `pill ${style}`);
}

function dateText(value) {
  return new Date(value).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' });
}

let loadingRecord = false;
function refreshActions() {
  byId('claim').readOnly = loadingRecord || searching || tracking || Boolean(pending);
  const wallet = byId('wallet');
  wallet.textContent = address ? 'Disconnect' : 'Connect wallet';
  if (address) {
    const account = document.createElement('small');
    account.textContent = `${address.slice(0, 6)}…${address.slice(-4)}`;
    wallet.prepend(account);
  }
  wallet.title = address ? `Disconnect ${address} from Sourcecheck` : '';
  wallet.disabled = connecting || (tracking && !pending);
  byId('verify').disabled = loadingRecord || !contract || Boolean(pending) || connecting || tracking || searching;
  byId('resume').hidden = !pending || tracking;
}

const wallets = new Map();
let activeProvider;
let renderOptions;
window.addEventListener('eip6963:announceProvider', ({ detail }) => {
  const { provider, info } = detail ?? {};
  if (typeof provider?.request !== 'function' || typeof info?.name !== 'string') return;
  wallets.set(provider, info.name.slice(0, 60));
  renderOptions?.();
});

function chooseWallet() {
  const dialog = document.createElement('dialog');
  dialog.className = 'wallet-picker';
  dialog.innerHTML = '<h2 id="picker-title">Choose a wallet</h2><p>Browser wallets · StudioNet</p><div></div><button class="button outline">Cancel</button>';
  dialog.setAttribute('aria-labelledby', 'picker-title');
  document.body.append(dialog);
  return new Promise((resolve, reject) => {
    let choice;
    dialog.querySelector('button').onclick = () => dialog.close();
    dialog.onclose = () => {
      renderOptions = undefined;
      dialog.remove();
      if (choice) resolve(choice);
      else reject(new Error('Wallet selection canceled.'));
    };
    renderOptions = () => {
      const list = dialog.querySelector('div');
      const options = new Map(wallets);
      const legacy = window.ethereum;
      const extras = Array.isArray(legacy?.providers) && legacy.providers.length
        ? legacy.providers : options.size ? [] : [legacy];
      for (const item of extras) {
        if (!item?.request || options.has(item)) continue;
        const name = item.isRabby ? 'Rabby' : item.isCoinbaseWallet ? 'Coinbase Wallet' :
          item.isOkxWallet ? 'OKX Wallet' : item.isMetaMask ? 'MetaMask' : 'Browser wallet';
        options.set(item, name);
      }
      list.replaceChildren();
      if (!options.size) list.textContent = 'No wallet detected. Install or enable a browser wallet and reload.';
      for (const [provider, name] of options) {
        const button = document.createElement('button');
        button.className = 'button outline';
        button.textContent = name;
        button.onclick = () => { choice = provider; dialog.close(); };
        list.append(button);
      }
    };
    window.dispatchEvent(new Event('eip6963:requestProvider'));
    renderOptions();
    dialog.showModal();
  });
}

function detachWallet() {
  activeProvider?.removeListener?.('accountsChanged', accountChanged);
  activeProvider?.removeListener?.('disconnect', disconnected);
  activeProvider = address = undefined;
  refreshActions();
}

function disconnected() {
  detachWallet();
  status('status', 'Wallet disconnected from Sourcecheck.');
}

function accountChanged(accounts) {
  address = walletAddress(accounts);
  if (!address) return disconnected();
  refreshActions();
}

async function walletProvider() {
  connecting = true;
  refreshActions();
  try {
    const provider = await chooseWallet();
    const selected = walletAddress(await provider.request({ method: 'eth_requestAccounts' }));
    if (!selected) throw new Error('Select an account in your wallet.');
    await switchToStudio(provider);
    await assertStudioSigner(provider, selected);
    activeProvider = provider;
    provider.on?.('accountsChanged', accountChanged);
    provider.on?.('disconnect', disconnected);
    address = selected;
    return provider;
  } finally {
    connecting = false;
    refreshActions();
  }
}

function errorText(error) {
  return Number(error?.code) === 4001 ? 'You declined the wallet request.' : (error?.shortMessage ?? error?.message ?? 'The request failed. Please try again.');
}

function savePending(value) {
  pending = value;
  try {
    if (value) sessionStorage.setItem(records, JSON.stringify(value));
    else sessionStorage.removeItem(records);
  } catch {
    // The current page can still track the transaction.
  }
}

function syncResultCard() {
  byId('result-card').hidden = byId('result').hidden && byId('chain').hidden;
}

function setAction(method, args, query) {
  activeClaim = args ? { method, args, query } : undefined;
  byId('chain').hidden = !activeClaim && !pending;
  syncResultCard();
  refreshActions();
}

function renderLookup(result, query) {
  const view = byId('result');
  view.hidden = false;
  const header = node('div', '', 'result-header');
  const body = node('div', '', 'result-body');
  header.append(verdict(result.verdict), node('h2', query));
  view.replaceChildren(header, body);
  const note = result.message && node('p', result.message, 'muted');
  if (result.kind === 'football') {
    if (result.home) {
      const score = result.homeScore === null ? 'vs.' : `${result.homeScore}∶${result.awayScore}`;
      const title = result.homeScore === null ? 'Fixture' : 'Official result';
      body.append(node('h3', `${title} · ${result.home} ${score} ${result.away}`));
      body.append(node('p', `Premier League matchweek ${result.round} · ${dateText(result.kickoff)} (local time)`, 'meta'));
      const links = node('div', '', 'links');
      links.append(sourceLink('Official Premier League data ↗', result.source));
      body.append(links);
    }
    if (note) body.append(note);
    setAction('verify_score', result.chain, query);
  }
  if (result.kind === 'posts') {
    if (note) body.append(note);
    if (result.profile) {
      const links = node('div', '', 'links');
      links.append(sourceLink('Truth Social profile', result.profile), sourceLink('Post archive', result.source));
      body.append(links);
    }
    for (const post of result.posts) {
      const entry = node('article', '', 'post');
      const time = node('time', new Date(post.published).toUTCString(), 'meta');
      time.dateTime = post.published;
      entry.append(time, node('p', post.excerpt));
      const links = node('div', '', 'links');
      if (post.original) links.append(sourceLink('Original post', post.original));
      links.append(sourceLink('Archived copy', post.archive));
      entry.append(links);
      body.append(entry);
    }
    if (result.count > result.posts.length) body.append(node('p', 'Showing the 12 most recent posts. More are available in the archive.', 'meta'));
    setAction('verify_quote', result.posts.find((post) => post.chain)?.chain, query);
  }
  if (result.kind === 'web') {
    const cited = result.sources.find((source) => source.cited);
    if (result.answer) body.append(node('p', result.answer, 'lead'));
    if (cited) {
      const primary = node('div', '', 'cited-source');
      primary.append(node('h3', 'Cited source'));
      const link = sourceLink(cited.title, cited.url);
      link.classList.add('source-title');
      primary.append(link, node('p', cited.publisher, 'meta'));
      body.append(primary);
    }
    if (note) body.append(note);
    if (result.sources.length) {
      const list = node('ul', '', 'sources');
      for (const candidate of result.sources.filter((source) => !source.cited)) {
        const item = node('li', '');
        const link = sourceLink(candidate.title, candidate.url);
        link.classList.add('source-title');
        item.append(link, node('span', candidate.publisher, 'meta'));
        list.append(item);
      }
      if (list.childElementCount) {
        const details = node('details', '', 'source-list');
        details.open = !cited;
        details.append(node('summary', cited ? 'Other search results' : 'Search results'), list);
        body.append(details);
      }
    }
    setAction('verify_web', result.question ? null : result.chain, query);
  }
  syncResultCard();
}

async function search(event) {
  event.preventDefault();
  const query = byId('claim').value.trim();
  if (loadingRecord || pending || searching || tracking) return;
  if (query.length < 3 || !/[\p{L}\p{N}]/u.test(query)) {
    status('status','Enter a claim with at least three characters. No transaction sent.',true);return;
  }
  if (new URLSearchParams(location.search).has('case')) history.replaceState(null,'',location.pathname);
  if (searching || tracking || pending || connecting || !contract) return;
  searching = true;
  byId('claim').readOnly = true;
  request?.abort();
  const current = new AbortController();
  request = current;
  byId('result').hidden = true;
  if (!pending && !tracking) {
    byId('recorded').hidden = true;
    status('transaction-status', '');
  }
  setAction(null, null);
  status('status', 'Checking wallet connection…');
  byId('verify').disabled = true;
  try {
    const early = warning(query);
    if (early) { status('status', early+' No transaction sent.',true); return; }
    const notice = unsupported(query);
    if (notice) {
      const panel = byId('status');
      const [title, ...details] = notice.split('. ');
      status('status', title);
      panel.classList.add('unsupported');
      const icon = node('span', 'i', 'notice-icon');
      icon.setAttribute('aria-hidden', 'true');
      const copy = node('span', '', 'notice-copy');
      copy.append(node('strong', title), node('span', details.join('. ')));
      panel.replaceChildren(icon, copy, node('span', 'No transaction sent', 'notice-badge'));
      return;
    }

    if (!address) await walletProvider();
    const owner = address;
    const provider = activeProvider;
    const checkSession = () => {
      if (!owner || owner !== address || provider !== activeProvider) {
        throw new Error('Wallet changed. Please check the claim again.');
      }
    };
    await switchToStudio(provider);
    await assertStudioSigner(provider, owner);
    checkSession();
    status('status', 'Finding public sources and checking the evidence…');
    const result = await lookupPublic(query, -new Date().getTimezoneOffset());
    if (request !== current) return;
    checkSession();
    status('status', '');
    const args = result.kind === 'posts' ? result.posts.find(post => post.chain)?.chain : result.chain;
    if (args && !result.question) {
      const method = {web:'verify_web', football:'verify_score', posts:'verify_quote'}[result.kind];
      status('status', 'Checking evidence before requesting a wallet signature…');
      const review = await preview(contract, method, args);
      checkSession();
      status('status', '');
      if (!review.ok) {
        renderLookup({kind:'web',verdict:'unknown',sources:[],message:review.message}, query);
        status('status', 'No transaction sent. No StudioNet fee charged.');
      }
      if (review.checks.length) {
        const panel = byId('result');
        panel.hidden = false;
        const details = node('details','','result-body');
        details.open = !review.ok;
        details.append(node('summary', 'Source preview · ' + review.checks.length + ' checked before signing'));
        for (const check of review.checks) {
          const row = node('p','','meta');
          row.append(sourceLink(new URL(check.url).hostname,check.url), ' · ' + check.label);
          details.append(row);
        }
        if (review.ok) panel.replaceChildren(details);
        else panel.append(details);
      }
      if (!review.ok) return;
      setAction(method, args, query);
      await record();
    } else {
      renderLookup(result, query);
      status('status', 'No transaction sent. No StudioNet fee charged.');
    }
  } catch (error) {
    if (!current.signal.aborted) status('status', 'Search failed. ' + errorText(error), true);
  } finally {
    byId('claim').readOnly = false;
    searching = false;
    refreshActions();
  }
}

async function readRecorded(id, pinned) {
  const allowed = [contract,...historical];
  const target = pinned == null ? contract : allowed.find(a=>a.toLowerCase()===pinned.toLowerCase());
  if (!target) throw Error('Unknown Sourcecheck contract. Check the shared link.');
  let origin = target;
  let value = await client.readContract({ address: target, functionName: 'get_case', args: [id] });
  for (const address of pinned ? [] : historical) {
    if (value instanceof Map ? value.size : Object.keys(value ?? {}).length) break;
    origin = address;
    value = await client.readContract({address,functionName:'get_case',args:[id]});
  }
  const result = value instanceof Map ? Object.fromEntries(value) : value;
  if (!Object.hasOwn(protocolVerdict, result?.verdict ?? '')) throw new Error('This onchain result is unavailable right now.');
  const container = byId('recorded');
  container.hidden = false;
  const legacy = origin !== contract;
  const invalid = legacy && result.kind === 'quote' && !extractQuote('"'+(result.query || '')+'"');
  container.replaceChildren(verdict(protocolVerdict[invalid ? 'INSUFFICIENT' : result.verdict]));
  if (legacy) container.append(node('p',invalid ? 'Legacy record: invalid quote. Do not rely on the original verdict.' : 'Legacy record · Earlier contract · '+origin,'meta'));
  if (invalid) return;
  container.append(sourceLink('View '+(legacy?'legacy ':'')+'contract ↗', explorer.replace('transactions/','address/')+origin));
  const verified = node('p', 'Verified claim: ' + proposition(result));
  container.append(verified);
  if (result.checked_at) container.append(node('p','Checked '+new Date(Number(result.checked_at)*1000).toUTCString(),'meta'));
  if (result.passage) container.append(node('blockquote',result.passage));
  if (result.verdict === 'ANSWER' && result.answer) container.append(node('p',result.answer));
  if (result.kind === 'football' && !result.kickoff) verified.textContent = 'Legacy record: opponent and kickoff were not stored. Do not use this result as confirmation of a specific fixture.';
  if (result.kind === 'football' && result.kickoff && !result.names) {
    fixtureData().then(data => { verified.textContent = 'Verified claim: ' + proposition(result, data); }).catch(() => {});
  }
  if (result.verdict === 'INSUFFICIENT') {
    if (result.kind !== 'football' || result.kickoff) verified.textContent = 'Submitted claim: ' + proposition(result);
    const reasons = {conflict:'The sources disagree.',invalid_citation:'The evidence reference could not be verified.',kickoff_changed:'The official kickoff no longer matches the submitted time.',teams_changed:'The teams no longer match.',fixture_unmatched:'No unique match for the submitted fixture.',unfinished:'No final score is available.',feed_unavailable:'The official feed was unavailable.'};
    container.append(node('p', reasons[result.reason] || 'The available sources could not settle this claim.'));
  }
  if (result.kind === 'quote' && result.day) container.append(node('p',result.day+' UTC · @realDonaldTrump · Post '+result.post_id));
  if (result.kind === 'quote') container.append(node('p', 'Checks the quoted text in the linked archived post only.'));
  if (result.kind === 'web' && ['SUPPORTED','CONTRADICTED'].includes(result.verdict)) {
    container.append(node('p', result.verdict === 'SUPPORTED' ? 'The cited page supports this claim.' : 'The cited page contradicts this claim.', 'muted'));
  }
  if (result.kind === 'football' && result.home_score !== undefined) {
    container.append(node('p', `Final score: Home ${result.home_score} – ${result.away_score} Away`));
  }
  (result.sources ?? []).forEach((url, index) => {
    if (index) container.append(' · ');
    container.append(sourceLink((index + 1 === Number(result.source) ? 'Cited source · ' : 'Source · ') + new URL(url).hostname, url));
  });
  const page = new URL(location.href);
  page.search = new URLSearchParams({ case: id, contract: origin });
  history.replaceState(null,'',page.href);
  const share = node('a', 'Shareable record');
  share.href = page.href;
  container.append(' · ', share);

}

async function track({ hash, id, query, contract: target }) {
  byId('recorded').hidden=true;
  const output = 'transaction-status';
  const label = query || 'the submitted proposition';
  status(output, `Submitted for review: ${label}`, false, hash, 'Verification pending');
  try {
    const decided = await client.waitForTransactionReceipt({ hash, waitUntil: 'decided', interval: 3200, retries: 44 });
    if (!isSuccessful(decided)) {
      savePending(undefined);
      status(output, `Verification failed (${decided.lifecycle?.outcome ?? decided.statusName} / ${decided.txExecutionResultName}).`, true, hash);
      return;
    }
    status(output, `Validators accepted ${label}.`, false, hash, 'Awaiting finality');

    const final = await client.waitForTransactionReceipt({ hash, waitUntil: 'finalized', interval: 4000, retries: 50 });
    if (final.lifecycle?.state !== 'finalized') throw new Error('Still pending');
    if (isSuccessful(final) && final.lifecycle.outcome==='accepted' && final.txExecutionResultName==='FINISHED_WITH_RETURN') {
      try { await readRecorded(id,target); }
      catch { savePending({hash,id,query,contract:target}); status(output, 'Finalized. Check again to load the verdict.', true, hash); return; }
      savePending(undefined);
      status(output, ' ', false, hash, 'Finalized');
    } else {
      byId('recorded').hidden = true;
      savePending(undefined);
      status(output, `Final transaction outcome (${final.lifecycle?.outcome} / ${final.txExecutionResultName}).`, true, hash);
    }
  } catch {
    status(output, 'Transaction submitted. Check its status again shortly.', true, hash);
  }
}

async function record() {
  if (!activeClaim || !contract || tracking || pending) return;
  tracking = true;
  const action = activeClaim;
  activeClaim = undefined;
  byId('recorded').hidden = true;
  refreshActions();
  try {
    status('transaction-status', 'Connect a wallet to verify this public claim on StudioNet.');
    const provider = activeProvider;
    const signer = address;
    if (!isStudioChain(await provider.request({ method: 'eth_chainId' }))) await switchToStudio(provider);
    await assertStudioSigner(provider, signer);
    const writer = createClient({ chain: studionet, account: signer, provider });
    const nonce = crypto.randomUUID().replaceAll('-', '');
    const id = signer.toLowerCase() + '-' + nonce;
    const call = { address: contract, functionName: action.method, args: [nonce, ...action.args] };
    status('transaction-status', 'Estimating StudioNet fees…');
    const { distribution, feeValue, messageAllocations } = await writer.estimateTransactionFeesForWrite(call);
    await assertStudioSigner(provider, signer);
    if (provider !== activeProvider || signer !== address) throw new Error('Wallet changed. Please retry.');
    status('transaction-status', 'Confirm the StudioNet network fee in your wallet. No platform fee.');
    const hash = await writer.writeContract({ ...call, fees: { distribution, feeValue, messageAllocations } });
    savePending({ id, hash, contract, query: action.query });
    byId('chain').hidden = false;
    syncResultCard();
    await track(pending);
  } catch (error) {
    status('transaction-status', errorText(error), true);
  } finally {
    tracking = false;
    refreshActions();
  }
}

async function initialize() {
  const response = await fetch('./network.json', { cache: 'no-cache' });
  if (!response.ok) throw Error('Network configuration unavailable. Reload to retry.');
  const config = await response.json();
  if (!/^0x[0-9a-fA-F]{40}$/.test(config.address)) throw Error('Invalid network configuration. Reload to retry.');
  contract = config.address;
  let saved;
  try { saved = [contract,...historical].map(a=>restore(sessionStorage,records,a)).find(Boolean); } catch { /* Restricted browser storage. */ }
  if (saved && txPattern.test(saved.hash) && casePattern.test(saved.id)) {
    pending = saved;
    byId('chain').hidden = false;
    syncResultCard();
    status('transaction-status', 'A submitted transaction is available to check.', false, pending.hash);
  }
  const id = new URLSearchParams(location.search).get('case');
  if (id !== null && !casePattern.test(id)) status('status','Invalid record link. Check the case ID.',true);
  if (casePattern.test(id ?? '')) {
    loadingRecord=true;refreshActions();
    byId('chain').hidden = false;
    syncResultCard();
    try { await readRecorded(id,new URLSearchParams(location.search).get('contract')); }
    catch (error) { status('status',errorText(error),true); if(!pending) setAction(null,null); }
    finally { loadingRecord=false; }
  }
  refreshActions();
}

function clearNotice() {
  if (loadingRecord || tracking || searching || pending || !contract) return;
  if (location.search.includes('case=')) history.replaceState(null,'',location.pathname);
  byId('result').hidden = byId('recorded').hidden = true;
  setAction(null,null);
  status('status','');status('transaction-status','');
}
byId('claim').addEventListener('input', clearNotice);
byId('verify-form').addEventListener('submit', search);
byId('wallet').addEventListener('click', async () => {
  if (address) {
    disconnected();
    return;
  }
  try {
    await walletProvider();
    status('status', 'Wallet connected to StudioNet.');
  } catch (error) {
    status('status', errorText(error), true);
  }
});

byId('resume').addEventListener('click', async () => {
  if (!pending || tracking) return;
  tracking = true;
  refreshActions();
  await track(pending);
  tracking = false;
  refreshActions();
});
document.querySelectorAll('[data-query]').forEach((button) => {
  button.addEventListener('click', () => {
    if (loadingRecord || searching || tracking || pending) return;
    clearNotice();
    byId('claim').value = button.dataset.query;
    byId('claim').focus();
  });
});

refreshActions();
initialize().catch(() => status('status','Could not load StudioNet configuration. Reload to retry.',true));
