<div align="center">

# POE2 Saegida

**A campaign guide overlay — it reads the game's log file, never the game's memory**

<sub>*Saegida* (새기다, "sae-gi-da") is Korean for *to engrave* — it keeps your progress, rewards and records engraved so nothing slips.</sub>

[![Release](https://img.shields.io/github/v/release/ktu0216/poe2-saegida?label=release)](https://github.com/ktu0216/poe2-saegida/releases)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Log only](https://img.shields.io/badge/reads-log%20file%20only-2ea043)
![No memory](https://img.shields.io/badge/game%20memory-never%20read-2ea043)
![No automation](https://img.shields.io/badge/automation-none-2ea043)

[한국어](README.md) · **English**

</div>

An overlay that shows **what to do next** in the Path of Exile 2 campaign, in a corner of your game screen.
It only reads the log file the game writes, so it follows the character you log in with and the areas you enter.
You don't press anything to advance the guide.

![Intro: automatic progress and one-line boss mode](docs/images/intro_en.gif)

**30-second intro video** — auto progress · boss fights · vendor regex · splits · completion card

https://github.com/user-attachments/assets/2c27bfc5-b0f1-4ccb-b99c-745cacdffff7

[Download in 1080p](https://github.com/ktu0216/poe2-saegida/releases/download/v0.2.0/saegida-intro-en.mp4)

## What it does

| | |
|---|---|
| **Auto-advancing guide** | The guide step follows you as you change areas. Quick town visits are ignored, and it won't move past a step until its boss is dead. |
| **Boss fight tracking** | Boss lines mark the fight start, phases and the kill; during a fight the panel shrinks to one line. |
| **Permanent rewards & quest passives** | Which campaign rewards (resistances, spirit, life…) and how many of the 20 quest passive points (as of 1.0) you have, and what is still left in this act. |
| **Zone layout tips 🧭** | Short "follow the wall clockwise" style hints for each area. |
| **XP efficiency** | Experience penalty from your level vs. the area level. |
| **Act split timer** | Time per act and the difference to your best previous character (PB). |
| **Item compare** | Ctrl+C a piece of gear in game and see if it beats what you are wearing. |
| **Price check 💰** | Ctrl+V within 2 s after Ctrl+C — lowest and middle trade prices (with exalted equivalents); toggle filters on the card. |
| **Gear check 🛡** | From what you wear + permanent rewards − the per-act resistance penalty: are your resistances and life enough, and which slot to fix. Low resistances stay on the panel as one line. |
| **Vendor regex 🔎** | Talk to a vendor and a shop search regex for your build's skills, weapon and missing resistances is copied to the clipboard. |
| **Gem guide** | Reads the build linked in the in-game Build Planner and shows the skills and supports for your level, and what unlocks next, plus the ascendancy nodes left in the build's plan. |
| **Build zip sorting 📦** | Zips downloaded from build sites go into the Build Planner numbered in order (`Build 01. Act 1`), with the build's game version shown. You can also paste a Maxroll planner link. |
| **Completion card · LiveSplit** | Finish the campaign and a shareable card (PNG) with your act times is saved; splits export to a LiveSplit file. |
| **Endgame log** | For characters that finished the campaign: maps this session, average time, deaths, pinnacle boss attempts and kills. |
| **English / 한국어** | Works with the Steam/GGG (English) and Kakao (Korean) clients. The screen language can be chosen separately. |

<table>
<tr>
<td><img src="docs/images/panel_en.png" width="300"><br>Campaign</td>
<td><img src="docs/images/item_compare_en.png" width="300"><br>Item compare (Ctrl+C)</td>
</tr>
<tr>
<td><img src="docs/images/price_check_en.png" width="300"><br>Price check (Ctrl+C → Ctrl+V)</td>
<td><img src="docs/images/endgame_en.png" width="300"><br>Endgame log</td>
</tr>
</table>

## Getting started

1. Download **`poe2-saegida-setup-*.exe`** (installer) from [Releases](../../releases) and run it.
   - Installs for your account only, no admin rights. Creates a Start menu shortcut, and optionally a desktop icon and "Start with Windows".
   - To update, run the new installer over the old one. Settings and progress are kept.
   - Prefer no install? Unzip `poe2-saegida-*-portable.zip` anywhere and run `poe2-saegida.exe`.

   > [!NOTE]
   > On first launch Windows may show **"Windows protected your PC"**. It appears because this personal project has no code-signing certificate.
   > Click **More info → Run anyway**. To check the download, compare the `sha256:` value next to the file on the release page
   > with PowerShell `Get-FileHash <file>.exe`. All source code is in this repository.

2. Set the game to **Windowed Fullscreen** (borderless). The overlay cannot draw over exclusive fullscreen.
3. Start the overlay. The game log is found automatically.
4. Log in and change area — the character and guide position are picked up on their own.

Uninstall from Windows **Settings → Apps**. Settings and progress (`%APPDATA%\poe2-saegida`) are kept; delete that folder too for a full removal.

On the first run it reads your whole log, so earlier characters' progress and splits come back too (a few seconds).

## Basic controls

| Key | Action |
|---|---|
| `Ctrl+Alt+→` / `←` | Next / previous step (if auto-advance got it wrong) |
| `Ctrl+Alt+R` | Rewards, splits and pinnacle boss list |
| `Ctrl+Alt+G` | Gem card |
| `Ctrl+Alt+X` | Expand the one-line boss panel |
| `Ctrl+Alt+C` | Copy vendor regex |
| `Ctrl+C` on gear in game | Item compare (press twice to save it as "what I'm wearing") |
| `Ctrl+C` → `Ctrl+V` within 2 s | Price check 💰 |
| `Ctrl+Alt+T` | Click-through (the mouse passes through the panel) |
| `Ctrl+Alt+H` | Hide / show |
| `Ctrl+Alt+A` | Auto-hide when the game is not focused |
| `Ctrl+Alt+↑` / `↓` | Opacity |
| 🎮 Double-tap R3 → right stick | Controller menu: ↑↓ choose · → run · ← close (next/previous step, gem card, rewards, hide — Right-click → Controller controls) |

The top-right corner always shows the current state: `🔒` click-through or `🖱` interactive. While interactive, a row of buttons sits at the top of the panel (previous / next step, rewards, gems, gear check, menu). Right-click opens the full menu.
If a key clashes with another program, another key is used automatically — see [Manual 13. Hotkeys and menu](docs/MANUAL.en.md#13-hotkeys-and-menu) for the full list.
See the **[user manual](docs/MANUAL.en.md)** for everything else.

## Is it safe?

| 🚫 Never | ✅ Instead |
|---|---|
| Reads game memory | Reads only the **log file** the game writes itself (`Client.txt` / `KakaoClient.txt`) |
| Sends input to the game (automation) | Only **shows** things — you press every key yourself |
| Modifies game files or the process | Writes nothing to the game install folder (only when you add a downloaded build zip or a Maxroll link, `.build` files go into the Build Planner under Documents) |
| Sends game data anywhere | Everything stays on your PC (`%APPDATA%\poe2-saegida`). Network use is limited to the **update check** (asks GitHub for the latest version; can be turned off), the one **Maxroll build link** you paste, and **price checks you trigger** (trade search and exchange, poe.ninja prices — only item modifiers are sent, no account or login) |

The clipboard is read only for item text you copy **while the game window is in front**.

A personal tool, not affiliated with Grinding Gear Games or Kakao Games.

### English client status

The 0.x campaign (acts 1–4 and interludes 1–3) was played through on the English client. The 1.0 campaign (acts 1–6)
was played through on the Korean client; its English lines come from the game data and are not yet confirmed in play.
For acts 1–4, boss names, boss-soon / fight / phase / kill lines and progress markers come from real English logs, as they do for
Korean. If you notice a reward that never ticks or a boss that never shows, please open an issue with the log lines.

## Support

Everything is free and will stay free. If it helped you, ☕ [buy me a coffee on Ko-fi](https://ko-fi.com/saegida).

## License

[MIT](LICENSE) · Notices for bundled components such as Qt/PySide6 (LGPL-3.0): [THIRD-PARTY-NOTICES](THIRD-PARTY-NOTICES.md)

## Credits

- Some zone tips: summarised from [POE2Radar](https://github.com/Sikaka/POE2Radar) `zone_notes.json` (MIT, originally Path of Levelling 2)
- English area and reward names: [poe2db.tw](https://poe2db.tw) (boss names and lines come from real game logs)
- English client log format: documented in [bear421/poe-map-log-viewer](https://github.com/bear421/poe-map-log-viewer) (MIT)
- Gem internal ID → name: [Path of Building (PoE2)](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) `Data/Gems.lua`
- Some interlude tips: summarised from the [poe2way act guide](https://www.poe2way.com/act-guide/ko)
- Equipment slot icons: [game-icons.net](https://game-icons.net) — Lorc, Delapouite ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), background removed and recoloured, `guides/icons/LICENSE.txt`)
