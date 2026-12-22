# Data source register (R2)

Checked 2026-12-22. Only documentation, terms, about and robots pages were read;
no data API was called and no dataset was downloaded. Pages were read through an
automated page reader, so re-read the exact wording before relying on it.

**No source is approved for use yet.** Being reachable, or having no rule against
automation, is not permission.

Status: **Pending** = permission or facts still needed. **Refused** = current terms
forbid the use we would need.

| Source | Data | Access | Terms found | Status |
|---|---|---|---|---|
| [gacha-data](https://gacha-data.com/terms) | Hero database: skills, elements, classes, awakenings, imprints | Documented API with key | Attribution required; no redistribution outside its terms; an application on the API needs the paid Pro tier | Pending |
| [Epic7RTAStats](https://www.epic7rtastats.com/tos) | RTA statistics, first/second pick, pairings, counters | No public API documented | "All original content is owned by Epic7RTAStats"; nothing on automation | Pending |
| [slendy.gg](https://www.slendy.gg/terms) | RTA statistics from public battle records, about daily | No public API documented (terms mention "its API") | "no automated scraping of the site or its API beyond normal use" | Pending |
| [E7 RTA Bot](https://e7rtabot.com/terms) | Draft predictions, hero statistics | No public API | Bans scripts, bots, scrapers, bulk collection and republishing | Refused |
| [Fribbels Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer) | `herodata.json`: hero stats | JSON download | No licence file found | Pending |
| [E7Baron](https://e7baron.com/) | Heroes, guides, news | No public API; robots.txt disallows `/api/` | No terms page (404) | Pending |
| [Epic7DB](https://epic7db.com/) | Heroes, tier lists, guides | No API found | No terms page (404) | Pending |
| [Smilegate / STOVE](https://epic7.onstove.com/en) | Original game data and artwork | No documented public API found | Terms text did not render | Pending |
| Epic7Tools | Unknown | Not identified; `epic7.tools` did not resolve | None read | Pending |

## Notes per source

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

**Smilegate / STOVE.** Both operation-policy pages showed only headers, so the
fan-content and asset rules are unread. `epic7.onstove.com/robots.txt` disallows
several automated crawlers, so we do not build a collector for that host without
written permission. Contact: Help_epic7@smilegate.com.

## Fribbels: optional, not a dependency

Owner decision, 2026-12-22: use Fribbels only if it provides something we truly
need and cannot reasonably handle ourselves. Nothing in the app depends on it.
No current need has been shown: drafting uses the player's own readiness marks,
not gear data. Reconsider only for a specific gap (for example skill data with no
other permitted source), and only with permission. Data connectors stay
replaceable, so it could be added later. No permission request is needed now.

## What this means

- Hero facts (M5): no approved source. The app stays in "data not ready".
- Statistics (M12): no approved source. Shown as unknown.
- Portraits: no permitted source found.
- Nothing may go into the public data repository today.

## Next actions

1. Send the requests below (you send them; I do not contact anyone).
2. Open the STOVE operation policy in your browser and share the fan-content and
   prohibited-conduct sections.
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

### Smilegate (Help_epic7@smilegate.com)

> Hello. I am building a free fan-made desktop draft assistant for Epic Seven
> Real-Time Arena. It takes manual input only and does not interact with the game
> client or account. Could you tell me:
> 1. Are such companion tools permitted?
> 2. May the app show hero names, skill descriptions and portraits? On what terms?
> 3. May it use statistics from your public hero record pages? Is there an
>    approved API or data feed?
>
> Thank you.
