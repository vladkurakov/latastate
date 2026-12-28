# Latastate

Ukrainian lookup for the real estate.

Checks property sites for new commercial rentals in Kyiv, Irpin, Bucha, Vorzel, Brovary, Boryspil and Lviv, and posts each new one to a Telegram group, and again when its price changes:

```
🏢 м.Київ, вул. Прикладна, 44, 75 м.кв, 1-й поверх, вартість оренди - 1 500 дол., 25 кВт
OLX · https://www.olx.ua/...
```

It looks for places to open a shop or another business with customers. `latastate/purpose.py` leaves out:

- premises for sale that were put in a rental section;
- containers, storage units, garages, warehouses and workshops;
- offices, unless the ad also offers them as a shop, café or similar and they aren't fitted out;
- premises fitted out for something else, with rooms, furniture, a reception and the like, and ready salons, clinics, saunas, kindergartens, car services and kitchens. A plain renovation is fine, and so are ready shops and cafés;
- a chair, desk or room in a business that is already working, such as a beauty salon or a clinic, also when only the ad's text says so;
- halls and event spaces by the hour or day.

When it is unclear, the ad is sent.

It keeps premises of 50 to 200 m² on the 1st floor or in a basement, with 21 kW or more. A size in the title counts as well as the site's field. The floor is read from the ad's text too, since sellers often leave a site's field wrong or empty. Listings that don't state the floor or the power are sent too, and say so.

| Site | Status |
| --- | --- |
| OLX | live, every run |
| Rieltor | live through LUN, because rieltor.ua blocks GitHub's servers |
| LUN | live, every run |
| BON | live, every run |
| Domik | live, every run |
| DOM.RIA | invented sample data, used only in tests and previews, until there is an API key |

## How it runs

Everything runs in GitHub Actions; nothing needs to be installed anywhere.

- **Monitor** checks the sites at 09:00, 12:00, 15:00, 18:00 and 21:00 Kyiv time (`check_hours` in `settings.toml`). GitHub starts scheduled runs late or not at all, so **Timer** also starts it every 30 minutes. A run ends within seconds when no check is due. You can also start a check by hand: Actions > Monitor > Run workflow.
- **Check** runs the tests on every pull request, prints some of what currently matches on the live sites, and tests the bot token. It posts nothing.
- **Filter check** runs the filter over the ads that Monitor saved and prints the result in its log: what is kept, what is left out and why, what changed since the last check, and which ads in the group would be left out now. It posts nothing. Start it by hand (Actions > Filter check > Run workflow), with a word to search for if you like. It also runs on every pull request, with that pull request's filter.

## Marking ads

React to an ad in the group, and Monitor saves the mark within about half an hour (from 09:00 to midnight; marks made at night are saved in the morning):

| Reaction | Meaning |
| --- | --- |
| 💩 | should be removed from the filter: ads like this shouldn't be posted |
| 👎 | dropped: the right kind of place, but not this one |
| 👀 | viewed |

To say why, reply to the ad with a minus and the reason, such as "- меблі, це офіс". That also marks it for removal, and works for ads posted before marks existed. If the message lists several ads, quote the one you mean. The bot answers the reply with 👌 when it is saved, or 🤔 when it can't tell which ad is meant. Reply with "+" to take your minus back; to take a reaction back, just remove it.

The marks change nothing by themselves. **Filter check** lists them, and so does `python -m latastate --marks --db <file>`, with the reasons and whether today's filter still keeps each ad. The bot has to be an admin of the group to see reactions. Marks and reasons are saved in this public repository, without names and contacts. Telegram keeps marks for 24 hours, so those made while Monitor is stopped for longer are lost.

## What is posted

Every matching ad is posted once, and again if its price changes by more than 2%. LUN shows only the newest 20 or so ads per area, so a new price on an older one there goes unnoticed. The first run, and the first one after a site or city is added, posts everything that is currently listed. The memory of what was posted is a SQLite file on the `state` branch; deleting the branch posts everything again. The file also keeps the text of every ad read in the last 30 days, without phone numbers and other contacts, for the filter check. Marked ads are kept for good.

If a site can't be read, the group gets one warning and the run is marked as failed.

## Setup

Add the bot token as a [repository secret](../../settings/secrets/actions/new) named `TELEGRAM_BOT_TOKEN`. Never put it in the code.

For the timer, create an [environment](../../settings/environments) named `timer` with a wait timer of 30 minutes. The first Monitor run starts it.

Filters, cities, the group and quiet hours are in [`settings.toml`](settings.toml).

## Development

Python 3.13, no dependencies apart from pytest for the tests.

```
python -m pytest
python -m latastate --preview
```
