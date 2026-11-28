<!--
CurseForge project text for Onward. Two parts:
  SUMMARY     -> the project's "Summary" field (one line, shown in search results)
  DESCRIPTION -> the "Description" field (set the editor to Markdown, paste everything below the line)
Images load from GitHub (gallery/web/ on main), so push gallery/web before pasting.
-->

SUMMARY:
Free leveling, class and profession guide for WoW Forever: pick any zone, follow the arrow, skip the quests that aren't worth it. 1-60 both factions, every class questline, 1-300 every profession.

---

![Onward: always know your next step](https://raw.githubusercontent.com/jghost7/Onward/main/gallery/web/01-hero.jpg)

# Onward

**A free leveling guide for World of Warcraft: Forever.** Onward tells you what to do next, points you there, and keeps up as you play: pick up these quests, kill these mobs, hand them in, take this flight.

### Why Onward

- **You choose the zone.** 101 zone guides, Alliance and Horde, 1 to 60. Play the zone you like; Onward recommends one from your level and quest log, and picks up mid-zone from what you've already done.
- **Routes built around towns.** Each guide starts at the zone's main quest hub, hands in and picks up everything in one pass through town, and works the zone in loops.
- **Your class quests too.** 119 class questline guides across all nine classes, and 1 to 300 in every profession.
- **Skip what isn't worth it.** Three quest modes, from every quest to the best XP per hour.
- **Built for the fight over tags.** A target button that finds the nearest untagged quest mob, a "come back later" when an area is crowded, and your real drop luck on every collect quest.
- **Plays nice with your group.** See everyone's progress on the current quest, Onward and Questie users alike.
- **Light and private.** No companion app, no account, and nothing leaves the game. Free and open source.

> **Still improving.** The routes are generated from quest data and not all of them have been played through yet. If a step turns up in a strange order, please report it (see *Reporting problems*).

## Every step, at a glance

![The step card](https://raw.githubusercontent.com/jghost7/Onward/main/gallery/web/02-card.jpg)

A compact panel built around the current step: what kind of step it is, where and how far, its objectives with progress bars, the quests you can do in the same spot, and what comes next. Every row is clickable: click a quest listed under *Also here*, *At this hub* or *On your way* to switch to it, or an upcoming step to jump ahead.

- **Quests done together:** quests in the same place are bundled, and everything you hand in or pick up in one town is grouped as a single stop.
- **What to kill, loot or click:** an objective that doesn't say where it comes from gets a line under it, e.g. *Kill: Gorishi Wasp, Gorishi Worker* or *Loot: Un'Goro Dirt Pile*.
- **On your way:** quests in your log whose mobs are along your route are listed, so you don't run past them.
- **Items to bring:** when a quest needs something bought or crafted, or an item in hand before you can start, the guide says so first, with a checklist.
- **Missing a prerequisite?** If a quest is locked behind one from another zone, Onward walks you through that quest first.
- **Drop rates, lucky or not:** each collect objective shows your drop rate per kill against the expected one, with a luck verdict and the kills you likely have left, e.g. *9/34 kills · 26% (avg 12%) · very lucky · ~9 kills left*. Expected rates come from **Questie** when it's installed; your own rate works without it. `/ow drops` lists them across your characters.
- **Quest hints:** tricky quests get a short hint (where in the sunken ship the charts are, which path leads up). Write your own with `/ow hint <text>` and share them with `/ow hints`. Hover the step to read the quest text.
- **Too crowded? Come back later.** When most of the quest's mobs around you are tagged by others, Onward offers to move on, reminds you when you're back in the area, and returns to it at the end of the guide (or `/ow later`, or the clock button on the step).
- **Changed your mind?** Back works through anything you skipped, marked done or put off, and a skipped step shows an Undo.

### Targeting and quest items

On kill and loot steps a crosshair appears next to the step. Click it, or **bind a key** (Key Bindings > AddOns > Onward), to target a living quest mob and put a skull on it. With enemy nameplates on, it skips mobs someone else has tagged. On steps where you talk to someone it becomes a speech bubble and targets that NPC, so you can find them in a crowd. When the quest has you use an item (fletch the bundles, throw the spear), a **quest item button** appears with its icon, count and cooldown. Prefer them on your bars? Options > Navigation > Detach buttons into dock puts them in a movable dock of action-sized buttons.

## Getting around

![The nav arrow and travel advice](https://raw.githubusercontent.com/jghost7/Onward/main/gallery/web/03-travel.jpg)

- **Nav arrow** with distance and arrival time. It turns green when you face your target, and on kill and loot steps points at the nearest mobs, not the middle of the area.
- **Travel planned from where you stand:** guides don't carry fixed "fly here" steps. Each step says where it is, and Onward works out the way there every time: on foot, by flight, by boat or zeppelin, or by hearthstone.
- **Flight advice by travel time:** Onward weighs running against flying at your own speed (on foot or mounted) and suggests a flight when it saves real time. It knows where mountains and coasts block the way, so it won't land you on the wrong side of a ridge. At the flight master it marks the destination on the flight map; turn on *Pick flight automatically* and it takes the flight for you (hold Shift to choose yourself).
- **Flight points you don't have yet:** it flies you to the nearest one you know and walks you the rest of the way, and tells you when a flight point you know isn't linked to the network yet.
- **Boats and zeppelins:** a step on the other continent sends you to the right dock first, flying you there when that's faster. Forever's own sea lanes are in: Powderfuse Port to Steamwheedle Port, and Stormwind Harbor and Southshore to Auberdine.
- **Hearthstone advice:** each guide says which inn to bind at, and the arrow says "Hearth to <town>" when that beats running or flying.
- **The way you came:** heading back to a quest giver, the arrow follows the path you walked out on (around cliffs, over bridges) instead of a straight line.
- **Back to your body:** after you die and release, the arrow leads your ghost to your corpse, then back to the guide.
- **Route on the world map:** a dotted line through the next stops, numbered, with flight legs marked. Map pin on the current step, and TomTom support.

## The right guide, picked for you

![The guide list](https://raw.githubusercontent.com/jghost7/Onward/main/gallery/web/04-picker.jpg)

- A new character starts straight on its starting zone's guide, with the arrow on the first quest giver.
- Later, the recommended guide follows your quest log, the zone you're in and your level. When the guide you're on stops fitting, the panel suggests a better one (`/ow suggest`).
- Installing on a character you've already played? Onward reads your quest history: finished quests are skipped, and quests you passed by are listed so you can go back for them, or not.
- Every open-world zone from 1 to 60, including the Forever zones **Riverglades, Zephras Isle, Mount Hyjal and Shen'dralas**. Wide zones are split into level bands, and each guide hands you on to the next. You're never recommended a guide above your level.
- The guide list has a search box (zone, title or level) and sorts itself into Recommended, In progress, Your level, Other zones and Completed.

### Skip the quests that aren't worth it

Choose how thorough you want to be in Options or with `/ow mode`:

- **All:** every quest in the zone.
- **Efficient** (default): leaves out clear time sinks, like long collection grinds for little XP. Keeps at least 85% of each zone's XP.
- **Fastest:** the best XP per hour. Keeps at least 60% of each zone's XP, so you move on sooner.

A quest that unlocks a worthwhile follow-up is always kept. Elite and dungeon quests are marked ("Elite: bring a group"); playing solo, hide them and their follow-ups with `/ow group hide`.

### Less clicking

Onward accepts the guide's quests and turns in finished ones (hold Shift at an NPC to pause). It never picks a quest reward for you, but it does mark the reward that sells for the most, with its price. That works with **DialogueUI** too.

### Tidy bags

`/ow clean` lists leftover items from quest chains you've finished, so you can delete them one click at a time. Nothing is ever deleted for you, and rewards, tradable items and anything a quest in your log still needs are left alone.

## Class questlines

A **Class** tab in the guide list (`/ow class`) with 119 questline guides across all nine classes and both factions: the classic class chains plus Forever's additions, such as Horde paladin, Alliance shaman, druid Cat Form and the rogue Ravenholdt chains. You only see your own class's guides, and they never get in the way of your leveling recommendations.

## Profession guides, 1 to 300

Every profession for both factions: Alchemy, Blacksmithing, Enchanting, Engineering, Leatherworking, Tailoring, Cooking, First Aid, Herbalism, Mining, Skinning and Fishing, plus **Lockpicking** for rogues. Open them with `/ow prof`.

- What to craft up to which skill, about how many times, and the mats for the rest of the run against what's in your bags and bank.
- The arrow takes you to the nearest trainer when it's time to train, and to the vendor for recipes you buy. Herbalism and Mining name the best zone for each skill band.
- Open your profession window once and Onward checks the plan against your real recipe colours: when the planned recipe has gone green, or you're out of mats, it suggests the best one you can make right now.
- Built from Forever's own game data, so Forever's recipes and changes are in: new low-level enchants, the Mount Hyjal tailoring patterns, the Imperial Plate path for Blacksmithing and more.

## Quest with your party

![Party progress](https://raw.githubusercontent.com/jghost7/Onward/main/gallery/web/06-party.jpg)

- See your party's progress on the current quest: who has it, how far along they are, who's ready to turn in.
- Works with party members running Onward, and with those running **Questie**.
- Optional pop-ups and party chat lines when someone finishes a quest.

## Make it yours

![Eight looks](https://raw.githubusercontent.com/jghost7/Onward/main/gallery/web/05-looks.jpg)

Frosted-glass panels in eight looks: **Onward** (the logo's teal and gold, the default), **Glass**, **Ellesmere** (with **EllesmereUI** installed it takes your EllesmereUI accent, panel colour and font), **Twilight**, **Alliance**, **Horde**, **Feywood** and **Neon** (Options > Appearance > Look). Pick any font, the game's own or any shared through SharedMedia. Small animations play once and never in combat: a sheen when a quest is ready, objectives ticking off, a glow when a guide is finished. Options are in four tabs (Questing, Navigation, Appearance, Party & Tools) with a live colour preview of every look: `/ow options`, the gear on the panel, or Esc > Options > AddOns.

## Commands

| Command | What it does |
|---|---|
| `/ow` | Show or hide the panel |
| `/ow guides` | Choose a guide |
| `/ow suggest` | Switch to the recommended guide |
| `/ow class` | Class questline guides for your class |
| `/ow prof` | Profession guides |
| `/ow options` | Options |
| `/ow mode all` / `efficient` / `fastest` | Which quests to include |
| `/ow group show` / `hide` | Elite and dungeon quests in the guides |
| `/ow later` | Come back to the current quest later |
| `/ow hint <text>` / `/ow hints` | Your own note on the current quest / list your notes to share |
| `/ow next` / `/ow prev` | Skip ahead or go back a step |
| `/ow arrow` | Show or hide the nav arrow |
| `/ow drops` | Your quest-item drop rates vs the expected ones |
| `/ow clean` | Review leftover items from finished quests |
| `/ow passing` | List, or stop listing, quests on your way |
| `/ow report <what went wrong>` | The current step as text, to paste into a bug report |
| `/ow reset` | Reset frame positions |

## Optional addons

None is required.

- **Questie:** more accurate quest locations, party progress and expected drop rates.
- **TomTom:** TomTom waypoints alongside Onward's own.
- **DialogueUI:** the best-selling quest reward is marked in its quest window too.
- **EllesmereUI:** the panel matches your EllesmereUI colours and font.
- **SharedMedia** (or any addon that shares fonts through it): more fonts to pick from.

## Reporting problems

Leave a comment, or open an issue on [GitHub](https://github.com/jghost7/Onward/issues), with:

- the text from `/ow report <what went wrong>`, typed on the step that's wrong: it has the guide, the step and where you were standing, and no character or realm name;
- what you expected and what happened;
- for errors, the full text from **BugSack** (install BugGrabber + BugSack to capture it).

## Support the addon

Onward is free and stays free. If it saved you some time and you'd like to say thanks, you can [buy me a coffee on Ko-fi](https://ko-fi.com/jghost7). Nothing is locked behind it.

## License and credits

Onward is free software under the **GPL-3.0** license. Quest, NPC and item locations come from the [Questie](https://github.com/Questie/Questie) database (GPL-3.0). Icons are from [Lucide](https://lucide.dev) (ISC). The routes are generated by Onward's own tools. Source code: [github.com/jghost7/Onward](https://github.com/jghost7/Onward).

*Gallery images are illustrations of Onward's panel over game scenery.*
