# User manual

[한국어](MANUAL.md) · **English** · [← README](../README.en.md)

1. [Install and run](#1-install-and-run)
2. [Reading the panel](#2-reading-the-panel)
3. [Auto-advancing guide](#3-auto-advancing-guide)
4. [Boss fights](#4-boss-fights)
5. [Permanent rewards and quest passives](#5-permanent-rewards-and-quest-passives)
6. [Split timer](#6-split-timer)
7. [Item compare](#7-item-compare) · [Price check](#price-check)
8. [Gem guide](#8-gem-guide)
9. [Vendor regex](#9-vendor-regex)
10. [Endgame log](#10-endgame-log)
11. [Exports and updates](#11-exports-and-updates)
12. [Language](#12-language)
13. [Hotkeys and menu](#13-hotkeys-and-menu)
14. [Files](#14-files)
15. [Troubleshooting](#15-troubleshooting)

---

## 1. Install and run

- Windows 10/11. Install with `poe2-saegida-setup-*.exe`, or unzip the portable zip, keep the folder together and run `poe2-saegida.exe`.
- Set the game to **Windowed Fullscreen** (borderless) so the overlay can draw on top.
- The log file is found automatically: Steam/GGG `…\Path of Exile 2\logs\Client.txt`, Kakao `C:\Daum Games\Path of Exile2\logs\KakaoClient.txt`.
  Installed elsewhere? Right-click → **Choose log file…**.
- While the game is closed it shows "Waiting for PoE2" and picks up again when you log in.
- Default position is the top-left of the game window, under the buff icons. Drag the panel to move it; Right-click → **Reset position** to put it back.

## 2. Reading the panel

![Panel](images/tools_en.png)

| Line | Meaning |
|---|---|
| First line | Character name and level. `(guess)` until the name appears in the log |
| Second line | Class and ascension stage (`Asc 4`), total deaths `☠` |
| Third line | League and mode (Softcore / Hardcore / SSF) |
| Right side | Act and guide step (`Act 1 5/126`) |
| ⏱ | Time in this act, PB difference, total play time |
| 📍 | Area, area level (orange = 3+ above you) and **XP efficiency** (if below 100%, the `best` area level range) |
| Card | The current step: area, what to do, ◆ progress (obelisks 2/3 …), ⚔/✓ boss, 🎁 rewards here, 🧭 layout tip |
| 💎 | Next gem for your level (if a build is linked) |
| Below | The next step and the areas after it |
| 🛡 | Gear registration progress (`🛡 Gear registered 7/9 · left: Gloves`) or low resistances (`🛡 Low res Fire 51`) — only for characters with registered gear |
| 🏆 | Permanent rewards n/15 · quest passives n/20 (as of 1.0) · number of rewards left in this act (names under 🏆 / `Ctrl+Alt+R`) |

The top-right corner always shows `🔒` click-through or `🖱` interactive (`Ctrl+Alt+T` toggles). While interactive, a button row at the top has `◀ ▶` step, `🏆` rewards & splits, `💎` gem card, `🛡` gear check and `⚙` full menu.

## 3. Auto-advancing guide

- **Which character**: the log does not name the character you log in with. Right after login the overlay **guesses** from the areas you enter (`(guess)`) and **confirms** on the first line with your name (level-up, reward, death). To pick manually: Right-click → **Character**.
- **New character**: starting in The Riverbank counts as a new character and shows a mode picker (Softcore / Hardcore / SSF / HC SSF). The name is known at level 2, and the game saves the build you chose only when you go back to character select. To see the 💎 card right away, pick one in Right-click → Build (a choice made at level 1 carries over). If you remake a deleted character with the same name, the old record is kept under a separate name.
- **When a step advances**
  - Entering the area of a later step moves there, even if you skipped steps.
  - A town only counts when **the very next step is that town** — quick restock visits are ignored.
  - A step with a boss **does not advance on a town visit until the boss is dead**.
  - Going somewhere off the guide order shows `off the guide route` on the 📍 line; it continues once you are back on track.
  - An area of an act the guide does not have yet (1.0's acts 5–6 etc.) shows `Act 5 area — not in the guide yet` and your step stays put.
- If it gets it wrong, fix it with `Ctrl+Alt+→ / ←` (or `◀ ▶`).

### Guide files

Pick one under Right-click → **Guide**.
- **Standard (all rewards)**: `guides/default_en.csv` / `default_ko.csv` (matching the screen language)
- **Speedrun**: `guides/speedrun_en.csv` / `speedrun_ko.csv`. Main quests plus the permanent rewards on the way (passive points, spirit, resistances); side content that only gives gems or currency (Molten Vault, ...) and the time-consuming Whakapanu shark are skipped. Tips from the reference run (GuyThatDies, 3:46 on patch 0.5) are in the steps (respawn at checkpoint to skip dialogue, which monsters drop the relics, ...), and each act end shows its cumulative time. Interludes go 3 → 2 → 1. Detours outside the guide are fine; it catches up when you enter the next area.
- **Choose guide CSV…**: your own file

Format: `id,area_name,quest` (`id` = the area code from the log, lower case). Edits are picked up automatically. Wrap a word in 「 」 to highlight it.

## 4. Boss fights

![Compact mode in a boss fight](images/boss_compact_en.png)

- When the boss speaks: `⚔ fighting`; phase lines show `Phase 2` etc.; a kill line or **leaving the area alive** gives `✓ killed`; dying gives `☠ died`.
- During a fight the panel shrinks to **one line**, and a `Tab→minimap` hint shows for 3 seconds when it starts (it never presses keys for you). Both can be turned off in the menu.
- Taunts right after you die ("What a sweet scream…") do not restart the fight.
- Bosses without a kill line go back to the full panel **30 seconds after their last line** (the kill itself is still recorded when you leave the area). To see it right away, **click the one-line panel** or press `Ctrl+Alt+X` — it stays expanded in that area.
- **English client**: boss names and progress / phase / kill lines were taken from a full English playthrough (0.2.2). A few bosses never speak; those count as killed when you leave the area alive, as in Korean.

## 5. Permanent rewards and quest passives

![Rewards and splits](images/rewards_en.png)

- The 15 **permanent campaign rewards** (resistances, spirit, life …) are ticked from the log's "You have received …" lines.
- Choice rewards get a short suggestion: `🎁 3 tattoos: +5% resistances or +5 attributes · pick: Attributes`.
- **Quest passives +2** (12 sources such as Books of Specialisation) show as 🎁 on their step and become `✓ quest passives +2 received`. Using a book in town still counts for the area you just came from.
- `Ctrl+Alt+R` (or 🏆): rewards per act (finished acts fold into one line), splits and pinnacle boss records.

## 6. Split timer

- Play time = time between log lines, minus AFK, logouts/restarts and gaps over 30 minutes.
- A split starts the **first time you enter a non-town area** of that act or interlude. Entering **the Ziggurat Refuge** ends the campaign.
- PB = the fastest time for that split among **other characters** in the same log. Splits under 10 minutes and campaigns under 3 hours (test characters) are ignored.
- The panel shows only the difference, like `(PB +2:03)`; PB times are in `Ctrl+Alt+R`. PB comparison is off by default (menu).

## 7. Item compare

![Item compare](images/item_compare_en.png)

- Hover a piece of gear in game and press `Ctrl+C` → compared with what you wear in that slot: `▲ better / ▼ worse / ≈ similar` plus the differences.
- **🧩 Build wants**: the compare card shows which of the mods your build recommends for that slot the item has (`✓`) or lacks (`✗`). It checks only that a mod is present, not its value. `+N more` are mods it cannot check or incidental ones such as attributes and mana. It needs a build file that includes gear, or a build added from a Maxroll link (re-add Maxroll builds registered in 0.2.4 or earlier).
- **Saving what you wear**: `Ctrl+C` twice quickly on the equipped item (or `Ctrl+Alt+E`). The first armour or jewellery you copy outside town is saved automatically (weapons and shields only when copied twice).
- **Rings** have two slots: a saved ring goes to the weaker slot; double-copy again to move it to the other one. Comparisons are shown against both rings.
- **Weapons, shields and foci** share two slots: **main hand / off hand**.
  - A one-handed weapon is saved to the main hand; if you dual wield, double-copy again to move it to the off hand. Comparisons use the weaker hand and show both.
  - Saving a two-handed weapon clears the off hand. When you compare a two-hander, the off-hand item you would lose is shown with ⚠.
  - If you hold two-handers in one hand (Giant's Blood etc.), register the off-hand two-hander or shield again; from then on two-handers are compared like one-handers.
  - Wands, sceptres and staves share the same slots, so they are compared with each other.
- Weapons are judged by DPS (physical / elemental / attack speed / crit), caster weapons by spell damage, damage-type increases, cast speed and skill levels, armour and jewellery by life, resistances (1% = 3 life), movement speed (1% = 5 life), attributes (1 = 1 life), added damage, defences, spirit and skill levels.
- **Build type**: with an attack weapon (bow, spear, ...) in the main hand, attack speed and elemental damage increases count and spell damage / cast speed are ignored; with a wand, sceptre or staff it is treated as a caster. Flat evasion, armour and energy shield on rings, amulets and belts count too.
- Saved items survive a game language change. Quest items, flasks and charms are never used as a baseline.
- `Ctrl+C` on an uncut gem → what to make from it for your build.

### Price check

![Price check](images/price_check_en.png)

- `Ctrl+C` an item, then **`Ctrl+V` within 2 seconds** → a trade price card (hold `Ctrl`, tap C → V). Works anywhere.
  - `Ctrl+V` is only taken for those 2 seconds, so pasting into search boxes works as usual. If another program uses it: `Ctrl+B` → `Ctrl+G`.
  - `Ctrl+C` alone never contacts the trade site.
- The card, top to bottom:
  - Header: `💰 Price · league · mode` (e.g. `Forbidden Rites · Hardcore`). SSF has no trade site, so SSF characters see the matching trade league, marked `(trade league prices)`. Top right: **↺** reset filters (only after a change), **↗** open on the trade site, **✕** close.
  - Item name → **lowest · middle price** (large, real currency plus `≈ ex`) → a bait warning (lowest under 1/4 of the middle) → `N listed · cheapest 10: a~b ex`.
  - Below the line, the filters; at the bottom one line with `Instant buyout only · Last week · Rarity · Corrupted`.
- **Click filters on the card to toggle them (☑/☐) and use the mouse wheel to change values** (movement speed by 5, everything else by 1 — 0.1 below 1; changed values in yellow, top-right **↺** resets). Two-value modifiers like `Adds 1 to 18` are compared by their average (9.5) on the trade site. After changing several, **🔍 Search again with these filters** searches once. Filters are never widened automatically.
  - If the trade site rejects a search for having too many filters, or the search fails, the filter list stays on the card. Turn off a few less important ones and press **🔍 Search again with these filters**.
  - Rare / magic gear: total life, resistances, movement speed and attributes (yours or better), skill levels and speed, armour, evasion and energy shield on armour pieces (at 20% quality, as the trade site compares them; the wheel moves by 10), DPS for weapons, and while levelling only what you can wear now.
  - Normal / magic gear: the base type (plus item level for normal) — crafting bases.
  - Uniques: by name; rolls are off, and when turned on they ask for your roll or better.
  - Gems: name + level + quality. Waystones and tablets: tier + modifiers.
  - Currency, runes, soul cores and the like: 1 each ≈ ex from poe.ninja. The trade site exchange needs a login, so open it yourself with ↗.
  - `Instant buyout only` (off: direct trade too), `Last week` (off: any time).
  - Wear level (on while levelling), item level and sockets (off; turn on and use the wheel), corrupted (click: any → no → only; corrupted items start at only).
  - Rarity (non-unique gear; click: any non-unique → normal only → magic only → rare only). Magic items start at magic only, everything else at any non-unique.
- Exalted equivalents come from poe.ninja (every 30 minutes), or the exchange median when missing.
- The trade site's rate limits are respected: if a wait would be needed, nothing is sent and "try again in N s" is shown. The same search is not sent again for 5 minutes.
- The card closes with **✕**, when you copy another item, or after a minute. Right-click menu → **💰 Show the last price check again**.
- With the English client on the Kakao server, names are translated to Korean for the search.

### 🛡 Gear check

- Registered worn gear + permanent rewards − the campaign resistance penalty (act 2 −10% … endgame −60%) gives your elemental resistances, life and defences. You never type resistances in.
- 🛡 at the panel's top right or Right-click → `🛡 Gear check`. It opens once per act on your first town visit.
- **View saved gear**: hover a slot icon or weapon name to see the item, or click it to open it in the card.
- **Remove**: **[Remove]** under the opened item, then **[Undo]** if it was a mistake.
- **Weapon sets**: 2 by default, 3 with the ascendancy node that grants a third set (read from the log). A weapon copied twice goes to the set that already has that type, then one missing its pair, then an empty one; if all are full it replaces the weapon in the selected set. Only the set in brackets, like `[Set 1]`, counts towards the totals; click another set to switch. The log does not say which set you hold, so this is not automatic. Wrong set? Click the weapon → **[to set 2]**.
- **Panel line**: until every slot is registered it shows `🛡 Gear registered 7/9 · left: Gloves · Ring 2`; after that, only when a resistance is below 75%: `🛡 Low res Fire 51 · Lightning 38`.
  - It turns a stronger colour when a boss is near, and the one-line boss panel also gets the low resistances.
  - Turn it off with Right-click → **Show low resistances on the panel**.
- **Act boss check**: when an act's final boss is close (its area, the step before it, or up to three steps ahead while you are in town), that line becomes `⚔ Boss check: Tavakai · Lv 50 (area 53) · Lightning 38 · Chaos -20`. Orange means the area is 3+ levels above you or a resistance is short. It goes away after the kill; turn it off with Right-click → **Act boss check**.
  - 1.0 does not log resistance rewards, so they are not in the total. If you took them, your real resistances can be higher than shown.
- Each time you register gear the card lists the slots left; once all are in, it says `resistance totals are complete`.
- 1.0's new acts (5–6) are marked `(guess)`: their resistance penalty has not been checked against the character sheet yet.

## 8. Gem guide

![Gem card](images/gem_card_en.png)

- Reads the in-game **Build Planner** (`Documents\My Games\Path of Exile 2\BuildPlanner\*.build`). Link a build to your character in game and it follows automatically, or pick one with Right-click → **Build (gem guide)**.
- If the build is split into act files (`Name 01. Act 1-2`, `Name 02. Act 3` …), the file for your current act is used.
- **🔗 Add a build from a Maxroll link**: Right-click → Build (gem guide), then paste a planner link. Gems and passives go into the Build Planner per profile level (`Name 01. Lv 1-35` …). Steps split by level inside a guide (`Level 14+`) become their own stages. Only the link you paste is fetched.
- **🎓 Ascendancy plan**: the 💎 card shows how many of the build's planned ascendancy nodes you have and which are left. Builds added from Maxroll also show the next node (▶); other builds carry no order, so only the remaining list is shown. Taken nodes come from the game log. Nodes for one weapon set only are marked like `(set 2)`.
- **Add downloaded build zips**: when a zip from a build site's **Download Build File** (Mobalytics etc.) lands in your Downloads folder, a `📦 Downloaded build` card appears. Click `📦 Add to Build Planner`, or Right-click → Build (gem guide) → **📦 Add a downloaded build zip…** and pick the file.
  - Give the build a name and its stages are ordered acts → interludes → endgame and numbered (`Name 01. Act 1`, `… 06. Early Endgame`), so they group in order in the game's Build Planner list too.
  - If the name already exists, choose **Add after it** (a levelling zip + an endgame zip as one build) or **Replace**. Replaced files are not deleted but moved to a `BuildPlanner 새기다 백업` folder.
  - When it is done, click **💎 Use for (character)'s gem guide** on the card, or link it to your character in the game's Build Planner. Turn the card off with **Notify on downloaded build zips** in the right-click menu.
- **Game version**: the game version a build was made for (e.g. `0.5.5`) is shown in the build menu and the 💎 card header. After a big patch (1.0 etc.) the passive tree changes, so grab the author's updated build.
  - The current game version comes from the patch number the game logs when it starts. If a build is a major version behind (a 0.5.5 build on 1.0), the build menu shows `⚠ old version` and the 💎 card gets a warning line.
- The panel shows the next gem; `Ctrl+Alt+G` (💎) shows every skill with its supports.
- When a new gem becomes usable: `💎 Lv 7 — Flash Grenade can be equipped`.

## 9. Vendor regex

- Talking to a vendor in town copies a shop search regex for your build and act to the clipboard. Paste with `Ctrl+V`.
- Copy manually with `Ctrl+Alt+C`; auto-copy can be turned off in the menu.
- The regex follows the **game language** (item text): English and Korean rules exist for the bundled builds. A regex with spaces is copied in quotes so the game treats it as one search.
- **Auto regex**: when no build rule matches, one is built for you. The card reads like `Auto (attack · melee · quarterstaff · res)`.
  - Always: movement speed, life
  - Build: spell/attack, projectile, minion and melee from the linked build's main skills (skills with supports), plus the weapon type they use most
  - Right now: elemental resistances below 75% once all your 🛡 gear is registered
  - Order: a build rule by name → auto from the build → class rule → auto from gear and resistances only. Turn it off with Right-click → **Build vendor regex from your build and resistances**.

## 10. Endgame log

![Endgame](images/endgame_en.png)

For characters that finished the campaign, the last guide step is replaced by:

- Maps this session, average time and deaths (a gap of over 2 hours between maps starts a new session), and total maps
- `▶ map name and elapsed time` while you are in a map
- Pinnacle kills and attempts in total; per-boss records in `Ctrl+Alt+R`
  - Kills are only counted where the log confirms them (Korean client: Arbiter of Ash, the Ritual pinnacle). Others count attempts and deaths.

## 11. Exports and updates

**Campaign complete card**: the moment you finish the campaign (enter the Ziggurat Refuge), a card (PNG) with act times, PB differences and deaths is saved to `Pictures\POE2 Saegida`. For characters that finished earlier: Right-click → **Export records → Campaign complete card**.

**LiveSplit**: Right-click → Export records → **LiveSplit splits file (.lss)**. This character's splits become the PB and the best split across all characters becomes the gold. Open it in LiveSplit as a target for your next run.

**Switching PCs (PC cafés etc.)**: records are saved only on that PC. To continue elsewhere:
- On the PC you played on: Right-click → **Progress code (switching PCs) → Copy progress code**. A one-line code (about 4,000 characters mid-campaign) goes to the clipboard. Keep it in a note or a message to yourself; nothing is sent to a server.
- On the other PC, copy the code and Right-click → Progress code → **Paste progress code**. Step, splits, reward ✓, saved items and the linked build carry over, and anything you already played on that PC before pasting is appended.
- Without a code: a character picked up mid-campaign shows a 📋 notice. Right-click → Progress code → **Mark earlier rewards as received** marks the permanent rewards and quest passives of the steps behind you (choose-one rewards show as "earlier record").
- Time for a record that starts mid-campaign: that act's split and the whole-campaign time are cut short, so they are not used as PBs (later acts are normal). Type `/played` in game chat to record the game's own total time; the complete card shows it as "game total". The game counts town idling and AFK time too, so it is longer than the overlay's time.

**Updates**: at start and every 6 hours it asks GitHub for the latest version (no game data is sent). When there is one, a `🆕 Version … is out` line appears under the panel.
- Installed with the installer: Right-click → **🆕 Install update** downloads it, checks size and SHA-256, installs over the old version and restarts (settings and records are kept).
- Portable zip: opens the release page.
- Right-click → **Updates** to check now or turn automatic checks off.

## 12. Language

- Right-click → **Language / 언어**: Auto / 한국어 / English. The overlay restarts when you change it.
- **Auto** detects the game language from the last area name in the log (the Kakao client can run in English too). If you switch the game language, the overlay notices on the next area change and restarts.
- Data matched against the log (reward lines, boss lines, regex) follows the **game language**; menus, guide and tips follow the **screen language**. Reward history carries over if you switch the game language mid-character.

## 13. Hotkeys and menu

| Hotkey | Action | If another program uses it |
|---|---|---|
| `Ctrl+Alt+→` / `Ctrl+Alt+←` | Next / previous step | |
| `Ctrl+Alt+R` | Rewards, splits and pinnacle bosses | `Ctrl+Alt+B` → `Ctrl+Alt+J` → `Ctrl+Alt+F9` |
| `Ctrl+Alt+G` | Gem card | |
| `Ctrl+Alt+X` | Expand the one-line boss panel | `Ctrl+Alt+F8` |
| `Ctrl+Alt+C` | Copy vendor regex | `Ctrl+Alt+Q` → `Ctrl+Alt+F10` |
| `Ctrl+Alt+E` | Save the last copied item as equipped | |
| `Ctrl+C` on gear | Item compare (twice on the same item saves it as equipped) | |
| `Ctrl+C` → `Ctrl+V` within 2 s | Price check | `Ctrl+B` → `Ctrl+G` |
| `Ctrl+Alt+T` | Click-through on/off | |
| `Ctrl+Alt+H` | Hide / show | |
| `Ctrl+Alt+A` | Auto-hide when the game is not focused | |
| `Ctrl+Alt+↑` / `Ctrl+Alt+↓` | Opacity | |

The key actually in use is shown next to each item in the right-click menu. The price key can be changed with `price_key` in `settings.json`.

Features without a hotkey:

| Feature | Where |
|---|---|
| 🛡 Gear check | 🛡 icon at the panel's top right, Right-click → `🛡 Gear check` (opens once per act on your first town visit) |
| 📦 Add a downloaded build zip | The card that appears when a build zip lands in Downloads, Right-click → Build (gem guide) → `📦 Add a downloaded build zip…` |
| 💰 Show the last price check again | Right-click → `💰 Show the last price check again` |

The right-click menu (or ⚙) also has character, mode and build selection, compact boss mode, Tab hint, zone tips, controller controls, low resistances on the panel, build zip notifications, regex auto-copy, PB comparison, reset position, guide and log file selection, language and quit.

### 🎮 Controller

Playing on a controller? Turn on Right-click → **🎮 Controller controls** (a hint appears the first time one is connected). The controller is only read; nothing is sent to the game. It only acts while the game window is in front.

**Double-tap R3 (right stick click) to open the controller menu; it stays open.** Holding L3 + R3 for 1 s does the same.

| Right stick | Action |
|---|---|
| ↑ / ↓ | Choose (▶ Next step · ◀ Previous step · 💎 Gem card · 🏆 Rewards & splits · Hide) |
| → | Run — the menu stays open, so you can skip several steps |
| ← | Close (or double-tap R3, or 8 s of no input) |

- While the menu is closed the right stick belongs to the game as usual. While it is open, in the game view only your character's facing changes (in the inventory it moves the cursor, so close the inventory first).
- While the panel is hidden, double-tap R3 shows it again right away.
- R3 shows the XP tooltip in the game view and toggles inspect mode in the inventory; a double tap turns it on and off again, so nothing is left behind in game.
- The game receives the same input, so only harmless inputs are used. The D-pad drinks flasks / moves the inventory cursor, so it is not used.

- Reads Xbox-style (XInput) controllers. Connect 8BitDo pads etc. in PC (X-input) mode, by 2.4G receiver or by cable; Bluetooth Switch mode is not recognised by the game either.
- For item compare, price check and gear registration, select the item with the controller and press `Ctrl+C` on the keyboard. Paste the regex with `Ctrl+V`.

## 14. Files

| File | Contents |
|---|---|
| `%APPDATA%\poe2-saegida\settings.json` | Settings (position, opacity, language, build per character …) |
| `%APPDATA%\poe2-saegida\progress.json` | Per-character progress, rewards, splits, gear, endgame log, and how far the log was read |
| `%APPDATA%\poe2-saegida\overlay.log` | Start/stop and errors |
| `guides\*.json`, `guides\*.csv` | Guide, boss, reward and zone tip data (`_ko` / `_en`) |

Deleting `progress.json` makes the next start re-read the whole log (values that are not in the log, like saved gear, are lost).

## 15. Troubleshooting

| Problem | Fix |
|---|---|
| "Windows protected your PC" when installing | Shown because the tool has no code-signing certificate. **More info → Run anyway**. To check the file, compare the release page's `sha256:` with PowerShell `Get-FileHash` |
| Overlay not visible over the game | Use Windowed Fullscreen. Check it isn't hidden (`Ctrl+Alt+H`) or auto-hidden (`Ctrl+Alt+A`) |
| Wrong guide step | Correct it with `Ctrl+Alt+→ / ←`; it keeps following from there |
| Wrong character / stays `(guess)` | Confirmed on your next level-up etc. Or pick it: Right-click → Character |
| Panel went off-screen | Right-click → Reset position |
| Hotkeys don't work | Another program uses the same keys; "Hotkey registration failed" shows under the panel |
| Can't click the panel | Click-through is on (`🔒`). `Ctrl+Alt+T` |
| A reward never ticks / boss never shows | Please open an issue with the log lines — especially on the English client |
