// Off the Shelf: the dashboard cards. Home Assistant passes everything on, so no key ever gets here.

// What's on screen, kept while the page is open, because Home Assistant makes a new card each time a dashboard is opened
const shown = new Map();
const SAVED = 'off-the-shelf-card';
const saved = {
  get(){ try { return JSON.parse(localStorage.getItem(SAVED)) || {}; } catch { return {}; } },
  set(value){ try { localStorage.setItem(SAVED, JSON.stringify(value)); } catch {} },
};

const el = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
const and = list => list.length > 1 ? `${list.slice(0, -1).join(', ')} and ${list.at(-1)}` : list.join('');
const time = minutes => minutes >= 60 ? `${Math.floor(minutes / 60)}h${minutes % 60 ? ` ${minutes % 60}m` : ''}` : `${minutes}m`;
const safe = link => /^https?:\/\//i.test(link || '') ? link : '';
const TOGETHER = 'together', all = to => to === 'everyone';
// A movie nobody can watch yet. The app's own Seerr connection decides whether it can be asked for.
const unowned = m => !!m?.tmdb && Array.isArray(m.services) && !m.services.length;
const requestText = r => r.state === 'asking' ? 'Requesting…' : r.state === 'available' ? 'Already in Seerr' : r.state === 'requested' ? (r.waiting ? 'Waiting for approval' : 'Requested') : 'Request';

// The ratings from IMDb and Rotten Tomatoes, which the app gets through Seerr. Each movie is looked up once while the page is open.
const ratings = new Map();
async function showRatings(line, m, ask){
  const id = m?.tmdb ? String(m.tmdb) : '';
  if (line.dataset.tmdb === id) return;
  line.dataset.tmdb = id; line.replaceChildren(); line.hidden = true;
  if (!id) return;
  if (!ratings.has(id)) ratings.set(id, ask('ratings', id).catch(() => { ratings.delete(id); return {}; }));
  const {imdb, rt} = await ratings.get(id);
  if (line.dataset.tmdb !== id) return;
  line.replaceChildren(...[imdb != null && ['IMDb', imdb.toFixed(1)], rt != null && ['Rotten Tomatoes', `${rt}%`]].filter(Boolean).map(([site, score]) => el('span', {}, `${site} `, el('strong', {textContent: score}))));
  line.hidden = !line.children.length;
}

const STYLE = `
  :host{display:block;height:100%;color:var(--primary-text-color)}
  ha-card{position:relative;display:flex;flex-direction:column;justify-content:flex-end;height:100%;min-height:300px;box-sizing:border-box;overflow:hidden;container-type:inline-size;isolation:isolate}
  [hidden]{display:none!important}
  .art{position:absolute;inset:0;z-index:-2;width:100%;height:100%;object-fit:cover;object-position:50% 20%}
  .shade{position:absolute;inset:0;z-index:-1;background:linear-gradient(#0004,#0009 40%,#000d 75%)}
  .movie{--primary-text-color:#fff;color:#fff;background:#14161b}
  .inside{display:flex;flex-direction:column;align-items:flex-start;gap:12px;padding:16px;min-width:0}
  .who{position:absolute;inset:12px 12px auto;display:flex;flex-wrap:wrap;gap:6px}
  .space{height:56px}
  .movie .space{height:clamp(96px,34cqw,220px)}
  h2{margin:0;font-size:clamp(26px,8cqw,48px);line-height:1.04;font-weight:800;letter-spacing:-.03em;text-wrap:balance;overflow-wrap:anywhere;outline:none}
  p{margin:0;line-height:1.45;max-width:64ch}
  .facts{font-weight:600}
  .ratings{display:flex;flex-wrap:wrap;gap:0 16px}
  .ratings span{white-space:nowrap}
  .three .ratings{margin-top:4px;font-size:14px;font-weight:400;line-height:1.35}
  .three .ratings strong{display:inline}
  .overview{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
  .overview.all{-webkit-line-clamp:none}
  .row{display:flex;flex-wrap:wrap;gap:8px}
  button,a.button{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;min-height:44px;padding:0 16px;border:2px solid currentColor;border-radius:8px;background:none;color:var(--primary-text-color);font:inherit;font-weight:600;text-decoration:none;cursor:pointer}
  button.main{border-color:var(--primary-color);background:var(--primary-color);color:var(--text-primary-color,#fff)}
  .movie button.main{border-color:#fff;background:#fff;color:#111}
  .who button{min-height:40px;padding:0 12px;border:0;background:var(--secondary-background-color)}
  .movie .who button{background:#000c}
  .who button[aria-pressed=true]{background:var(--primary-text-color);color:var(--card-background-color,#fff)}
  .movie .who button[aria-pressed=true]{background:#fff;color:#111}
  button:disabled{opacity:.55;cursor:default}
  :focus-visible{outline:3px solid var(--primary-color);outline-offset:2px}
  .filters{line-height:2.3;max-width:none}
  select{max-width:100%;min-height:36px;padding:0 2px;border:0;border-bottom:2px solid currentColor;border-radius:0;background:none;color:inherit;font:inherit;font-weight:700;appearance:none;-webkit-appearance:none;field-sizing:content;cursor:pointer}
  option{background:var(--card-background-color,#fff);color:var(--primary-text-color)}
  .movie option{background:#14161b;color:#fff}
  .says:empty{display:none}
  .credit{font-size:12px;opacity:.75}
  .busy .three,.busy .art,.busy h2,.busy .facts,.busy .ratings,.busy .overview{opacity:.45}
  .search{display:flex;flex-direction:column;gap:10px;width:100%}
  .search .row{flex-wrap:nowrap}
  .search input{flex:1;min-width:0;min-height:44px;box-sizing:border-box;padding:0 12px;border:2px solid currentColor;border-radius:8px;background:var(--card-background-color,#fff);color:var(--primary-text-color);font:inherit}
  .movie .search input{background:#000c;color:#fff}
  .results{display:flex;flex-direction:column;gap:4px;max-height:360px;overflow:auto;margin:0;padding:0;list-style:none}
  .results button{justify-content:flex-start;gap:12px;width:100%;min-height:64px;padding:6px;border:0;text-align:left;font-weight:400}
  .results button:hover{background:var(--secondary-background-color)}
  .movie .results button:hover{background:#fff2}
  .results img,.results .blank{flex:none;width:36px;height:54px;object-fit:cover;border-radius:4px;background:var(--secondary-background-color)}
  .results strong{display:block;font-weight:600}
  .results small{opacity:.75}
  .three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;width:100%;margin:0;padding:0;list-style:none}
  .three li{display:flex;flex-direction:column;gap:8px;min-width:0}
  .three .open{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:8px;flex:1;min-height:0;padding:0;border:0;color:inherit;text-align:left;line-height:1.3}
  .three img,.three .blank{width:100%;aspect-ratio:2/3;object-fit:cover;border-radius:6px;background:var(--secondary-background-color)}
  .three .open:hover img{filter:brightness(1.12)}
  .three strong{display:block;overflow-wrap:anywhere}
  .three small{display:block;margin-top:2px;font-size:14px;font-weight:400;opacity:.8}
  .three .swap{align-self:flex-start;min-height:40px;padding:0 12px;border-width:1px}
  @container(max-width:460px){
    .three{grid-template-columns:minmax(0,1fr);gap:12px}
    .three li{flex-direction:row;align-items:center}
    .three .open{flex-direction:row;align-items:center;gap:12px}
    .three img,.three .blank{flex:none;width:72px}
    .three .swap{align-self:center}
  }
  @media(prefers-reduced-motion:no-preference){.art,h2,.facts,.overview{transition:opacity .2s}}
`;

class OffTheShelfPicker extends HTMLElement {
  #hass; #config = {}; #parts; #people = []; #me = null; #run = 0; #state; #options = null; #asked = 0; #tried = 0; #typing; #looked = 0; #extras = 0;

  static getStubConfig(){ return {}; }
  static getConfigForm(){
    const labels = {filters: 'Show the filters', overview: 'Show what it’s about'};
    return {schema: Object.keys(labels).map(name => ({name, default: true, selector: {boolean: {}}})), computeLabel: ({name}) => labels[name]};
  }
  setConfig(config){ this.#config = config || {}; this.#draw(); }
  getCardSize(){ return 7; }
  getGridOptions(){ return {columns: 12, min_columns: 6, rows: 'auto'}; }

  set hass(hass){
    const first = !this.#hass, back = this.#hass && !this.#hass.connected && hass.connected;
    this.#hass = hass;
    // Off the Shelf can take longer to start than Home Assistant does, so keep looking until it's there
    if (first || back || (this.#state?.trouble && Date.now() - this.#tried > 10000)) this.#start();
  }
  connectedCallback(){ this.#draw(); }

  // What's chosen and on screen belongs to whoever is signed in to Home Assistant
  get #key(){ return this.#hass?.user?.id || ''; }
  #ask(type, more = {}){ return this.#hass.callWS({type: `off_the_shelf/${type}`, ...more}); }

  #build(){
    const p = this.#parts = {
      art: el('img', {className: 'art', alt: '', hidden: true}), shade: el('div', {className: 'shade', hidden: true}),
      who: el('div', {className: 'who', role: 'group', ariaLabel: 'Who’s picking'}), space: el('div', {className: 'space'}),
      title: el('h2', {tabIndex: -1}), facts: el('p', {className: 'facts'}), ratings: el('p', {className: 'ratings', hidden: true}), overview: el('p', {className: 'overview'}),
      credits: el('p', {hidden: true}), three: el('ul', {className: 'three', hidden: true}),
      says: el('p', {className: 'says', role: 'status'}),
      back: el('button', {type: 'button', textContent: 'All three', hidden: true, onclick: () => this.#back()}),
      swap: el('button', {type: 'button', textContent: 'Swap this one', hidden: true, onclick: () => this.#swap(this.#state.movie)}),
      pick: el('button', {type: 'button', className: 'main', onclick: () => this.#pick()}),
      open: el('a', {className: 'button', target: '_blank', rel: 'noopener noreferrer'}), send: el('span', {className: 'row'}),
      trailer: el('a', {className: 'button', target: '_blank', rel: 'noopener noreferrer', textContent: 'Trailer', hidden: true}),
      request: el('button', {type: 'button', hidden: true, onclick: () => this.#request()}),
      find: el('button', {type: 'button', textContent: 'Search', onclick: () => this.#openSearch()}),
      query: el('input', {type: 'search', ariaLabel: 'Find a movie', placeholder: 'Find a movie', autocomplete: 'off', enterKeyHint: 'search', maxLength: 100}),
      results: el('ul', {className: 'results'}), found: el('p', {className: 'says', role: 'status'}),
      filters: el('p', {className: 'filters'}), credit: el('p', {className: 'credit', textContent: 'Streaming availability from JustWatch, details from TMDB.'}),
    };
    p.howMany = el('select', {ariaLabel: 'How many at a time', onchange: e => this.#setThree(e.target.value === '3')});
    p.language = this.#select('Original language', 'language'); p.in = el('span', {}, ', in ', p.language);
    p.genre = this.#select('Genre', 'genre'); p.length = this.#select('Length', 'length', Number); p.decade = this.#select('Decade', 'decade', Number);
    p.where = this.#select('Where to look', 'where'); p.unwatched = this.#select('Watched or not', 'unwatched', Boolean);
    p.on = el('span', {}, ', ', p.where);
    p.filters.append('Show me ', p.howMany, ', ', p.genre, ', ', p.length, ', from ', p.decade, p.in, p.on, ', that ', p.unwatched, '.');
    p.art.onerror = () => { p.art.hidden = true; };
    p.search = el('div', {className: 'search', hidden: true}, el('div', {className: 'row'}, p.query, el('button', {type: 'button', textContent: 'Close', onclick: () => this.#closeSearch()})), p.found, p.results);
    p.query.oninput = () => { clearTimeout(this.#typing); this.#typing = setTimeout(() => this.#search(), 400); };
    p.query.onkeydown = e => { if (e.key === 'Enter') { clearTimeout(this.#typing); this.#search(); } if (e.key === 'Escape') this.#closeSearch(); };
    p.card = el('ha-card', {}, p.art, p.shade, p.who, el('div', {className: 'inside'}, p.space, p.title, p.facts, p.ratings, p.overview, p.credits, p.three, p.says,
      el('div', {className: 'row'}, p.pick, p.back, p.swap, p.find, p.open, p.trailer, p.request, p.send), p.search, p.filters, p.credit));
    this.attachShadow({mode: 'open'}).append(el('style', {textContent: STYLE}), p.card);
  }
  #select(label, name, as = String){
    return el('select', {ariaLabel: label, onchange: e => {
      const {filters} = this.#state;
      if (e.target.value) filters[name] = as(e.target.value); else delete filters[name];
      this.#save();
      if (this.#state.movie || this.#state.trio || this.#state.problem) this.#pick();
    }});
  }
  // Three at a time, which is remembered with the filters
  get #three(){ return this.#state.three && this.#config.filters !== false; }
  #setThree(three){
    const s = this.#state, again = s.movie || s.trio || s.problem;
    this.#run++;
    Object.assign(s, {three, movie: null, trio: null, problem: '', says: '', sent: [], busy: false});
    this.#save();
    if (again) this.#pick(); else this.#draw();
  }

  async #start(){
    const asked = ++this.#asked;
    this.#tried = Date.now();
    if (!this.#state) {
      const before = shown.get(this.#key), {who = '', filters = {}, three = false} = saved.get()[this.#key] || {};
      this.#state = before || {who, filters, three, movie: null, trio: null, problem: '', says: '', sent: [], busy: false};
      shown.set(this.#key, this.#state);
    }
    try {
      const {people, me} = await this.#ask('people');
      if (asked !== this.#asked) return;
      this.#people = people; this.#me = me;
      this.#state.trouble = people.length ? '' : 'Off the Shelf isn’t connected. Check it under Settings > Devices & services.';
    } catch { if (asked === this.#asked) this.#state.trouble = 'Couldn’t reach the Off the Shelf integration. Reload the page to try again.'; }
    if (!this.#choices().some(c => c.id === this.#state.who)) this.#state.who = this.#choices()[0]?.id || '';
    this.#draw();
    this.#loadOptions();
  }

  // On your own account it's you, or you and the others. A shared one, such as a tablet's, shows everybody.
  #choices(){
    const mine = this.#me ? this.#people.filter(p => p.id === this.#me) : this.#people;
    const list = mine.map(({id, name}) => ({id, name: this.#me ? 'Just me' : name}));
    return mine.some(p => p.others.length) ? [...list, {id: TOGETHER, name: 'Together'}] : list;
  }
  get #together(){ return this.#state.who === TOGETHER; }
  get #person(){ return this.#together ? this.#people.find(p => p.id === this.#me) || this.#people.find(p => p.others.length) : this.#people.find(p => p.id === this.#state.who); }
  #save(){ const {who, filters, three} = this.#state; saved.set({...saved.get(), [this.#key]: {who, filters, three}}); }

  #choose(id){
    if (id === this.#state.who) return;
    this.#run++;                                  // whatever was being looked for is for someone else
    Object.assign(this.#state, {who: id, movie: null, trio: null, problem: '', says: '', sent: [], busy: false});
    this.#save(); this.#draw(); this.#loadOptions();
  }
  async #loadOptions(){
    const person = this.#person, {who} = this.#state;
    if (!person || this.#config.filters === false) return;
    try {
      const options = await this.#ask('options', {person: person.id, together: this.#together});
      if (who === this.#state.who) { this.#options = options; this.#draw(); }
    } catch {}                                    // picking says what's wrong
  }
  // The card keeps "where" as one choice
  get #filters(){
    if (this.#config.filters === false) return {};
    const {where, ...rest} = this.#state.filters;
    return where && (where === 'library' || this.#person.services.some(s => s.id === where)) ? {...rest, where: [where]} : rest;
  }

  async #pick(){
    const person = this.#person, state = this.#state, run = ++this.#run, three = this.#three;
    if (!person) return;
    Object.assign(state, {busy: true, says: ''}); this.#draw();
    let found;
    try {
      const {movie, movies, problem, trouble} = await this.#ask('pick', {person: person.id, together: this.#together, filters: this.#filters, ...(three && {count: 3})});
      const trio = three && movies?.length ? movies : null, old = three && movie && !movies ? 'Three at a time needs Off the Shelf 0.5.3 or newer.' : '';
      found = {movie: trio ? null : movie, trio, problem: movie ? '' : problem || trouble || 'Nothing matches. Loosen a filter.', says: movie ? trouble || old : '', sent: []};
    } catch (err) { found = {says: err?.message || 'Couldn’t reach Home Assistant. Try again.'}; }
    if (run !== this.#run) return;
    Object.assign(state, found, {busy: false});
    this.#draw();
  }
  // Replaces one of the three and keeps the others.
  async #swap(m){
    const person = this.#person, state = this.#state, run = ++this.#run, place = state.trio.indexOf(m), looking = !!state.movie;
    Object.assign(state, {busy: true, says: ''}); this.#draw();
    let says = '', movie = null;
    try {
      const found = await this.#ask('pick', {person: person.id, together: this.#together, filters: this.#filters, not: state.trio.map(({id, tmdb}) => ({id, tmdb: tmdb || null}))});
      movie = found.movie; says = movie ? found.trouble : found.problem || found.trouble || 'Nothing else matches. Loosen a filter.';
    } catch (err) { says = err?.message || 'Couldn’t reach Home Assistant. Try again.'; }
    if (run !== this.#run) return;
    if (movie) { state.trio = state.trio.with(place, movie); if (looking) state.movie = movie; }
    Object.assign(state, {busy: false, says}); this.#draw();
    if (looking) this.#parts.title.focus(); else this.#parts.three.children[place]?.querySelector('.swap').focus();
  }
  // A closer look at one of the three, and back
  #look(m){ this.#run++; Object.assign(this.#state, {movie: m, says: '', busy: false}); this.#draw(); this.#parts.title.focus(); }
  #back(){
    const place = this.#state.trio.indexOf(this.#state.movie);
    this.#run++; Object.assign(this.#state, {movie: null, says: '', busy: false}); this.#draw();
    (this.#parts.three.children[place]?.querySelector('.open') || this.#parts.title).focus();
  }
  // What the send buttons send: the movie on screen, or all three to choose from
  get #sending(){ const {movie, trio} = this.#state; return movie ? [movie] : trio || []; }
  #sentKey(to){ return [to, ...this.#sending.map(m => m.id)].join(' '); }

  // to: one person, or everyone, which starts a group poll (beta) that waits 30 minutes for answers
  async #send(to){
    const movies = this.#sending, several = movies.length > 1, state = this.#state, key = this.#sentKey(all(to) ? to : to.id), person = this.#person, run = this.#run;
    const what = {...(several ? {movies: movies.map(m => m.id)} : {movie: movies[0].id}), filters: this.#filters, specific: several || !!movies[0].searched};
    Object.assign(state, {busy: true, says: ''}); this.#draw();
    let result;
    try {
      if (all(to)) await this.#ask('start_poll', {person: person.id, to: person.others.map(o => o.id), minutes: 30, ...what});
      else await this.#ask('send', {person: person.id, to: to.id, ...what});
      result = {sent: [...state.sent, key], says: all(to) ? 'Sent to everyone. They have 30 minutes to answer.' : `Sent to ${to.name}.`};
    }
    catch (err) { result = {says: err?.message || 'Couldn’t send it. Try again.'}; }
    if (run !== this.#run) return;
    Object.assign(state, result, {busy: false}); this.#draw();
  }

  #openSearch(){ const p = this.#parts; p.search.hidden = false; p.query.focus(); p.query.select(); }
  #closeSearch(){ const p = this.#parts; p.search.hidden = true; p.query.value = ''; p.results.replaceChildren(); p.found.textContent = ''; this.#looked++; p.find.focus(); }
  async #search(){
    const p = this.#parts, q = p.query.value.trim(), person = this.#person, looked = ++this.#looked;
    if (q.length < 2 || !person) { p.results.replaceChildren(); p.found.textContent = ''; return; }
    p.found.textContent = 'Searching…';
    try {
      const {movies, trouble} = await this.#ask('search', {person: person.id, query: q});
      if (looked !== this.#looked) return;
      p.results.replaceChildren(...movies.map(m => this.#result(m)));
      p.found.textContent = trouble || (movies.length ? '' : `Nothing found for “${q}”.`);
    } catch (err) { if (looked === this.#looked) { p.results.replaceChildren(); p.found.textContent = err?.message || 'Couldn’t search. Try again.'; } }
  }
  #result(m){
    const picture = m.poster ? el('img', {src: m.poster.replace('/w780/', '/w185/'), alt: '', loading: 'lazy'}) : el('div', {className: 'blank'});
    if (m.poster) picture.onerror = () => picture.replaceWith(el('div', {className: 'blank'}));
    const where = unowned(m) ? (this.#person?.services.length ? 'Not in your library or on your services' : 'Not in your library') : m.services ? `On ${and(m.services)}` : m.from ? `In ${m.from}’s library` : 'In the library';
    return el('li', {}, el('button', {type: 'button', onclick: () => this.#chooseMovie(m)}, picture,
      el('span', {}, el('strong', {textContent: m.title + (m.year ? ` (${m.year})` : '')}), el('small', {textContent: where}))));
  }
  #chooseMovie(m){
    this.#run++;
    Object.assign(this.#state, {movie: {...m, searched: true}, problem: '', says: '', sent: [], busy: false});
    this.#closeSearch(); this.#draw(); this.#parts.title.focus();
  }

  // The trailer, and whether the movie can be asked for. Looked up once for each movie on screen.
  async #extra(m){
    const person = this.#person, n = ++this.#extras, p = this.#parts;
    p.trailer.hidden = p.request.hidden = p.credits.hidden = true; this.#requestFor = null;
    if (!m || !person) return;
    if (this.#state.trio?.includes(m)) this.#ask('credits', {person: person.id, movie: m.id}).then(({directors, cast}) => {
      if (n !== this.#extras) return;
      p.credits.textContent = [directors.length && `Directed by ${and(directors)}.`, cast.length && `With ${and(cast)}.`].filter(Boolean).join(' ');
      p.credits.hidden = !p.credits.textContent;
    }).catch(() => {});
    if (m.trailers?.length || m.tmdb) this.#ask('trailer', {person: person.id, trailers: m.trailers || [], tmdb: m.tmdb || null})
      .then(({url}) => { if (n === this.#extras && safe(url)) { p.trailer.href = url; p.trailer.hidden = false; } }).catch(() => {});
    const selected = this.#filters.where?.[0], onSelected = m.services?.length && (!selected || m.services.some(name => person.services.some(s => s.id === selected && s.name === name)));
    if (this.#together || !m.tmdb || !Array.isArray(m.services) || onSelected) return;           // together, only once you've both said yes
    try {
      const r = await this.#ask('seerr', {person: person.id, tmdb: String(m.tmdb)});
      if (n === this.#extras && r.state) { this.#requestFor = {m, person}; this.#showRequest(r); }
    } catch {}
  }
  #requestFor = null;
  #showRequest(r){ const b = this.#parts.request; b.hidden = false; b.disabled = r.state !== 'none'; b.textContent = requestText(r); b.className = ''; }
  async #request(){
    const {m, person} = this.#requestFor, b = this.#parts.request, n = this.#extras;
    b.disabled = true; b.textContent = 'Requesting…';
    try { const r = await this.#ask('request', {person: person.id, tmdb: String(m.tmdb)}); if (n === this.#extras) this.#showRequest(r); }
    catch (err) { if (n !== this.#extras) return; this.#showRequest({state: 'none'}); this.#state.says = err?.message || 'Couldn’t request it. Try again.'; this.#draw(); }
  }

  #facts(m){
    const watching = this.#together ? 2 : 1, seen = m.seenBy || [];
    const place = unowned(m) ? 'not in your library' : m.services ? `on ${and(m.services)}` : m.from ? `in ${m.from}’s library` : 'in your library';
    return [m.year, m.minutes && time(m.minutes), m.rating, place, m.watched && (watching > 1 && seen.length ? `watched by ${and(seen)}` : 'watched before')].filter(Boolean).join(', ');
  }
  #rate(line, m){ const person = this.#person; showRatings(line, person && m, (type, tmdb) => this.#ask(type, {person: person.id, tmdb})); }
  // One of the three: tap it for a closer look, or swap it
  #oneOf(m){
    const picture = m.poster ? el('img', {src: m.poster.replace('/w780/', '/w500/'), alt: ''}) : el('div', {className: 'blank'});
    if (m.poster) picture.onerror = () => picture.replaceWith(el('div', {className: 'blank'}));
    const place = m.services ? `on ${and(m.services)}` : m.from ? `in ${m.from}’s library` : this.#person?.services.length ? 'in the library' : '';
    const scores = el('span', {className: 'ratings', hidden: true});
    this.#rate(scores, m);
    return el('li', {},
      el('button', {type: 'button', className: 'open', onclick: () => this.#look(m)}, picture,
        el('span', {}, el('strong', {textContent: m.title}), el('small', {textContent: [m.year, m.minutes && time(m.minutes), place, m.watched && 'watched before'].filter(Boolean).join(', ')}), scores)),
      el('button', {type: 'button', className: 'swap', textContent: 'Swap', ariaLabel: `Swap ${m.title} for another movie`, onclick: () => this.#swap(m)}));
  }
  #fill(select, choices, value){
    const now = JSON.stringify(choices);
    if (select.dataset.choices !== now) { select.dataset.choices = now; select.replaceChildren(...choices.map(([v, text]) => el('option', {value: v, textContent: text}))); }
    select.value = choices.some(([v]) => v === value) ? value : '';
  }

  #draw(){
    if (!this.#parts) this.#build();
    const p = this.#parts, s = this.#state;
    if (!s) { p.title.textContent = 'What should we watch?'; for (const x of ['facts', 'overview', 'pick', 'open', 'filters', 'credit']) p[x].hidden = true; return; }
    const m = s.movie, trio = !m && s.trio, looking = !!m && !!s.trio?.includes(m), person = this.#person, ready = !!person && !s.trouble, choices = this.#choices();
    p.card.classList.toggle('movie', !!m); p.card.classList.toggle('busy', s.busy);

    const art = m && (m.backdrop || m.poster) || '';
    if (p.art.getAttribute('src') !== art) { p.art.hidden = !art; art ? p.art.src = art : p.art.removeAttribute('src'); }
    p.shade.hidden = !m;

    // Buttons stay put while nothing about them changes, so the keyboard doesn't lose its place
    const names = JSON.stringify(choices);
    if (p.who.dataset.names !== names) { p.who.dataset.names = names; p.who.replaceChildren(...choices.map(c => el('button', {type: 'button', value: c.id, textContent: c.name, onclick: () => this.#choose(c.id)}))); }
    for (const b of p.who.children) b.ariaPressed = String(b.value === s.who);
    p.who.hidden = choices.length < 2; p.space.hidden = p.who.hidden && !m;

    p.title.textContent = m ? m.title : trio ? (trio.length > 1 ? 'Which one tonight?' : 'Only one matches') : s.problem ? 'Nothing to show' : 'What should we watch?';
    p.facts.textContent = m ? this.#facts(m) : ''; p.facts.hidden = !m; this.#rate(p.ratings, m);
    p.overview.textContent = m?.overview || ''; p.overview.hidden = !m?.overview || this.#config.overview === false;
    p.overview.classList.toggle('all', looking);
    p.three.hidden = !trio;
    const ids = trio ? [person?.id, ...trio.map(x => x.id)].join() : '';
    if (p.three.dataset.ids !== ids) { p.three.dataset.ids = ids; p.three.replaceChildren(...(trio || []).map(x => this.#oneOf(x))); }
    for (const b of p.three.querySelectorAll('button')) b.disabled = s.busy || !ready;
    p.says.textContent = s.trouble || s.problem || s.says || '';

    p.pick.hidden = p.find.hidden = !ready || looking; p.pick.disabled = p.back.disabled = p.swap.disabled = s.busy;
    p.swap.hidden = !ready || !looking; p.back.hidden = !m || !s.trio; p.back.textContent = s.trio?.length === 3 ? 'All three' : 'Back';
    const key = m ? `${person?.id} ${m.id} ${this.#together}` : '';
    if (p.card.dataset.movie !== key) { p.card.dataset.movie = key; this.#extra(m); }
    p.pick.textContent = s.busy && !m && !trio ? 'Looking…' : trio ? 'Pick three more' : m ? 'Pick something else' : s.problem ? 'Try again' : this.#three ? 'Pick three movies' : 'Pick a movie';
    const link = safe(m?.link);
    p.open.hidden = !link; if (link) { p.open.href = link; p.open.textContent = unowned(m) ? 'See it on TMDB' : m.services ? 'Where to stream it' : 'Open it'; }

    // On a shared screen, "Together" doesn't say who's sending
    const others = (m || trio?.length > 1) && ready && (this.#me || !this.#together) ? person.others : [], list = JSON.stringify([others, person?.id]);
    if (p.send.dataset.list !== list) {
      p.send.dataset.list = list;
      const group = others.length > 1 ? [el('button', {type: 'button', value: 'everyone', onclick: () => this.#send('everyone')})] : [];
      p.send.replaceChildren(...others.map(o => el('button', {type: 'button', value: o.id, onclick: () => this.#send(o)})), ...group);
    }
    const them = trio ? (trio.length === 2 ? ' both' : ' all three') : '';
    [...p.send.children].forEach((b, i) => { const sent = s.sent.includes(this.#sentKey(b.value)); b.disabled = s.busy || sent; b.textContent = sent ? 'Sent' : `Send${them} to ${all(b.value) ? 'everyone' : others[i].name}`; });
    p.send.hidden = !others.length;

    const o = this.#options, f = s.filters, services = person?.services || [];
    p.filters.hidden = !ready || !o || looking || this.#config.filters === false;
    if (o) {
      this.#fill(p.howMany, [['', 'one movie'], ['3', 'three movies']], s.three ? '3' : '');
      this.#fill(p.language, [['', 'any language'], ...(o.languages || []).map(l => [l.code, l.name])], f.language || ''); p.in.hidden = !o.languages?.length;
      this.#fill(p.genre, [['', 'any genre'], ...o.genres.map(g => [g, g])], f.genre || '');
      this.#fill(p.length, [['', 'any length'], ['90', 'under 1h 30m'], ['120', 'under 2 hours'], ['150', 'under 2h 30m']], String(f.length || ''));
      this.#fill(p.decade, [['', 'any decade'], ...o.decades.map(d => [String(d), `the ${d}s`])], String(f.decade || ''));
      this.#fill(p.where, [['', 'anywhere'], ['library', 'in the library'], ...services.map(x => [x.id, `on ${x.name}`])], f.where || '');
      this.#fill(p.unwatched, [['', this.#together || !this.#me ? 'we may have seen' : 'I may have seen'], ['1', this.#together || !this.#me ? 'we haven’t seen' : 'I haven’t seen']], f.unwatched ? '1' : '');
      p.on.hidden = !services.length;
    }
    p.credit.hidden = !(m ? [m] : trio || []).some(x => x.services);
  }
}

if (!customElements.get('off-the-shelf-picker')) customElements.define('off-the-shelf-picker', OffTheShelfPicker);
window.customCards ||= [];
if (!window.customCards.some(card => card.type === 'off-the-shelf-picker')) window.customCards.push({
  type: 'off-the-shelf-picker', name: 'Off the Shelf picker', description: 'Pick a random movie, and send it to someone to vote on.',
  documentationURL: 'https://github.com/headyfox/off-the-shelf-integration',
});

// The vote card. It shows the vote that needs something first: an answer, then tonight's movie.
const VOTE_STYLE = `
  .chips{display:flex;flex-wrap:wrap;gap:6px}
  .chips span{padding:3px 10px;border-radius:6px;background:var(--secondary-background-color)}
  .movie .chips span{background:#2c2f36}
  .chips .in{background:var(--primary-text-color);color:var(--card-background-color,#fff);font-weight:700}
  .movie .chips .in{background:#fff;color:#111}
  .chips .waiting{background:none;border:1px dashed currentColor;opacity:.8}
  .choice[aria-pressed=true] img,.choice[aria-pressed=true] .blank{outline:3px solid var(--primary-color);outline-offset:2px}
  ha-card{min-height:0;justify-content:flex-start}
  ha-card.movie{min-height:300px;justify-content:flex-end}
  .quiet{display:flex;align-items:center;gap:12px;padding:14px 16px;min-height:28px}
  .quiet ha-icon{color:var(--secondary-text-color);flex:none}
  .quiet p{color:var(--secondary-text-color)}
  .ask{font-weight:600}
  .turn{position:absolute;top:12px;left:12px;padding:6px 12px;border-radius:8px;background:#000c;color:#fff;font-weight:700}
  .choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(0,1fr));gap:10px;width:100%}
  .choice{display:flex;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:6px;min-height:0;padding:0;border:0;background:none;color:inherit;text-align:left}
  .choice img,.choice .blank{width:100%;aspect-ratio:2/3;object-fit:cover;border-radius:6px;background:var(--secondary-background-color)}
  .choice span{font-weight:600;line-height:1.25;overflow-wrap:anywhere}
  .choice small{opacity:.8;font-weight:400}
`;
const ORDER = ['yours', 'agreed', 'none', 'theirs'];

class OffTheShelfVote extends HTMLElement {
  #hass; #parts; #votes = null; #polls = []; #picks = new Set(); #shared = false; #trouble = ''; #says = ''; #busy = false; #looking = null;
  #asked = 0; #seen = ''; #timer; #trailers = new Map();

  static getStubConfig(){ return {}; }
  setConfig(config){ this.#draw(); }
  getCardSize(){ return this.#poll || (this.#vote && this.#vote.state !== 'theirs') ? 7 : 1; }
  getGridOptions(){ return {columns: 12, min_columns: 6, rows: 'auto'}; }

  set hass(hass){
    const first = !this.#hass;
    this.#hass = hass;
    // Anything the integration updates may mean the vote moved on
    const now = Object.values(hass.entities || {}).filter(e => e.platform === 'off_the_shelf').map(e => hass.states[e.entity_id]?.last_updated).join();
    if (first || now !== this.#seen) { this.#seen = now; this.#load(); }
  }
  connectedCallback(){
    this.#draw();
    this.#timer = setInterval(() => { if (!document.hidden && this.#hass?.connected) this.#load(); }, 30000);
  }
  disconnectedCallback(){ clearInterval(this.#timer); }

  get #vote(){ return this.#votes?.[0] || null; }
  // A group poll comes first when it needs something from you, or has settled tonight's movie
  get #poll(){
    const p = this.#polls[0], v = this.#vote;
    if (!p) return null;
    const urgent = (p.state === 'open' && p.phase === 'voting' && p.answer === 'waiting') || p.my_turn;
    return urgent || !v || v.state !== 'yours' && (p.state === 'agreed' || v.state === 'theirs') ? p : null;
  }
  #ask(type, more = {}){ return this.#hass.callWS({type: `off_the_shelf/${type}`, ...more}); }

  async #load(){
    if (!this.#hass) return;
    const asked = ++this.#asked;
    try {
      const {votes, polls, connected, shared} = await this.#ask('votes');
      if (asked !== this.#asked || this.#busy) return;
      const before = this.#vote, was = this.#poll;
      this.#votes = votes; this.#polls = polls || []; this.#shared = shared;
      const now = this.#poll;
      if (was?.id !== now?.id || was?.state !== now?.state || was?.phase !== now?.phase) { this.#picks = new Set(now?.picks || []); this.#says = ''; }
      this.#trouble = connected ? '' : 'Off the Shelf isn’t connected. Check it under Settings > Devices & services.';
      if (before?.id !== this.#vote?.id || before?.state !== this.#vote?.state) { this.#looking = null; this.#says = ''; }
    } catch { if (asked === this.#asked) this.#trouble = 'Couldn’t reach the Off the Shelf integration. Reload the page to try again.'; }
    this.#draw();
  }
  async #act(type, more){
    const v = this.#vote;
    this.#busy = true; this.#says = ''; this.#draw();
    try { await this.#ask(type, {person: v.person, vote: v.id, ...more}); this.#looking = null; }
    catch (err) { this.#says = err?.message || 'That didn’t work. Try again.'; }
    this.#busy = false; this.#asked++;
    await this.#load();
  }
  async #trailer(m, person = this.#vote.person){
    const key = `${person} ${m.id}`;
    if (this.#trailers.has(key) || (!m.trailers?.length && !m.tmdb)) return;
    this.#trailers.set(key, null);
    try {
      const {url} = await this.#ask('trailer', {person, trailers: m.trailers || [], tmdb: m.tmdb || null});
      this.#trailers.set(key, safe(url) || null); this.#draw();
    } catch {}
  }

  // Whether tonight's movie can be asked for, once you've both said yes to one nobody has
  #requests = new Map();
  async #lookUp(v, m){
    const key = `${v.person} ${m.tmdb}`;
    if (this.#requests.has(key)) return;
    this.#requests.set(key, null);
    try { const r = await this.#ask('seerr', {person: v.person, tmdb: String(m.tmdb)}); if (r.state) { this.#requests.set(key, r); this.#draw(); } } catch {}
  }
  async #request(v, m){
    const key = `${v.person} ${m.tmdb}`;
    this.#requests.set(key, {state: 'asking'}); this.#says = ''; this.#draw();
    try { this.#requests.set(key, await this.#ask('request', {person: v.person, tmdb: String(m.tmdb)})); }
    catch (err) { this.#requests.set(key, {state: 'none'}); this.#says = err?.message || 'Couldn’t request it. Try again.'; }
    this.#draw();
  }

  async #pollAct(q, action, more = {}){
    this.#busy = true; this.#says = ''; this.#draw();
    try { await this.#ask('poll', {person: q.person, poll: q.id, action, ...more}); }
    catch (err) { this.#says = err?.message || 'That didn’t work. Try again.'; }
    this.#busy = false; this.#asked++;
    await this.#load();
  }
  // A group poll: answering it, taking a turn after a tie, or where it stands
  #drawPoll(q){
    const p = this.#parts, title = q.options && q.state !== 'agreed' ? and(q.options.map(m => m.title)) : q.movie?.title || '';
    const left = q.deadline ? `${Math.max(1, Math.ceil((q.deadline - Date.now()) / 60000))} min left` : '';
    const voting = q.state === 'open' && q.phase === 'voting', toAnswer = voting && q.answer === 'waiting';
    const pass = {text: q.next ? `Pass to ${q.next}` : 'Pass', run: () => this.#pollAct(q, 'pass')};
    if (q.state === 'open' && !voting && !q.my_turn) return this.#quiet('mdi:timer-sand', q.phase === 'cycle' ? `Everyone’s had a turn. Waiting for ${q.chooser} to decide.` : `It’s a tie. ${q.chooser} is picking what’s next.`);
    const several = toAnswer && q.options, m = (q.state === 'agreed' || toAnswer) && !several ? q.movie : null;
    p.quiet.hidden = true; p.inside.hidden = false;
    p.card.classList.toggle('movie', !!m); p.card.classList.toggle('busy', this.#busy);
    const art = m && (m.backdrop || m.poster) || '';
    if (p.art.getAttribute('src') !== art) { p.art.hidden = !art; art ? p.art.src = art : p.art.removeAttribute('src'); }
    p.shade.hidden = !m;
    p.turn.hidden = !this.#shared || !(toAnswer || q.my_turn); p.turn.textContent = `${q.name}’s turn`;
    p.space.hidden = !m && p.turn.hidden;
    const from = q.mine ? 'Your poll' : q.sent_by && q.sent_by !== 'Someone' ? `Poll from ${q.sent_by}` : 'New in the group poll';
    p.ask.textContent = q.state === 'agreed' ? 'Tonight’s movie. Most of you said yes' : q.state === 'ended' ? ''
      : q.my_turn ? (q.phase === 'cycle' ? 'Everyone’s had a turn, and it’s back to you' : `It’s a tie${left ? ` · ${left}` : ''}`)
      : toAnswer ? `${from}${left ? ` · ${left}` : ''}` : `${q.mine ? 'Your poll' : `${q.by}’s poll`}${left ? ` · ${left}` : ''}`;
    p.ask.hidden = !p.ask.textContent;
    p.title.textContent = q.state === 'ended' ? ({cancelled: `${q.by} cancelled the poll`, passed: `Most of you passed on ${title}`, 'no-movie': 'No movie tonight'}[q.reason] || 'The poll has ended')
      : q.my_turn ? (q.phase === 'cycle' ? 'Pick again, pass it on, or end for tonight' : 'You pick what’s next') : several ? 'Which would you watch?' : title;
    p.facts.textContent = m ? this.#facts(m) : ''; p.facts.hidden = !m; this.#rate(p.ratings, m, q.person);
    p.overview.hidden = true;
    p.says.textContent = this.#says || (several ? 'Tap every one you’d watch.' : '');
    p.credit.hidden = !m?.services;

    // everyone's answers, but not what they ticked
    const said = {in: 'in', no: 'not this one', out: 'out tonight', answered: 'answered', waiting: 'waiting'};
    p.chips.hidden = !voting;
    p.chips.replaceChildren(...(voting ? q.people : []).map(x => el('span', {className: x.answer === 'in' ? 'in' : x.answer === 'waiting' ? 'waiting' : '', textContent: `${x.name} · ${said[x.answer]}`})));

    // options to tick
    p.choices.hidden = !several;
    const ids = several ? q.id + q.options.map(o => o.id).join() : '';
    if (p.choices.dataset.ids !== ids) {
      p.choices.dataset.ids = ids;
      p.choices.replaceChildren(...(several ? q.options : []).map(o => {
        const picture = o.poster ? el('img', {src: o.poster, alt: ''}) : el('div', {className: 'blank'});
        return el('button', {type: 'button', className: 'choice', value: o.id, onclick: () => { this.#picks.has(o.id) ? this.#picks.delete(o.id) : this.#picks.add(o.id); this.#draw(); }},
          picture, el('span', {}, o.title, el('br'), el('small', {textContent: [o.year, o.minutes && time(o.minutes)].filter(Boolean).join(', ')})));
      }));
    }
    for (const b of p.choices.children) { b.disabled = this.#busy; b.ariaPressed = String(this.#picks.has(b.value)); }

    if (m) this.#trailer(m, q.person);
    const trailer = m && this.#trailers.get(`${q.person} ${m.id}`), link = safe(m?.link), extra = trailer ? [{text: 'Trailer', href: trailer}] : [];
    const out = !q.mine && {text: 'I’m out tonight', run: () => this.#pollAct(q, 'answer', {answer: 'out'})};
    const picks = this.#picks.size ? `Send my ${this.#picks.size === 1 ? 'pick' : `${this.#picks.size} picks`}` : 'None of these for me';
    const buttons = q.state === 'agreed' ? [link && !unowned(m) && {text: m.services ? 'Where to stream it' : 'Open it', href: link}, ...extra, {text: 'Clear', run: () => this.#pollAct(q, 'end')}]
      : q.state === 'ended' ? [{text: 'OK', main: true, run: () => this.#pollAct(q, 'end')}]
      : q.my_turn && q.phase === 'cycle' ? [{text: 'Pick again', main: true, run: () => this.#pollAct(q, 'again')}, pass, {text: 'End for tonight', run: () => this.#pollAct(q, 'stop')}]
      : q.my_turn ? [{text: 'Pick one for me', main: true, run: () => this.#pollAct(q, 'surprise')}, pass]
      : several ? [{text: picks, main: true, run: () => this.#pollAct(q, 'answer', {picks: [...this.#picks]})}, out]
      : toAnswer ? [{text: 'I’m in', main: true, run: () => this.#pollAct(q, 'answer', {answer: 'in'})}, {text: 'Not this one', run: () => this.#pollAct(q, 'answer', {answer: 'no'})}, out, ...extra]
      : q.mine ? [{text: 'Go with what we have', main: true, run: () => this.#pollAct(q, 'now')}, {text: 'Cancel poll', run: () => this.#pollAct(q, 'cancel')}] : [];
    this.#buttons(buttons.filter(Boolean));
  }

  #build(){
    const p = this.#parts = {
      chips: el('div', {className: 'chips', hidden: true}),
      art: el('img', {className: 'art', alt: '', hidden: true}), shade: el('div', {className: 'shade', hidden: true}), turn: el('div', {className: 'turn'}),
      quietIcon: el('ha-icon'), quietText: el('p'),
      space: el('div', {className: 'space'}), ask: el('p', {className: 'ask'}), title: el('h2', {tabIndex: -1}), facts: el('p', {className: 'facts'}), ratings: el('p', {className: 'ratings', hidden: true}),
      overview: el('p', {className: 'overview'}), choices: el('div', {className: 'choices'}), says: el('p', {className: 'says', role: 'status'}), buttons: el('div', {className: 'row'}),
      credit: el('p', {className: 'credit', textContent: 'Streaming availability from JustWatch, details from TMDB.'}),
    };
    p.art.onerror = () => { p.art.hidden = true; };
    p.quiet = el('div', {className: 'quiet'}, p.quietIcon, p.quietText);
    p.inside = el('div', {className: 'inside'}, p.space, p.ask, p.title, p.chips, p.facts, p.ratings, p.overview, p.choices, p.says, p.buttons, p.credit);
    p.card = el('ha-card', {}, p.art, p.shade, p.turn, p.quiet, p.inside);
    this.attachShadow({mode: 'open'}).append(el('style', {textContent: STYLE + VOTE_STYLE}), p.card);
  }
  #facts(m){
    const place = unowned(m) ? 'not in your library' : m.services ? `on ${and(m.services)}` : m.from ? `in ${m.from}’s library` : 'in the library';
    return [m.year, m.minutes && time(m.minutes), m.rating, place].filter(Boolean).join(', ');
  }
  #rate(line, m, person){ showRatings(line, m, (type, tmdb) => this.#ask(type, {person, tmdb})); }
  #buttons(list){
    const key = JSON.stringify(list.map(b => [b.text, b.href || '', !!b.main]));
    const p = this.#parts;
    if (p.buttons.dataset.key !== key) {
      p.buttons.dataset.key = key;
      p.buttons.replaceChildren(...list.map(b => b.href
        ? el('a', {className: 'button', href: b.href, target: '_blank', rel: 'noopener noreferrer', textContent: b.text})
        : el('button', {type: 'button', className: b.main ? 'main' : '', textContent: b.text})));
    }
    [...p.buttons.children].forEach((x, i) => { if (!list[i].href) { x.onclick = list[i].run; x.disabled = this.#busy || !list[i].run; } });
  }
  #quiet(icon, text){
    const p = this.#parts;
    p.quiet.hidden = false; p.inside.hidden = p.turn.hidden = p.art.hidden = p.shade.hidden = true;
    p.card.classList.remove('movie');
    p.quietIcon.setAttribute('icon', icon); p.quietText.textContent = text;
  }

  #draw(){
    if (!this.#parts) this.#build();
    const p = this.#parts, v = this.#vote;
    if (this.#trouble) return this.#quiet('mdi:alert-circle-outline', this.#trouble);
    if (!this.#votes) return this.#quiet('mdi:thumbs-up-down', 'Looking for votes…');
    if (this.#poll) return this.#drawPoll({...this.#poll});
    p.chips.hidden = true;
    if (!v) return this.#quiet('mdi:thumbs-up-down', 'No votes going on.');
    if (v.state === 'theirs') {
      const what = v.titles.length > 1 ? ` to choose from ${and(v.titles)}` : v.movie ? ` to vote on ${v.movie.title}` : ' to vote';
      return this.#quiet('mdi:timer-sand', `Waiting for ${v.with}${what}.`);
    }
    const several = v.state === 'yours' && v.options && !this.#looking, m = this.#looking || (several ? null : v.movie);
    p.quiet.hidden = true; p.inside.hidden = false;
    p.card.classList.toggle('movie', !!m); p.card.classList.toggle('busy', this.#busy);
    const art = m && (m.backdrop || m.poster) || '';
    if (p.art.getAttribute('src') !== art) { p.art.hidden = !art; art ? p.art.src = art : p.art.removeAttribute('src'); }
    p.shade.hidden = !m;
    p.turn.hidden = !this.#shared || v.state !== 'yours'; p.turn.textContent = `${v.name}’s turn`;
    p.space.hidden = !m && p.turn.hidden;

    const who = this.#shared ? `${v.name} and ${v.with}` : `You and ${v.with}`;
    p.ask.textContent = v.state === 'agreed' ? `Tonight’s movie. ${who} both said yes` : v.state === 'none' ? '' :
      several ? '' : this.#looking ? `One of ${v.with}’s ideas` : v.wanted ? `${v.with} wants to watch this` : 'How about this one?';
    p.ask.hidden = !p.ask.textContent;
    p.title.textContent = several ? `${v.with} has ${v.options.length} ideas for tonight` : v.state === 'none' ? `${who} didn’t find a match` : m?.title || '';
    p.facts.textContent = m ? this.#facts(m) : ''; p.facts.hidden = !m; this.#rate(p.ratings, m, v.person);
    p.overview.textContent = m?.overview || ''; p.overview.hidden = !m?.overview;
    p.says.textContent = this.#says;
    p.credit.hidden = !m?.services;

    // the options, side by side
    p.choices.hidden = !several;
    const ids = several ? v.options.map(o => o.id).join() : '';
    if (p.choices.dataset.ids !== ids) {
      p.choices.dataset.ids = ids;
      p.choices.replaceChildren(...(several ? v.options : []).map(o => {
        const picture = o.poster ? el('img', {src: o.poster, alt: ''}) : el('div', {className: 'blank'});
        if (o.poster) picture.onerror = () => picture.replaceWith(el('div', {className: 'blank'}));
        return el('button', {type: 'button', className: 'choice', onclick: () => { this.#looking = o; this.#draw(); this.#parts.title.focus(); }},
          picture, el('span', {}, o.title, el('br'), el('small', {textContent: [o.year, o.minutes && time(o.minutes)].filter(Boolean).join(', ')})));
      }));
    }
    for (const b of p.choices.children) b.disabled = this.#busy;

    if (m) this.#trailer(m);
    const trailer = m && this.#trailers.get(`${v.person} ${m.id}`), link = safe(m?.link);
    const extra = [trailer && {text: 'Trailer', href: trailer}].filter(Boolean);
    if (v.state === 'agreed' && unowned(m)) this.#lookUp(v, m);
    const asked = v.state === 'agreed' && this.#requests.get(`${v.person} ${m?.tmdb}`);
    const request = asked && {text: requestText(asked), run: asked.state === 'none' ? () => this.#request(v, m) : null};
    const buttons = v.state === 'agreed' ? [link && !unowned(m) && {text: m.services ? 'Where to stream it' : 'Open it', href: link}, ...extra, request, {text: 'Clear', run: () => this.#act('end')}]
      : v.state === 'none' ? [{text: 'OK', main: true, run: () => this.#act('end')}]
      : several ? [{text: v.options.length === 2 ? 'Neither of these' : 'None of these', run: () => this.#act('answer', {yes: false, movie: null})}]
      : this.#looking ? [{text: 'Choose this one', main: true, run: () => this.#act('answer', {yes: true, movie: m.id})}, ...extra, {text: 'Back to the others', run: () => { this.#looking = null; this.#draw(); }}]
      : [{text: 'Yes', main: true, run: () => this.#act('answer', {yes: true, movie: m.id})}, {text: 'No', run: () => this.#act('answer', {yes: false, movie: m.id})}, ...extra];
    this.#buttons(buttons.filter(Boolean));
  }
}

if (!customElements.get('off-the-shelf-vote')) customElements.define('off-the-shelf-vote', OffTheShelfVote);
if (!window.customCards.some(card => card.type === 'off-the-shelf-vote')) window.customCards.push({
  type: 'off-the-shelf-vote', name: 'Off the Shelf vote', description: 'Vote on movies, see tonight’s movie, and clear it.',
  documentationURL: 'https://github.com/headyfox/off-the-shelf-integration',
});
