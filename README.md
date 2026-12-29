# Off the Shelf for Home Assistant

Connects Home Assistant to [Off the Shelf](https://github.com/headyfox/off-the-shelf), which picks a random movie and lets two people vote on it.

Pick a movie, search, send it to someone, and vote, from your dashboards. With triggers and blueprints for automations.

![The picker card showing a movie, and the vote card showing three options to choose from](https://raw.githubusercontent.com/headyfox/off-the-shelf-integration/main/docs/cards.png)

*The pictures use the made-up movies from Off the Shelf's demo.*

## What you need

- Home Assistant 2026.11 or newer
- Off the Shelf 0.3.0 or newer. One key for the whole household needs 0.4.0, Seerr requests need 0.5.1, and three movies at a time need 0.5.3

## Install

[![Open your Home Assistant and show Off the Shelf in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=headyfox&repository=off-the-shelf-integration&category=integration)

1. Use the button above to open it in your Home Assistant's Marketplace, and download it. Or go to **Settings > Marketplace**, choose **Add from link**, and enter `headyfox/off-the-shelf-integration`.
2. Restart Home Assistant.
3. In Off the Shelf, go to **Settings > Other apps** and create a key. If you're an administrator, tick **For everyone who picks together**, so one connection covers the household.
4. In Home Assistant, go to **Settings > Devices & services > Add integration**, choose **Off the Shelf**, and enter its address and the key.

With a key for everyone, Home Assistant sees every vote, and tonight's movie is cleared as soon as either of you clears it. It needs Off the Shelf 0.4.0 or newer, and covers the people who have turned on **Pick together**.

With a key of your own, it picks and votes as you. Anyone else can add the integration again with theirs.

The Marketplace tells you when there's an update.

To install by hand instead, copy the `custom_components/off_the_shelf` folder into the `custom_components` folder next to your `configuration.yaml`, and restart. To update, replace the folder and restart.

## The picker card

On a dashboard, choose **Edit > Add card**, and search for **Off the Shelf picker**. It comes with the integration, so there's nothing else to install. If it isn't in the list, reload the page. In the app, close it and open it again.

It picks a movie, remembers your filters, and can send the movie to someone to vote on. **Search** finds a movie by name.

To see three at a time, change **one movie** to **three movies** in the sentence. Tap one for a closer look, with the director and cast, swap the ones you don't fancy, or send all three to someone to choose from.

With Seerr connected, movies on both cards show their IMDb and Rotten Tomatoes ratings, where they have them. This part is in the beta, and needs Off the Shelf 0.6.0-beta.6 or newer.

You can also choose the language movies were made in, such as **English**. This part is in the beta, and needs Off the Shelf 0.6.0-beta.5 or newer with a TMDB key.

With Seerr connected in Off the Shelf, a movie you don't have gets a **Request** button when picking for yourself. Picking together, it's on the vote card once you've both said yes. Requests go in under the person's own Seerr account.

- **On your own account**, it picks as you. It recognizes you when your name is the same in Home Assistant and Off the Shelf. If it isn't, go to **Settings > Devices & services > Off the Shelf > Configure**, and choose whose account is whose.
- **On an account you share**, such as a wall tablet's, it has a button for each person.

## The vote card

Search for **Off the Shelf vote** in the same way. It shows whatever needs you first:

- **Your turn:** the movie, with **Yes** and **No**. With two or three options, they're side by side. Tap one to see it, then **Choose this one**, or pass on them all.
- **Tonight's movie:** with **Open it**, the trailer, and **Clear**. Clearing it tells the other person, as in the app.
- **Waiting, or nothing going on:** one quiet line.

On your own account it votes as you. On a shared one, it votes as whoever's turn it is, and says whose turn that is.

To clear tonight's movie from an automation, use the **Clear tonight's movie** action. It does nothing if there isn't one.

## Group polls (beta)

With Off the Shelf's beta, three or more people can vote together. The vote card shows a poll when it needs your answer, with **I'm in**, **Not this one** and **I'm out tonight**, everyone's answers, and the time left. After a tie, it's where the next person picks. The picker card gets **Send to everyone**, which starts a poll that waits 30 minutes.

To get this version, turn on **Pre-release** for Off the Shelf under **Settings > Devices & services > Marketplace**. The app needs `--beta` too: see its README.

## Automations

**Votes** (such as `event.off_the_shelf_votes`) is an event entity that fires when a vote moves on:

| Event | When | Also has |
|---|---|---|
| `turn` | Someone has a movie to vote on, or a few to choose from | `person`, `movie`, `options` |
| `agreed` | Two people said yes to the same movie | `movie`, `people` |
| `cleared` | Tonight's movie was cleared | `movie`, `people` |
| `no_match` | Nothing was left that both wanted | `people` |

Off the Shelf is checked every 30 seconds, so an event can come up to 30 seconds after something happens in the app. Things done on the cards show up straight away.

### Blueprints

They're added to Home Assistant with the integration. Go to **Settings > Automations & scenes > Blueprints**, and choose one to make an automation from it:

- **When it's someone's turn to vote:** do anything, such as flash a light. Can be limited to one person.
- **When you both say yes:** do anything, such as dim the lights and turn on the TV.
- **Announce tonight's movie:** says it on a speaker.
- **Clear tonight's movie:** at a set time each day, 2 a.m. unless you change it.

They're copied to `blueprints/automation/off_the_shelf` when Home Assistant starts. A blueprint you've changed there isn't replaced. To get the original back, delete it and restart Home Assistant.

If you keep your dashboards' resources in YAML, add `/off_the_shelf/cards.js` there as a module.

## Sensors and the action

| Sensor | What it shows |
| --- | --- |
| **Vote** | `idle`, `waiting`, `agreed` or `no_match`, with who it's between, who it's waiting for, and the movie. With a key of your own, it's `your_turn` when it's waiting for you |
| **Tonight's movie** | The movie you've both said yes to |

They're checked every 30 seconds.

**The `off_the_shelf.pick` action** picks a movie for a script or automation to use:

```yaml
- action: off_the_shelf.pick
  data:
    config_entry_id: YOUR-ENTRY     # the visual editor fills this in
    person: Sam                     # with a key for everyone
    together: true
    genre: Comedy
    language: en                    # Off the Shelf 0.6.0 or newer
    unwatched: true
  response_variable: picked
- action: notify.send_message
  target:
    entity_id: notify.living_room
  data:
    message: "How about {{ picked.movie.title }}?"
```

## Tests

`pip install -r requirements_test.txt`, then `pytest`. It needs Python 3.14. To include the tests with a real Off the Shelf, run `npm run demo` in its repository and set `OTS_URL` to the address it shows. `tests/browser` tries the card in a real Home Assistant, which GitHub starts for every pull request.
