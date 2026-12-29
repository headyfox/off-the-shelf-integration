// The card in a real Home Assistant, connected to the demo of Off the Shelf. HA_URL and OTS_URL say where they are.
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const HA = process.env.HA_URL, OTS = process.env.OTS_URL, CLIENT = `${HA}/`;

const ask = async (url, {token, body, ...options} = {}) => {
  const r = await fetch(url, {method: body ? 'POST' : 'GET', body: body && JSON.stringify(body), headers: {'Content-Type': 'application/json', ...(token && {Authorization: `Bearer ${token}`})}, ...options}), text = await r.text();
  assert.ok(r.ok, `${url}: ${r.status} ${text}`);
  return text ? JSON.parse(text) : null;
};
const tokens = async code => ({...await (await fetch(`${HA}/auth/token`, {method: 'POST', body: new URLSearchParams({grant_type: 'authorization_code', code, client_id: CLIENT})})).json(), hassUrl: HA, clientId: CLIENT});
const signIn = async (username, password) => {
  const flow = await ask(`${HA}/auth/login_flow`, {body: {client_id: CLIENT, handler: ['homeassistant', null], redirect_uri: CLIENT}});
  return tokens((await ask(`${HA}/auth/login_flow/${flow.flow_id}`, {body: {client_id: CLIENT, username, password}})).result);
};
const socket = token => new Promise((resolve, reject) => {
  const ws = new WebSocket(`${HA.replace('http', 'ws')}/api/websocket`), waiting = new Map(); let last = 0;
  ws.onerror = reject;
  ws.onmessage = ({data}) => {
    const m = JSON.parse(data);
    if (m.type === 'auth_required') ws.send(JSON.stringify({type: 'auth', access_token: token}));
    else if (m.type === 'auth_ok') resolve(Object.assign((type, more) => new Promise((ok, no) => { const id = ++last; waiting.set(id, {ok, no}); ws.send(JSON.stringify({id, type, ...more})); }), {close: () => ws.close()}));
    else if (m.type === 'result') { const {ok, no} = waiting.get(m.id); m.success ? ok(m.result) : no(new Error(m.error.message)); }
  };
});

let browser, sam, tablet, alex, samShelf;
const shelf = async (path, session, body) => { const r = await fetch(`${OTS}/api/${path}`, {method: body ? 'POST' : 'GET', body: body && JSON.stringify(body), headers: {'Content-Type': 'application/json', 'X-Session': session || ''}}); return r.json(); };
before(async () => {
  for (const user of ['sam', 'alex']) {
    const {session} = await shelf('login', '', {user, password: 'correct'});
    await shelf('me', session, {share: true, name: user === 'sam' ? 'Sam' : 'Alex'});
    if (user === 'alex') alex = session; else sam = samShelf = session;
  }
  const {key} = await shelf('keys/new', sam, {name: 'Home Assistant', household: true});
  const {auth_code} = await ask(`${HA}/api/onboarding/users`, {body: {client_id: CLIENT, name: 'Sam', username: 'sam', password: 'a long password', language: 'en'}});
  sam = await tokens(auth_code);
  const token = sam.access_token;
  for (const step of ['core_config', 'analytics']) await ask(`${HA}/api/onboarding/${step}`, {token, body: {}});
  await ask(`${HA}/api/onboarding/integration`, {token, body: {client_id: CLIENT, redirect_uri: CLIENT}});
  const flow = await ask(`${HA}/api/config/config_entries/flow`, {token, body: {handler: 'off_the_shelf'}});
  const added = await ask(`${HA}/api/config/config_entries/flow/${flow.flow_id}`, {token, body: {url: OTS, api_key: key}});
  assert.equal(added.type, 'create_entry', JSON.stringify(added));
  const call = await socket(token);
  const {user} = await call('config/auth/create', {name: 'Tablet', group_ids: ['system-users']});
  await call('config/auth_provider/homeassistant/create', {user_id: user.id, username: 'tablet', password: 'another long password'});
  await call('lovelace/dashboards/create', {url_path: 'movie-night', title: 'Movie night', mode: 'storage', require_admin: false, show_in_sidebar: true});
  await call('lovelace/config/save', {url_path: 'movie-night', config: {views: [{title: 'Movies', type: 'sections', max_columns: 1, sections: [{type: 'grid', cards: [{type: 'custom:off-the-shelf-picker'}]}]}]}});
  console.log('Resources:', JSON.stringify(await call('lovelace/resources')));
  call.close();
  tablet = await signIn('tablet', 'another long password');
  browser = await chromium.launch({channel: 'chromium'});
});
after(() => browser?.close());

async function open(who, viewport){
  const context = await browser.newContext({viewport, locale: 'en-US'});
  await context.addInitScript(t => localStorage.setItem('hassTokens', JSON.stringify(t)), {...who, expires: Date.now() + who.expires_in * 1000});
  const page = await context.newPage();
  page.setDefaultTimeout(45000);
  await page.goto(`${HA}/movie-night/0`);
  const card = page.locator('off-the-shelf-picker');
  try { await card.locator('.main', {hasText: 'Pick a movie'}).waitFor(); }
  catch (err) { await page.screenshot({path: 'failed.png'}); console.log(await page.locator('body').innerText()); throw err; }
  return {page, card};
}
const picked = card => card.locator('ha-card.movie:not(.busy)').waitFor();

test('on your own account', async () => {
  const {page, card} = await open(sam, {width: 390, height: 844});
  assert.deepEqual(await card.locator('.who button').allInnerTexts(), ['Just me', 'Together']);
  await card.locator('.filters').waitFor();
  await card.getByLabel('Where to look').selectOption({label: 'in the library'});
  await card.locator('.main').click(); await picked(card);
  assert.match(await card.locator('.facts').innerText(), /in your library/);
  // a few of the made-up movies have no artwork
  const seen = () => card.locator('.art').evaluate(async i => { if (i.hidden) return 0; await i.decode().catch(() => {}); return i.naturalWidth; });
  for (let i = 0; i < 4 && !await seen(); i++) { await card.locator('.main').click(); await picked(card); }
  assert.ok(await seen() > 0, 'the picture comes through Home Assistant');
  await page.screenshot({path: 'phone.png'});
  const title = await card.locator('h2').innerText();
  await card.getByRole('button', {name: 'Send to Alex'}).click(); await card.getByText('Sent to Alex.').waitFor();
  const {votes: [vote]} = await shelf('votes', alex);
  assert.deepEqual([vote.state, vote.movie.title, vote.with.name], ['yours', title, 'Sam']);

  await page.reload(); await card.locator('.filters').waitFor();
  assert.equal(await card.getByLabel('Where to look').inputValue(), 'library', 'filters are remembered');
});

test('on a shared tablet', async () => {
  const {page, card} = await open(tablet, {width: 1280, height: 800});
  assert.deepEqual(await card.locator('.who button').allInnerTexts(), ['Sam', 'Alex', 'Together']);
  await card.getByRole('button', {name: 'Alex', exact: true}).click(); await card.locator('.main').click(); await picked(card);
  await card.getByRole('button', {name: 'Send to Sam'}).waitFor();
  await page.screenshot({path: 'tablet.png'});
  await card.getByRole('button', {name: 'Together'}).click(); await card.locator('.main').click(); await picked(card);
  assert.equal(await card.getByRole('button', {name: /^Send/}).count(), 0);
});

test('voting', async () => {
  const {page} = await open(sam, {width: 390, height: 844});
  const save = async cards => { const call = await socket(sam.access_token); await call('lovelace/config/save', {url_path: 'movie-night', config: {views: [{title: 'Movies', type: 'sections', max_columns: 1, sections: [{type: 'grid', cards}]}]}}); call.close(); };
  await save([{type: 'custom:off-the-shelf-vote'}, {type: 'custom:off-the-shelf-picker'}]);
  await page.reload();
  const vote = page.locator('off-the-shelf-vote');
  await vote.getByText(/Waiting for Alex to vote on|No votes going on/).waitFor();

  // Alex sends one back from the app, and Sam answers on the card
  const {movie} = await shelf('pick', alex, {filters: {where: ['library']}});
  const samId = (await shelf('status', samShelf)).me.id;
  await shelf('votes/send', alex, {to: samId, movie: movie.id, specific: true, filters: {}});
  await vote.getByText('Alex wants to watch this').waitFor({timeout: 45000});
  assert.equal(await vote.locator('h2').innerText(), movie.title);
  await page.screenshot({path: 'vote.png'});
  await vote.getByRole('button', {name: 'Yes'}).click();
  await vote.getByText('Tonight’s movie. You and Alex both said yes').waitFor();
  assert.equal((await shelf('votes', alex)).votes[0].state, 'agreed');
  await page.screenshot({path: 'tonight.png'});

  // cleared by an automation
  const call = await socket(sam.access_token), [entry] = await call('config_entries/get', {domain: 'off_the_shelf'});
  await call('call_service', {domain: 'off_the_shelf', service: 'clear', service_data: {config_entry_id: entry.entry_id}});
  call.close();
  await vote.getByText('No votes going on.').waitFor({timeout: 45000});
  const {votes: [note]} = await shelf('votes', alex);
  assert.deepEqual([note.state, note.by], ['cleared', 'Home Assistant']);
  await save([{type: 'custom:off-the-shelf-picker'}]);
});

test('searching and requesting', async () => {
  const {page, card} = await open(sam, {width: 390, height: 844});
  await card.getByRole('button', {name: 'Just me'}).click();
  await card.getByRole('button', {name: 'Search'}).click();
  // in the demo, movies from 5001 are only online, and Seerr has none of them yet
  const {movies} = await shelf('search?q=' + encodeURIComponent('Electric Engine'), samShelf);
  const wanted = movies.find(m => m.services?.length === 0);
  assert.ok(wanted, 'the demo has one nobody has');
  await card.getByLabel('Find a movie').fill(wanted.title);
  await card.locator('.results button', {hasText: wanted.title}).first().click();
  await card.locator('h2', {hasText: wanted.title}).waitFor();
  assert.match(await card.locator('.facts').innerText(), /not in your library/);
  // the demo's Seerr has no ratings for one movie in every four
  if (+wanted.tmdb % 4) await card.locator('p.ratings', {hasText: /IMDb \d\.\d/}).waitFor();
  await card.getByRole('button', {name: 'Request', exact: true}).click();
  await card.getByRole('button', {name: /Waiting for approval|Requested/}).waitFor();
  await page.screenshot({path: 'search.png'});
});

test('three at a time, in one language', async () => {
  const {page, card} = await open(sam, {width: 390, height: 844});
  await card.getByRole('button', {name: 'Just me'}).click();
  await card.getByLabel('Original language').selectOption({label: 'English'});
  await card.getByLabel('How many at a time').selectOption({label: 'three movies'});
  await card.getByRole('button', {name: /^Pick/}).click();
  const names = card.locator('.three .open > span > strong'), idle = card.locator('ha-card:not(.busy)');
  await names.nth(2).waitFor(); await idle.waitFor();
  const before = await names.allInnerTexts(); assert.equal(before.length, 3);
  await page.screenshot({path: 'three.png'});
  await card.getByRole('button', {name: `Swap ${before[1]} for another movie`}).click();
  await names.nth(1).filter({hasNotText: before[1]}).waitFor(); await idle.waitFor();
  const now = await names.allInnerTexts(); assert.deepEqual([now[0], now[2]], [before[0], before[2]]);
  await card.locator('.three .open').first().click();
  await card.locator('h2', {hasText: now[0]}).waitFor(); await page.screenshot({path: 'closer.png'});
  await card.getByRole('button', {name: 'All three'}).click();
  await card.getByRole('button', {name: 'Send all three to Alex'}).click(); await card.getByText('Sent to Alex.').waitFor();
  const {votes} = await shelf('votes', alex), sent = votes.find(v => v.options?.length === 3);
  assert.deepEqual(sent.options.map(m => m.title), now);
  await page.reload(); await card.locator('.filters').waitFor();
  assert.deepEqual([await card.getByLabel('How many at a time').inputValue(), await card.getByLabel('Original language').inputValue()], ['3', 'en'], 'remembered');
  await shelf('votes/answer', alex, {id: sent.id, movie: null, yes: false});
});

test('group polls', async () => {
  const {page} = await open(tablet, {width: 820, height: 900});
  const call = await socket(sam.access_token);
  await call('lovelace/config/save', {url_path: 'movie-night', config: {views: [{title: 'Movies', type: 'sections', max_columns: 1, sections: [{type: 'grid', cards: [{type: 'custom:off-the-shelf-vote'}]}]}]}});
  call.close();
  const {session: kim} = await shelf('login', '', {user: 'kim', password: 'correct'});
  await shelf('me', kim, {share: true, name: 'Kim'});
  const status = await shelf('status', samShelf), ids = status.people.filter(p => p.id !== status.me.id).map(p => p.id);
  const {movie} = await shelf('pick', samShelf, {filters: {where: ['library']}});
  const started = await shelf('polls/start', samShelf, {to: ids, movie: movie.id, minutes: 15, filters: {}});
  assert.equal(started.polls?.[0]?.state, 'open', JSON.stringify(started).slice(0, 300));
  await page.reload();
  const vote = page.locator('off-the-shelf-vote');
  await vote.getByText(/Poll from Sam/).waitFor({timeout: 45000});
  assert.equal(await vote.locator('h2').innerText(), movie.title);
  await page.screenshot({path: 'poll.png'});
  await vote.getByRole('button', {name: 'I’m in'}).click();
  await vote.getByText('Tonight’s movie. Most of you said yes').waitFor();
  await vote.getByRole('button', {name: 'Clear'}).click();
  assert.deepEqual((await shelf('votes', kim)).polls, []);

  // with three to choose from, tonight's movie is the one that won
  const {movies} = await shelf('pick', samShelf, {count: 3, filters: {where: ['library']}});
  const {polls: [poll]} = await shelf('polls/start', samShelf, {to: ids, movies: movies.map(m => m.id), minutes: 15, filters: {}});
  for (const session of [samShelf, alex, kim]) await shelf('polls/answer', session, {id: poll.id, picks: [movies[1].id]});
  await vote.getByText('Tonight’s movie. Most of you said yes').waitFor({timeout: 45000});
  assert.equal(await vote.locator('h2').innerText(), movies[1].title);
  await vote.getByRole('button', {name: 'Clear'}).click();
});
