# Data source register (R2)

Checked 2026-12-22 and 2026-12-23. The first check read only documentation, terms, about and
robots pages. Since 2026-12-23 the importer also reads the public files of the sources in use
below. Pages were read through an automated page reader, so re-read the exact wording before relying on it.

## Data policy (owner's decisions, 2026-12-23)
DRAFTIQᴱ⁷ is **private, non-commercial and for the owner's household only**. It should use the
fullest data that personal local use allows.

1. Each household PC collects its own copy, or gets a data pack from another household PC.
2. Hero data, pictures and statistics from others are never in the repository, the program
   or the installer, and are never published or given to anyone outside the household. An
   access key does not protect files inside a program.
3. A source is dropped only for a **specific** restriction on this use, which is named here.
   Then an alternative is found. A missing licence is recorded as what it is: neither
   permission nor prohibition. It is never described as permission.
4. No login, paywall, encryption or other barrier is bypassed, and requests stay few.
5. Every source is approved by name in the code (`APPROVED_SOURCES`) and recorded here. Data
   naming any other source is refused.
6. What the player supplies (own files, own pictures, own records) may always be used on
   their PC.

## Sources in use (terms read again on 2026-12-23)
This is a careful reading, not legal advice.

| Source | Used for | What its terms say | Specific restriction, and how it is met | Freshness |
|---|---|---|---|---|
| [Smilegate's official site](https://epic7.onstove.com/en/gg) | Who is playable, class, element, rarity, pictures; statistics later | [Terms](https://common.game.onstove.com/terms/index?gameType=EPIC7&termsType=1&langCode=en): personal, non-commercial use; no copying of the games; no "unauthorized process" that collects the platform's information | **Yes: automated collecting must not be unauthorized.** The site's robots.txt allows automated reading of its public pages. Only public files those pages load are read, slowly, without login, kept private. No player records are collected. This is a judgement, not a written permission; if Smilegate objects, it stops | List 2026-12-12 |
| [Fribbels Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer) | Stats, zodiac | No licence | None found | 2026-12-11 |
| [e7meta](https://github.com/Joordy18/e7meta), texts from [Epic7DB](https://epic7db.com/) | Skills, enhancements, effects, artifacts, equipment; latest balance notice; RTA statistics | No licence. Epic7DB claims copyright; its robots.txt allows all | None found | Each hero's texts are read once and can be several patches old (see Balance notices); statistics daily |
| [EpicSevenBuilds](https://github.com/Takasss/EpicSevenBuilds) | Imprints, current skill texts; awakening table (code) | MIT **for its code only**. Its [list of third-party material](https://github.com/Takasss/EpicSevenBuilds/blob/main/TERCEIROS.md) leaves game data and texts to their owners | None found | 2026-12-18 |
| [gacha.gg hero pages](https://www.gacha.gg/epic-seven/characters) | Every skill with all enhancements, before them, and after the third awakening | No terms page. The about and privacy pages name no restriction on this use (read 2026-12-25). robots.txt closes `/api/` and `*_rsc=` only | None found. No written permission: a judgement, as above. Each page once per PC, 4 seconds apart, stops for a day when refused and for good if they object | Agrees word for word with the publisher's notice of 2026-11-19 |
| [EXCOFF E7 Builder](https://github.com/EXCOFFee/EXCOFF-E7-Builder-and-Guides) | Skills of 2 heroes | MIT for the software; game content stays Smilegate's | None found | 2026-10-27 |
| [E7 Sidekick](https://github.com/tsukiyakii4uu/e7-e7-sidekick-resources) | Release dates, balance history, equipment, effects | MIT, (c) 2025 Travis Ma, for its files | None; the credit is shown | 2025-11-20 |
| [CeciliaBot files](https://github.com/CeciliaBot/CeciliaBot.github.io) | Zodiac check, release dates | No licence; **its API may not be used without permission** | API never used, only the public files | 2026-12-18 |
| [Meowtoko E7 Tool](https://github.com/Motokochi/Meowtoko-E7-Tool) | Skill texts of the 5 newest heroes | Declares itself "UNLICENSED": it grants no rights | No ban on private reading found. Used last, and only until another source has these heroes | 2026-12-19 |
| [Steam's public news service](https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=5019180&count=100&maxlength=0) | The publisher's own update notices: what a balance patch changed, since October 2026 | Posts are Smilegate's. Use of the service falls under [Valve's Web API terms](https://steamcommunity.com/dev/apiterms), not read for this entry | None found. One request a day at most, no key, no login; kept private | Within a day of a notice |
| [E7Baron](https://e7baron.com/credits), news pages only | The six older notices, 2025-11-20 to 2026-09-17, mirrored from the publisher | Names no terms and no restriction on this use, which is no permission. robots.txt allows `/news`, closes `/api/` | None found. Six pages, each once per PC, 5 seconds apart; `/api/` never. Stops if they object | Fixed list; later patches come from Steam |

| Not used | Specific restriction or reason |
|---|---|
| [Epic7Tools](https://epic7tools.dev/legal/terms/) | Forbids copying into an app |
| [E7 RTA Bot](https://e7rtabot.com/terms) | Forbids bulk collection and training on its output |
| [slendy.gg](https://www.slendy.gg/terms) | "no automated scraping of the site or its API beyond normal use" |
| [Epic Seven Asset Ripper](https://github.com/CeciliaBot/EpicSevenAssetRipper), [e7codex](https://github.com/Aikiooo/e7codex) tools | They unpack or decrypt game files; Smilegate's terms forbid reverse engineering |
| [gacha-data](https://gacha-data.com/terms) | An application needs the paid plan. Fewer heroes than we have |
| [Epic7RTAStats](https://www.epic7rtastats.com/tos), [E7GW](https://e7gw.xyz/) | Nothing forbidden was found, but no data access is offered; E7GW closes `/api/` to robots |

## Balance notices (decided and checked 2026-12-24)
The skill text sources read a hero once. On 2026-12-24, 53 heroes held at least one text from
before a balance change, although every file was freshly fetched. The publisher's notices say
for each change what a text was and what it became, so each PC applies them to the joined data
(`ingest/patches.py`).

- A text gets the new wording only where it still says what the patch took away and nothing of
  what it added. Where it says neither clearly it is kept and marked "please check in the game".
- The notices' texts are read on each PC and kept in its import cache, so that nothing goes
  back when a source drops an old post. They are never in the repository or the program.
- A notice in an unknown form is not used at all, and the update says so.
- Smilegate's own notice pages on STOVE refused automated reading, so they are not used.

Limits: notices before 2025-11-20 are not read; new exclusive equipment and imprint changes are
not applied; skill tree bonuses are only marked; the texts are those for a fully enhanced skill.
The mirror was compared with no second copy of the older notices.

## Skill texts as in World Arena (hero pages)

Everybody in World Arena brings heroes fully awakened with all skills enhanced (owner, 2026-12-25). Our collections
mixed texts before and after enhancements, some from before a balance change, and none had the form after the third
awakening. gacha.gg has one page for each of the 394 heroes with all three forms.

- **Asked for:** the list of pages and each hero's page, nothing else. 395 requests for each PC, packed about 40 KB each, 16 MB
  in all. One at a time, 4 seconds apart, in the background, own geared heroes first, then the most picked. After a restart it goes
  on where it was. All pages take about 27 minutes with the app open; 60 own heroes about 4.
- **Again** only after 60 days, or when a notice of the publisher names the hero.
- **Refused** (401, 403, 429, 503), or three pages in a row in another shape: a day's pause. No connection: an hour. Nothing waits
  for it, and what is known stays in use.
- **Kept:** what the page says, as a small file in the import cache. Not the page itself.
- **Joining** (`ingest/forms.py`): the last form, awakened or else with all enhancements, becomes the text, the cooldown and the Soulburn. The
  page wins over the older collections: of 1,182 texts 695 were alike; where they differ, those looked at had the newer wording
  on the page. The publisher's notices come after it, each form with its own rows. A page read after a notice is changed only if it
  plainly still says the old. Doubts of the older collections about a text fall away with it.
- **Left out by the pages:** how often some passives can happen ("once every 3 turns"). For 42 skills it is taken from the older text, if that is
  about the same skill, put behind the sentence it followed there, and named in the hero's notes.
- `updates/skilltexts.py` collects, `HeroChannel.find_texts` joins from the files that are here, without asking anybody.

## Usual builds and Speed

- The same source and host as the statistics of the leagues, and the same judgement (see the first row of
  the table): the public page of one hero loads this answer, without a login, and robots.txt of the host allows it.
  No player is in it.
- 30 heroes and one list of seasons a day at most on each PC, 3 seconds apart, only for the player's league.
  The day's number is kept in the files, so asking by hand does not raise it. What the figures mean:
  [statistics.md](statistics.md).
- While it was built, fewer than 60 requests were made, and the answers stayed outside the repository.
- One sign in `coach/builds.py` ("fast behind an opener") is our own short wording of a public guide, with its address and
  the day it was read. It is shown as "maybe" and counts nothing.

## Time of the figures, and the News page (0.12)

- Smilegate's `regDate` is kept with its time of day and shown as written. It names no time zone,
  so none is assumed and nothing is converted.
- No new source or host. A further look on the same day asks Smilegate only: the list of seasons
  and one league; the other leagues only if that league's time moved. That is two requests
  unless there is something new, at most three such looks a day, and none once three looks in a
  row showed the same time. After a week of once a day, the day is watched once more. A look by
  hand asks everything, as before.
- The News page reads the Steam answer that is already kept for the balance changes and asks
  nothing itself. It shows the post's title, day and address, and our own reading (names of
  heroes, seasons and Warfare Rules). The text of a post is never shown or stored again, and only
  https addresses of store.steampowered.com, steamstore-a.akamaihd.net and steamcommunity.com
  can be opened.

## Publisher's rules (read 2026-12-23)

Read in a browser from STOVE's own pages. This is a reading, not legal advice.

| Document | What it says | Effect |
|---|---|---|
| [Secondary Creation Guidelines](https://common.game.onstove.com/terms/preview?gameType=EPIC7&termsType=16&langCode=en), effective 2026-02-19 | Secondary creations "may be freely posted or distributed". "Using Original Content as-is, or making simple modifications" is not a secondary creation. Official trademarks and logos need prior permission | Unmodified or resized portraits are **not** covered. Whether an app is covered is not said |
| [Operation Policy](https://common.game.onstove.com/terms/index?gameType=EPIC7&termsType=3&langCode=en) 6.1.7, newest version listed 2026-11-05 | "All programs and applications that are not officially provided or approved by the company may be considered as unauthorized programs." | A **risk for any companion app**, this one included, although it never touches the game. Ask for approval before release |
| [Terms of Service](https://common.game.onstove.com/terms/index?gameType=EPIC7&termsType=1&langCode=en), newest version listed 2022-12-29 | Personal, non-commercial licence; no copying or derivative works "except as expressly permitted"; no unauthorized process that "mines" platform information | Collecting data from STOVE or game files needs permission |

## Coverage (checked record by record, 2026-12-23)

Smilegate's list has 396 entries. Three are one hero, Mercedes, under three codes, so
there are **394 playable heroes**.

| Reference | Entries | Why it differs |
|---|---|---|
| Fribbels | 396 | The same 394, plus 2 monsters (Mighty Scout, Wild Angara) |
| CeciliaBot | 397 | The same 394, plus 3 unreleased (Azure Blood Dancer Ravi, Acolyte of the End Kayron, Scythe of Illusion Sigret) |
| Epic7Tools, E7Baron | 394 | Count only |
| E7GW | 396 | Count only |
| gacha-data | 330 | Count only; its page is from October and has no Aether |

Class, element and rarity agree for all 394 between Smilegate and Fribbels. Names
differ once, by an apostrophe. Aether is an element, added in December 2026 with Psyche.

| Field | Known | Gaps |
|---|---|---|
| Name, class, element, rarity, zodiac, stats, awakenings, icon, portrait | 394 | |
| Skill descriptions | 394 | See the check below. With all enhancements and after the third awakening from the hero pages, see "Skill texts as in World Arena" |
| Skill names | 393 | Nil, until the publisher's guide lists it |
| Cooldowns, soulburn, enhancements | 387 | The 5 newest heroes, Lisette and Renoa |
| Skill tree bonuses | All 27 specialty changes | From November 2025 |
| Imprints | 393 | Mei Lin |
| Release dates | 368 | 26, mostly heroes from launch |
| Exclusive equipment | 143 heroes | About 26 have only the stat. "None listed" does not prove a hero has none |
| Artifacts | 290 | 17 have no effect text |

24 disagreements remain, 18 about zodiac signs and 6 about release dates. One is
settled by the publisher: Death Dealer Ray changed from Cancer to Scorpio on
2026-11-19.

**Skill texts.** (Before the balance notices above.) Epic7DB's texts proved partly out of date, so all 1,182 were compared
with a newer collection that has no hero names, by the same rules for every hero:

| Result | Skills |
|---|---|
| Both agree | 680 |
| Brought up to date | 232 |
| Differ, but the match is not certain: kept, with a note to check in the game | 38 |
| Only one source | 232 |

A text is replaced only if each is the other's best match by a clear margin, it is very
similar or a third source supports it, and that source does not point to another hero.
Checked afterwards: none of the 224 updated texts that E7 Sidekick also covers is closer
to another hero, and EXCOFF's October texts agree with the update in 20 of 21 cases.
Numbers that rise with enhancement still come from the older text.

Not collected: skill multipliers, and balance history before 2024-09.

## Earlier notes per source

Written before the decision above; kept for reference.

**gacha-data.** The most complete documented option for hero facts found so far.
Free tier: 10 requests per minute, 200 per day, about 24 hours behind, for
"evaluation and light personal, non-commercial use with attribution". The terms
say "running a bot, application or production service on the API requires Pro"
(reported as USD 3.99 per month, not read verbatim). Redistribution is not
allowed beyond the terms, so this would be a direct-provider connector, never a
public package. Portraits are not mentioned in the API documentation. Accuracy of
the data is unverified. It states it is not affiliated with any publisher, so its
permission does not cover Smilegate's rights. Contact: contact@gacha-data.com.

**Epic7RTAStats.** Says its data comes from Smilegate's hero analysis and match
history website. Contact: Discord `zhaux` or Reddit `u/Zhaux`.

**slendy.gg.** Says its data comes from Smilegate's public game record service
(STOVE). Contact: the Discord server linked on the site.

**E7 RTA Bot.** Also offers no licence for model output. Use only with written
permission (support@e7rtabot.com).

**Fribbels.** Another project [reported](https://github.com/fribbels/Fribbels-Epic-7-Optimizer/issues/266)
receiving permission on Discord. That is second-hand and does not cover us. The
optimizer is in maintenance mode, though new units are still added.

**Smilegate / STOVE.** Read again on 2026-12-24: `epic7.onstove.com/robots.txt` closes the site to
several AI training crawlers, by name, and allows its public pages to everyone else.
`e7api.onstove.com/robots.txt`, the host the public hero analysis loads its figures from, allows
everything. Each PC therefore reads the few files that page itself loads, slowly and without a
login. There is no crawler and no written permission; see the table above for the judgement and its
limit. For publishing anything, permission would be needed. Contact: Help_epic7@smilegate.com.

## CeciliaBot / E7Tools (checked 2026-12-23)

Read from three public repositories by listing files and opening a few text and
data files. The API was not called, no image was downloaded, and the temporary
copy was deleted afterwards.

Confidence: **High** = seen directly in their files. **Medium** = inferred.
**Unknown** = nothing found.

| Finding | Confidence |
|---|---|
| [ceciliabot.github.io](https://github.com/CeciliaBot/CeciliaBot.github.io) is the built website; [E7Tools](https://github.com/CeciliaBot/E7Tools) is its source, last commit April 2023, so older than the live site | High |
| `data/HeroDatabase.json`: 397 entries with game ID, URL ID, name, rarity, element, class, sex, zodiac and tags. Last repository commit 2026-12-18 | High |
| That file has no skills, awakenings, stats or imprints | High |
| The built site calls `cecilia-bot-api.vercel.app`; it may supply skills and stats | Medium |
| Also in `data/`: skins (64 heroes), artifacts, camping values, event timelines including balance and specialty changes | High |
| [E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp) holds images: hero faces, skills, artifacts, buffs and more. Last commit 2026-12-10 | High |
| All 397 listed heroes have face files in three sizes, named by game ID | High (file names only; images not viewed, so correctness is unverified) |
| Versions have their own IDs (for example Ras `c1001`, Adventurer Ras `c5001`, Cecilia `c1002`, Fallen Cecilia `c2002`); skins use suffixes such as `c1002_s01` | High |
| The images and IDs come from the game's own files | Medium (naming; no origin statement found) |
| Where the hero list comes from and how it is updated | Unknown |

**Licence and permission.** No LICENSE or COPYING file in any of the three
repositories, and `package.json` marks the source private. With no licence,
public visibility grants no right to copy or redistribute. The built site prints
"DO NOT USE / COPY THE CECILIABOT API WITHOUT PERMISSION". No attribution or
redistribution terms were found. **Nothing may be used or copied yet.** Their
permission could not license Smilegate's artwork.

**Compared with the other sources.**

| Need | CeciliaBot | gacha-data | Fribbels | Smilegate |
|---|---|---|---|---|
| Hero list, element, class | Yes | Yes | Hero stats file | Original owner |
| Skills, awakenings | Not in the files read | Documented API | Partial, unverified | Original owner |
| Portraits | Yes | Not in API documentation | Not confirmed | Original owner |
| Documented, permitted route | No | Yes, paid Pro tier for apps | No | None found |
| RTA statistics | None found | No | No | Public record pages, terms unread |

**Recommendation.** CeciliaBot is not a complete hero database for this app: no
skills or awakenings in its files, and no permission. No alternative is approved
either. Ask Smilegate about artwork first, since that decides portraits whatever
the host. Then ask gacha-data about hero facts, and CeciliaBot about using its
images and hero list.

## Artwork sources (checked 2026-12-23)

| Source | What was found | Use possible now |
|---|---|---|
| [Smilegate media gallery](https://newsroom.smilegate.com/en/main/multigallery.html) | "may be used freely with proper credit to Smilegate". The [Epic Seven page](https://newsroom.smilegate.com/en/main/multigallery_epicseven.html) showed 30 illustrations and wallpapers, naming about 14 heroes; more may sit behind "View more". No unit portraits identified | Partial (see policy) |
| [Smilegate newsroom policy](https://newsroom.smilegate.com/bbs/content.php?co_id=rule) (Korean, translated by us) | Materials, including pictures: non-commercial and personal use only, credit required, no modification, no commercial use. Redistribution not addressed. Company names and logos need prior permission | Personal use of unmodified images; **no** packaging or publishing. Whether resizing or cropping counts as modification is unknown |
| [Game licence agreement](https://store.steampowered.com/eula/5019180_eula_0) (linked from the Steam listing; the text does not name the game) | Smilegate owns the artwork; bans copying and reverse engineering beyond what it allows | Taking images from game files is ruled out |
| [E7 Codex](https://e7codex.com/) | Fan archive rebuilt from game files; no licence | No |
| Fandom wikis | Pages did not load. A wiki's text licence would not grant Smilegate's artwork | Unknown |
| STOVE community, smilegate.com, Steam listing | No grant found; one page did not render, the others reserve rights | No |

The gallery is the only source found with any stated permission from the artwork's
owner. It cannot supply a portrait for every hero. The requests below remain the
route to a complete set.

## Fribbels: optional, not a dependency

Owner decision, 2026-12-22: use Fribbels only if it provides something we truly
need and cannot reasonably handle ourselves. Nothing in the app depends on it.
No current need has been shown: drafting uses the player's own readiness marks,
not gear data. Reconsider only for a specific gap (for example skill data with no
other permitted source), and only with permission. Data connectors stay
replaceable, so it could be added later. No permission request is needed now.

## Next actions

1. Optional: the requests below would turn a missing licence into a clear yes.
2. Start with Smilegate: its answer decides portraits, app approval and records.
3. Record every reply here with date, scope and conditions.

## Draft permission requests

### Data providers (gacha-data, Epic7RTAStats, slendy.gg)

> Hello. I am building a free Windows desktop app that helps players draft in
> Epic Seven Real-Time Arena. Input is manual; it does not automate the game.
> May I use your data in it? Specifically:
> 1. Which data may the app use, and how should it get it (API, download, feed)?
> 2. May the app fetch it directly and keep an offline copy? For how long?
> 3. May I republish it in signed update files in a public repository?
> 4. How should I credit you, and what request limits apply?
> 5. If other people use the app, does each need their own key or subscription?
>
> If the answer to any of these is no, I will not use the data that way. Thank you.

### CeciliaBot (open an issue on the E7Tools repository)

> Hello. I am building a free Windows desktop draft assistant for Epic Seven
> Real-Time Arena. May I use your hero list and hero images? Specifically:
> 1. May the app, or an automated job, check for and download updates (about
>    every 6 hours) and keep an offline copy?
> 2. May I redistribute them in update files, or must the app fetch from you?
> 3. Which files or endpoints may it use, how often, and how should I credit you?
> 4. Where do the data and images come from, and do you have Smilegate's
>    permission to share them?
>
> Without a clear yes I will not use them. Thank you.

### Smilegate (Help_epic7@smilegate.com)

> Hello. I am building a free fan-made desktop draft assistant for Epic Seven
> Real-Time Arena. It takes manual input only and does not interact with the game
> client or account. Could you tell me:
> 1. Your operation policy (6.1.7) says programs not approved by the company may be
>    considered unauthorized. Is this app permitted, or can you approve it? Do your
>    Secondary Creation Guidelines cover it?
> 2. May the app show hero names, skill descriptions and unit portraits for every
>    hero? May it download them automatically, keep an offline copy, resize them
>    and redistribute them in free update files? Do your newsroom's "used freely
>    with proper credit" images include such use?
> 3. May it use match records and statistics from your public record pages,
>    including top players' drafts, and learn from them? Is there an approved API,
>    data feed or licence?
> 4. May the app's name end in "E⁷"?
>
> Thank you.

## Common nicknames of heroes (F56, read 2026-12-25)
`knowledge/nicknames.json`, 114 nicknames for 84 heroes. Our own selection of single words, not a copy of a list: a nickname is in it if two sources agree, or if its
letters stand in the hero's own name in the same order. Joke names with one source stay out, and so do insults. Names of one word
are no artwork and no text of others; each entry names where it was read.

| Source | Used for | Licence |
|---|---|---|
| [e7calc-beta](https://github.com/tyopoyt/e7calc-beta), [Briar Bot](https://github.com/ahdmuh/briar-bot), [EpicSevenBuilds](https://github.com/Takasss/EpicSevenBuilds) | Opened and read: which short names these tools accept for a hero | Not looked up |
| TV Tropes, fan nicknames | Second source only, as a search result shows it; the page refuses automated reading and was left alone | – |

A tool accepting a name does not prove how many players say it. What the player types in as an own nickname always comes first.
