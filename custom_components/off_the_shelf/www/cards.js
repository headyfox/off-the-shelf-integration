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
const TOGETHER = 'together';

const STYLE = `
  :host{display:block;height:100%}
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
  .overview{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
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
  .busy .art,.busy h2,.busy .facts,.busy .overview{opacity:.45}
  @media(prefers-reduced-motion:no-preference){.art,h2,.facts,.overview{transition:opacity .2s}}
`;

class OffTheShelfPicker extends HTMLElement {
  #hass; #config = {}; #parts; #people = []; #me = null; #run = 0; #state; #options = null; #asked = 0; #tried = 0;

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
      title: el('h2', {tabIndex: -1}), facts: el('p', {className: 'facts'}), overview: el('p', {className: 'overview'}),
      says: el('p', {className: 'says', role: 'status'}),
      pick: el('button', {type: 'button', className: 'main', onclick: () => this.#pick()}),
      open: el('a', {className: 'button', target: '_blank', rel: 'noopener noreferrer'}), send: el('span', {className: 'row'}),
      filters: el('p', {className: 'filters'}), credit: el('p', {className: 'credit', textContent: 'Streaming availability from JustWatch, details from TMDB.'}),
    };
    p.genre = this.#select('Genre', 'genre'); p.length = this.#select('Length', 'length', Number); p.decade = this.#select('Decade', 'decade', Number);
    p.where = this.#select('Where to look', 'where'); p.unwatched = this.#select('Watched or not', 'unwatched', Boolean);
    p.on = el('span', {}, ', ', p.where);
    p.filters.append('Show me ', p.genre, ', ', p.length, ', from ', p.decade, p.on, ', that ', p.unwatched, '.');
    p.art.onerror = () => { p.art.hidden = true; };
    p.card = el('ha-card', {}, p.art, p.shade, p.who, el('div', {className: 'inside'}, p.space, p.title, p.facts, p.overview, p.says, el('div', {className: 'row'}, p.pick, p.open, p.send), p.filters, p.credit));
    this.attachShadow({mode: 'open'}).append(el('style', {textContent: STYLE}), p.card);
  }
  #select(label, name, as = String){
    return el('select', {ariaLabel: label, onchange: e => {
      const {filters} = this.#state;
      if (e.target.value) filters[name] = as(e.target.value); else delete filters[name];
      this.#save();
      if (this.#state.movie || this.#state.problem) this.#pick();
    }});
  }

  async #start(){
    const asked = ++this.#asked;
    this.#tried = Date.now();
    if (!this.#state) {
      const before = shown.get(this.#key), {who = '', filters = {}} = saved.get()[this.#key] || {};
      this.#state = before || {who, filters, movie: null, problem: '', says: '', sent: [], busy: false};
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
  #save(){ const {who, filters} = this.#state; saved.set({...saved.get(), [this.#key]: {who, filters}}); }

  #choose(id){
    if (id === this.#state.who) return;
    this.#run++;                                  // whatever was being looked for is for someone else
    Object.assign(this.#state, {who: id, movie: null, problem: '', says: '', sent: [], busy: false});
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
    const person = this.#person, state = this.#state, run = ++this.#run;
    if (!person) return;
    Object.assign(state, {busy: true, says: ''}); this.#draw();
    let found;
    try {
      const {movie, problem, trouble} = await this.#ask('pick', {person: person.id, together: this.#together, filters: this.#filters});
      found = {movie, problem: movie ? '' : problem || trouble || 'Nothing matches. Loosen a filter.', says: movie ? trouble : '', sent: []};
    } catch (err) { found = {says: err?.message || 'Couldn’t reach Home Assistant. Try again.'}; }
    if (run !== this.#run) return;
    Object.assign(state, found, {busy: false});
    this.#draw();
  }
  async #send(to){
    const {movie} = this.#state, state = this.#state, person = this.#person, run = this.#run;
    Object.assign(state, {busy: true, says: ''}); this.#draw();
    let result;
    try { await this.#ask('send', {person: person.id, to: to.id, movie: movie.id, filters: this.#filters}); result = {sent: [to.id], says: `Sent to ${to.name}.`}; }
    catch (err) { result = {says: err?.message || 'Couldn’t send it. Try again.'}; }
    if (run !== this.#run) return;
    Object.assign(state, result, {busy: false}); this.#draw();
  }

  #facts(m){
    const watching = this.#together ? 2 : 1, seen = m.seenBy || [];
    const place = m.services ? `on ${and(m.services)}` : m.from ? `in ${m.from}’s library` : 'in your library';
    return [m.year, m.minutes && time(m.minutes), m.rating, place, m.watched && (watching > 1 && seen.length ? `watched by ${and(seen)}` : 'watched before')].filter(Boolean).join(', ');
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
    const m = s.movie, person = this.#person, ready = !!person && !s.trouble, choices = this.#choices();
    p.card.classList.toggle('movie', !!m); p.card.classList.toggle('busy', s.busy);

    const art = m && (m.backdrop || m.poster) || '';
    if (p.art.getAttribute('src') !== art) { p.art.hidden = !art; art ? p.art.src = art : p.art.removeAttribute('src'); }
    p.shade.hidden = !m;

    // Buttons stay put while nothing about them changes, so the keyboard doesn't lose its place
    const names = JSON.stringify(choices);
    if (p.who.dataset.names !== names) { p.who.dataset.names = names; p.who.replaceChildren(...choices.map(c => el('button', {type: 'button', value: c.id, textContent: c.name, onclick: () => this.#choose(c.id)}))); }
    for (const b of p.who.children) b.ariaPressed = String(b.value === s.who);
    p.who.hidden = choices.length < 2; p.space.hidden = p.who.hidden && !m;

    p.title.textContent = m ? m.title : s.problem ? 'Nothing to show' : 'What should we watch?';
    p.facts.textContent = m ? this.#facts(m) : ''; p.facts.hidden = !m;
    p.overview.textContent = m?.overview || ''; p.overview.hidden = !m?.overview || this.#config.overview === false;
    p.says.textContent = s.trouble || s.problem || s.says || '';

    p.pick.hidden = !ready; p.pick.disabled = s.busy;
    p.pick.textContent = s.busy && !m ? 'Looking…' : m ? 'Pick something else' : s.problem ? 'Try again' : 'Pick a movie';
    const link = safe(m?.link);
    p.open.hidden = !link; if (link) { p.open.href = link; p.open.textContent = m.services ? 'Where to stream it' : 'Open it'; }

    // On a shared screen, "Together" doesn't say who's sending
    const others = m && ready && (this.#me || !this.#together) ? person.others : [], list = JSON.stringify([others, person?.id]);
    if (p.send.dataset.list !== list) { p.send.dataset.list = list; p.send.replaceChildren(...others.map(o => el('button', {type: 'button', value: o.id, onclick: () => this.#send(o)}))); }
    [...p.send.children].forEach((b, i) => { const sent = s.sent.includes(b.value); b.disabled = s.busy || sent; b.textContent = sent ? 'Sent' : `Send to ${others[i].name}`; });
    p.send.hidden = !others.length;

    const o = this.#options, f = s.filters, services = person?.services || [];
    p.filters.hidden = !ready || !o || this.#config.filters === false;
    if (o) {
      this.#fill(p.genre, [['', 'any genre'], ...o.genres.map(g => [g, g])], f.genre || '');
      this.#fill(p.length, [['', 'any length'], ['90', 'under 1h 30m'], ['120', 'under 2 hours'], ['150', 'under 2h 30m']], String(f.length || ''));
      this.#fill(p.decade, [['', 'any decade'], ...o.decades.map(d => [String(d), `the ${d}s`])], String(f.decade || ''));
      this.#fill(p.where, [['', 'anywhere'], ['library', 'in the library'], ...services.map(x => [x.id, `on ${x.name}`])], f.where || '');
      this.#fill(p.unwatched, [['', this.#together || !this.#me ? 'we may have seen' : 'I may have seen'], ['1', this.#together || !this.#me ? 'we haven’t seen' : 'I haven’t seen']], f.unwatched ? '1' : '');
      p.on.hidden = !services.length;
    }
    p.credit.hidden = !m?.services;
  }
}

if (!customElements.get('off-the-shelf-picker')) customElements.define('off-the-shelf-picker', OffTheShelfPicker);
window.customCards ||= [];
if (!window.customCards.some(card => card.type === 'off-the-shelf-picker')) window.customCards.push({
  type: 'off-the-shelf-picker', name: 'Off the Shelf picker', description: 'Pick a random movie, and send it to someone to vote on.',
  documentationURL: 'https://github.com/headyfox/off-the-shelf-integration',
});
