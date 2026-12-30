# Phone Sync

Phone Sync is a plugin for the Omarchy shell. It keeps the theme on your
phone and the theme on your computer the same, in the two directions. It
works with the Hyprtile and Phosphor launchers for Android.

- When you select a theme in Omarchy, the phone gets the same colours.
- When you select a theme on the phone, Omarchy changes to it. If Omarchy
  has a theme with the same name, Omarchy uses that theme. If not, the plugin
  makes a full Omarchy theme from the colours of the phone, with a background.
- If the phone and the computer were apart, the newer selection wins when
  they connect again.

You do not install other software. You do not open ports. The computer
connects to the phone on your wifi. The plugin finds the phone with avahi,
which Omarchy runs already.

## Install

Type this command:

```
omarchy plugin add https://github.com/Zanoshky/omarchy-phonesync.git --enable
```

If "Phone Sync" is not on the bar, add it in Setup > Plugins.

You need Omarchy 4.0 or later. The plugin uses only tools that Omarchy has:
Python 3 and avahi. The launchers are on Google Play:
[Hyprtile](https://play.google.com/store/apps/details?id=com.zanoshky.hyprtile) and
[Phosphor](https://play.google.com/store/apps/details?id=com.zanoshky.phosphor).

## Remove

1. On the bar panel, forget each phone. On the phone, forget the computer in
   the link menu.
2. Type this command:

```
omarchy plugin remove zanoshky.phonesync
```

3. To delete the pairing keys and the sync state too, delete the folders
   `~/.config/zanolink` and `~/.local/state/phonesync`. The themes that came
   from a phone stay in `~/.config/omarchy/themes`, so your current theme does
   not break. Delete them there if you do not want them.

## Pair a phone

1. On the phone, open the link menu in Hyprtile or Phosphor.
2. Turn on link.
3. On the computer, click the phone icon on the bar.
4. Find the phone below the name of the computer, and click it.
5. Compare the six digit codes on the two screens.
6. If the codes are the same, select pair on the phone and on the computer.

Some networks stop discovery. If the phone does not show, click "Pair by
address". Then type the address that the link menu of the phone shows.

After you pair, the theme follows automatically. To send the current theme
to the phone immediately, click the bar icon with the middle mouse button.

## How it works

The widget runs `bin/phonesync` while the widget is on the bar. This is a
small Python script that uses only the Python standard library. It keeps one
connection open to each paired phone, and it uses the link protocol of the
launchers.

- Pairing uses an X25519 key exchange, a commitment and a six digit code
  that you compare on the two screens.
- After you pair, the script signs each theme message with the pair key and
  a time. Other devices on the network cannot change your theme.
- Each signature also includes the sender and a new random number for each
  connection. Nobody can send a message back to its sender, or use it again
  on a different connection.
- The phone signs its first reply to the script. Another device cannot
  pretend to be your phone.
- The script refuses a message that is not newer than the last message from
  that phone. It keeps this time when it restarts, so an old message cannot
  change the theme again.
- When the clock of the phone and the clock of the computer are different,
  the script corrects the time of a theme from the phone. The newer theme
  wins all the same.
- If a phone goes off the wifi, the script closes its connection in
  approximately one minute. When the phone comes back, the script connects
  again.
- If you forget a phone, the script stops its connection immediately.

The script puts the themes that it makes for a phone in
`~/.config/omarchy/themes/phonesync-<app>-<name>-<hash>`. No other theme uses
this name. The script writes to a folder, or deletes it, only if it made that
folder itself: the folder must be in the list of the script, and the
`phonesync.json` file in it must have the same random id. If a different
folder has the name already, the script does not touch it and uses a new
name. The script keeps the 8 themes that you used last and deletes older ones
of its own. Themes from version 1.1.0 and older (`<app>-<name>`) stay where
they are. You can delete them. The background is 1920 by 1080 pixels, and the
wallpaper tool scales it to your screen. The script draws the background
again only when the colours change.

This version of the link protocol is version 2. Update Hyprtile or Phosphor
on the phone too. An older launcher still works with version 1. After the
phone and the script use version 2 one time, the two never go back to
version 1.

The pairing keys are in `~/.config/zanolink`. The `zanolink.py` tool of the
launchers uses the same keys. The sync state is in
`~/.local/state/phonesync`.

You can also use the script in a terminal:

```
bin/phonesync pair 192.168.1.20     pair with the phone at that address
bin/phonesync peers                 list paired phones
```

To run the tests, type this command in the folder of the plugin:

```
python3 -m unittest discover tests
```

## Rice with an agent

`skills/phone-rice` is an agent skill: a folder with a `SKILL.md` file. Use
it with a coding agent that can run commands.

1. Pair the phone.
2. Copy the folder into the skills folder of your agent.
3. Ask for a rice in plain words, for example "a synthwave theme with a pink
   to cyan border".

The agent writes a full Omarchy theme, checks its contrast and changes to
it. Then Phone Sync sends the theme to your phone.

## Privacy

All data stays on your local network. The plugin sends theme names and
colours only to the phones that you paired. It sends nothing to other
places.

## License

MIT
