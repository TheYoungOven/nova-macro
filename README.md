# Nova Macro

A Linux macro for Roblox **Bee Swarm Simulator**, running in [Sober](https://sober.vinegarhq.org).
It's built on [Natro Macro](https://github.com/NatroTeam/NatroMacro)'s paths and patterns, which Nova runs
through its own interpreter. On top of that it adds its own AI features and Discord Rich Presence.

## Features
- **Honey gathering**: Natro's gather loop. It goes to a field, places your sprinklers, runs any Natro pattern until
  your bag reaches your target %, walks or resets back, and converts. It rotates through up to 3 fields.
- **Sprinklers**: pick yours (Basic, Silver, Golden, Diamond, Supreme). Nova places them the way Natro does
  (1, 2, 3 or 4 sprinklers spread around the spot you chose).
- **Nova AI token pattern** ("Nova AI (tokens)"): instead of a fixed path it chases the best token it can see, by
  your token priority, without leaving the field. Tokens are told apart by colour for now.
- **Quests**: every giver (Black, Brown, Polar, Panda, Science, Mother, Spirit, Dapper and Gummy Bear, Bucko and
  Riley Bee, Honey Bee, Onett, Stick Bug, Bee Bear).
  - Nova reads the quest log with OCR and turns each objective into an action: gathering, bug runs, Commando,
    Mondo, Memory Match, boosters, dispensers, Wind Shrine donations, talking to NPCs.
  - When a quest needs an unlock you don't have, it works on that first (for example another giver's quests).
  - Objectives it doesn't understand are logged and skipped. You can teach it new ones in
    `~/.config/nova-macro/quest_rules.json`.
  - Givers that Natro has no path to need a one-time taught route: press Teach, then in Roblox press F4 to start, walk there, and press F5 where the E prompt shows.
- **Field boosters** (blue, red, Mountain Top), **Commando Chick** every 30 minutes, **Mondo Chick** (kill it or
  stand there for the buff), and **Memory Match** (normal, mega, night, extreme, winter).
- **Sprouts**: when the game announces a sprout, Nova goes to that field and breaks it. Each sprout type has its own
  on/off switch.
- **Bug runs**: ladybugs, rhino beetles, spider, mantis, scorpions and werewolf, on their respawn timers.
- **Collectibles**: Wealth Clock, the dispensers, ant and robo passes, Honeystorm, the sticker printer, Wind Shrine,
  and the Beesmas items.
- **Planters** and a **planter schedule generator**.
  - Tick the planters you own and order your nectars. Nova picks the best planter for each field (Natro's
    rankings) and rotates fields every cycle.
  - It takes each planter out of your inventory and places it.
- **Crafting goals**: pick an item (e.g. Petal Wand) and Nova works on the missing materials, then goes back to
  your normal loop.
  - It gathers in fields that drop them, uses dispensers, hunts Vicious Bee for Stingers, and plays Memory Match.
  - Honey and some item counts are read from the screen. For the rest, you type in what you have.
- **Vicious Bee**: hunts at night by watching chat, like Natro. It can also server-hop looking for night.
- **Automatic move speed**: opens the in-game settings menu and reads Movement Speed. It waits for haste to wear off
  first, and divides out oil, smoothie, haste+ and bear morphs. Timing a walk between hives is kept as a fallback.
- **Presets and config files**: save the whole setup as a preset and switch between presets from the header bar.
  You can also save your config to a file and load it again.
- **Discord Rich Presence**, **reconnect**, and hotkeys **F1** start, **F2** pause, **F3** stop.

## Install
```
sudo apt install ./nova-macro_0.1.0_all.deb
```
Then open **Nova Macro** from your app menu.

## First run
1. Turn Shift Lock off in Bee Swarm. Sober can be windowed or fullscreen, and it doesn't have to be open:
   Nova opens it and joins Bee Swarm, or switches to it if it's already running.
2. Press **Start** (or F1). GNOME asks to share your screen: pick your monitor, turn on
   **Allow Remote Interaction** (that lets Nova move the mouse), and let it remember the choice.
3. If you're already in a server, set **Settings → Hive slot** to your slot. If Nova joins a server itself, it claims
   a hive and sets this automatically.

F3 stops Nova at any time. If something goes wrong, screenshots of it are kept in `~/.config/nova-macro/debug`.

## Discord presence
Works out of the box: with Discord open on the same computer, your profile shows "Playing Nova Macro" and what Nova
is doing. Turn it off in **Settings → Discord**.

## Building the .deb
```
packaging/build_deb.sh
```

## License
GPL-3.0. Contains Natro Macro's paths, patterns, images and ported logic (GPL-3.0, © Natro Team).
