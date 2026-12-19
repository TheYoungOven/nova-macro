# Nova Macro

**Made by [TheYoungOven](https://github.com/TheYoungOven).**

A Linux macro for Roblox **Bee Swarm Simulator**, running in [Sober](https://sober.vinegarhq.org).
It's built on [Natro Macro](https://github.com/NatroTeam/NatroMacro)'s paths and patterns, which Nova runs
through its own interpreter. On top of that it adds its own AI features and Discord Rich Presence.

## Features
- **Honey gathering**: Natro's gather loop. It goes to a field, places your sprinklers, runs any Natro pattern until
  your bag reaches your target %, walks or resets back, and converts. It rotates through up to 3 fields.
- **Sprinklers**: pick yours (Basic, Silver, Golden, Diamond, Supreme). Nova places them the way Natro does
  (1, 2, 3 or 4 sprinklers spread around the spot you chose).
- **Nova AI token pattern** ("Nova AI (tokens)"): instead of a fixed path it chases the best token it can see, by
  your token priority, without leaving the field. Nova recognises each token (Haste, Focus, Melody, Token Link...)
  by its real icon, and falls back to its colour when it can't tell.
- **Token, loot and Memory Match priority**: drag-and-drop lists with every token and item and its Bee Swarm icon.
  Link items to make them equal, or switch off the ones you don't care about. After bug kills Nova picks up the best
  loot first, and in Memory Match it goes for the prizes you rank highest.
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
- **Bug runs**: ladybugs, rhino beetles, spider, mantis, scorpions and werewolf. Pick the fields per monster, how
  often to hunt it (never faster than it respawns), and how long to gather after the kill.
- **Collectibles**: Wealth Clock, the dispensers, ant and robo passes, Honeystorm, the sticker printer, Wind Shrine,
  and the Beesmas items.
- **Planters** and a **planter schedule generator**.
  - Tick the planters you own and order your nectars. Nova picks the best planter for each field (Natro's
    rankings) and rotates fields every cycle.
  - It takes each planter out of your inventory and places it.
- **Crafting goals**: queue up what you want (e.g. Petal Wand, then Gummy Mask) and Nova works it all out.
  - It reads your inventory by itself (no typing), and progress is saved.
  - It runs the **Blender** for extracts, Enzymes, Oil, Glue, waxes, potions... (recipes from the Bee Swarm wiki).
  - Raw materials come from fields, dispensers, the Vicious Bee, Memory Match or the right quests
    (Spirit Petals only come from Spirit Bear's quests).
- **Vicious Bee**: hunts at night by watching chat, like Natro. It can also server-hop looking for night.
- **Automatic move speed**: opens the in-game settings menu and reads Movement Speed. It waits for haste to wear off
  first, and divides out oil, smoothie, haste+ and bear morphs. Timing a walk between hives is kept as a fallback.
- **Presets and config files**: save the whole setup as a preset and switch between presets from the header bar.
  You can also save your config to a file and load it again.
- **Discord Rich Presence**, **reconnect**, and hotkeys **F1** start, **F2** pause, **F3** stop.

## Install
You need Linux with GNOME (Ubuntu, Fedora Workstation...) and Roblox through [Sober](https://sober.vinegarhq.org).

1. Go to [**Releases**](https://github.com/TheYoungOven/nova-macro/releases/latest) and download the `.deb` file.
2. Install it (change the path if it isn't in Downloads):
   ```
   sudo apt install ~/Downloads/nova-macro_*_all.deb
   ```
3. Open **Nova Macro** from your apps.

## First run
1. Turn Shift Lock off in Bee Swarm. Sober can be windowed or fullscreen, and it doesn't have to be open:
   Nova opens it and joins Bee Swarm, or switches to it if it's already running.
2. Press **Start** (or F1). GNOME asks to share your screen: pick your monitor, turn on
   **Allow Remote Interaction** (that lets Nova move the mouse), and let it remember the choice.
3. Your hive slot is found automatically: Nova claims a hive when it joins, and when you're already in a server it
   works out which hive is yours. You can turn that off in **Settings** and set the slot yourself.

F3 stops Nova at any time. If something goes wrong, screenshots of it are kept in `~/.config/nova-macro/debug`.

## Discord presence
Works out of the box: with Discord open on the same computer, your profile shows "Playing Nova Macro" and what Nova
is doing. Turn it off in **Settings → Discord**.

## Building the .deb
```
packaging/build_deb.sh
```

## Making your own version
Nova is open source: you can use it, change it and share your own version. If you do:

- **Credit me.** Keep "Nova Macro by TheYoungOven" (with a link to this page) in your README and in the app.
  This is a requirement - see [NOTICE](NOTICE).
- **Please get in touch first** by opening an [issue](https://github.com/TheYoungOven/nova-macro/issues).
  That's a friendly request, not a legal rule, but I'd love to know what you're making.
- Keep it open source under GPL-3.0, like Nova and Natro.

Found a bug or want a feature? [Open an issue](https://github.com/TheYoungOven/nova-macro/issues).

## License
GPL-3.0 with an attribution term (see [NOTICE](NOTICE)). Contains Natro Macro's paths, patterns, images and ported
logic (GPL-3.0, © Natro Team). Bee Swarm Simulator and its art belong to Onett; Nova isn't made by or affiliated
with Onett or Roblox.
