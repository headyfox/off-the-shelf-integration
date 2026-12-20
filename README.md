# Off the Shelf for Home Assistant

Connects Home Assistant to [Off the Shelf](https://github.com/headyfox/off-the-shelf), which picks a random movie and lets two people vote on it.

> **Work in progress.** So far it connects, follows votes and can pick a movie in a script. Dashboard cards come next.

## What you need

- Home Assistant 2026.11 or newer
- Off the Shelf 0.3.0 or newer

## Install

1. Copy the `custom_components/off_the_shelf` folder into the `custom_components` folder next to your `configuration.yaml`. Make that folder if it isn't there.
2. Restart Home Assistant.
3. In Off the Shelf, go to **Settings > Other apps** and create a key.
4. In Home Assistant, go to **Settings > Devices & services > Add integration**, choose **Off the Shelf**, and enter its address and the key.

Home Assistant picks and votes as the person who made the key. To add someone else, add the integration again with a key of theirs.

To update, replace the folder and restart.

## What you get

| Sensor | What it shows |
| --- | --- |
| **Vote** | `idle`, `your_turn`, `waiting`, `agreed` or `no_match`, with who it's with and the movie |
| **Tonight's movie** | The movie you've both said yes to |

They're checked every 30 seconds.

**The `off_the_shelf.pick` action** picks a movie for a script or automation to use:

```yaml
- action: off_the_shelf.pick
  data:
    config_entry_id: YOUR-ENTRY     # the visual editor fills this in
    together: true
    genre: Comedy
    unwatched: true
  response_variable: picked
- action: notify.send_message
  target:
    entity_id: notify.living_room
  data:
    message: "How about {{ picked.movie.title }}?"
```

## Tests

`pip install -r requirements_test.txt`, then `pytest`. It needs Python 3.14. To include the tests with a real Off the Shelf, run `npm run demo` in its repository and set `OTS_URL` to the address it shows.
