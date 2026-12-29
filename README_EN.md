# wakebot
[![](https://badgen.net/badge/icon/github?icon=github&label)](https://github.com/dgongut/wakebot)
[![](https://badgen.net/badge/icon/docker?icon=docker&label)](https://hub.docker.com/r/dgongut/wakebot)
[![](https://badgen.net/badge/icon/telegram?icon=telegram&label)](https://t.me/dockercontrollerbotnews)
[![Docker Pulls](https://badgen.net/docker/pulls/dgongut/wakebot?icon=docker&label=pulls)](https://hub.docker.com/r/dgongut/wakebot/)
[![Docker Stars](https://badgen.net/docker/stars/dgongut/wakebot?icon=docker&label=stars)](https://hub.docker.com/r/dgongut/wakebot/)
[![Docker Image Size](https://badgen.net/docker/size/dgongut/wakebot?icon=docker&label=image%20size)](https://hub.docker.com/r/dgongut/wakebot/)
![Github stars](https://badgen.net/github/stars/dgongut/wakebot?icon=github&label=stars)
![Github forks](https://badgen.net/github/forks/dgongut/wakebot?icon=github&label=forks)
![Github last-commit](https://img.shields.io/github/last-commit/dgongut/wakebot)
![Github license](https://badgen.net/github/license/dgongut/wakebot)


<h3 align="center">
  <a href="./README.md">ReadMe en Español</a>
  <span> | </span>
  ReadMe in English
</h3>

![WakeBot](assets/cover-en.png)

Wake, shut down and reboot the machines of your network from Telegram

<table>
  <tr>
    <th width="33%">⚡️ <code>/start</code></th>
    <th width="33%">📋 The page of each one</th>
    <th width="33%">➕ <code>/add</code></th>
  </tr>
  <tr>
    <td><img src="assets/panel-en.png" alt="Panel with the devices and which ones answer"></td>
    <td><img src="assets/device-en.png" alt="Page of a device, with buttons to shut it down and reboot it"></td>
    <td><img src="assets/add-en.png" alt="Machines found in the network"></td>
  </tr>
</table>

- ✅ Wakes machines with Wake on LAN and tells you when they are really on
- ✅ Shuts them down and reboots them over SSH, with a key and never with a password
- ✅ Finds the machines of your network by itself: to add one you do not even need to know its MAC
- ✅ Reaches other VLANs: through the router, or through another machine in them
- ✅ Everything in a panel that updates in place, without filling the chat
- ✅ `/wake name` to go straight to it, and the same with `/shutdown` and `/reboot`
- ✅ In private or in a group, with several administrators
- ✅ Spanish and English

🖼️ If you want to set the icon of the Telegram bot, [here](https://raw.githubusercontent.com/dgongut/pictures/main/WakeBot/WakeBot.png) it is in high resolution. Just download it and send it to @BotFather in the BotPic option.

## Getting started

```yaml
services:
    wakebot:
        environment:
            - TELEGRAM_TOKEN=
            - TELEGRAM_ADMIN=
            - TZ=Europe/Madrid
            - LANGUAGE=EN
            #- TELEGRAM_GROUP=
            #- TELEGRAM_THREAD=1
            #- TELEMETRY=false
        volumes:
            - /path/to/save/the/devices:/app/data # CHANGE THE LEFT PART
        image: dgongut/wakebot:latest
        container_name: wakebot
        restart: always
        network_mode: host
```

```bash
docker compose up -d
```

Open Telegram, send `/start` to your bot and add the first device.

> [!IMPORTANT]
> `network_mode: host` is essential. Without it the container is in a network of its own, which neither the signal to wake nor the search for machines can leave.

> [!WARNING]
> Always map a volume to `/app/data`: your devices, the settings and the bot's SSH key are there. Without it they are lost on the next update. That key gets into the machines where you authorise it, so do not share the folder.

> [!NOTE]
> Messages have titles, tables and buttons inside, something Telegram added in the summer of 2026: use an up-to-date Telegram app.

| KEY  | REQUIRED | VALUE |
|:------------- |:---------------:| :-------------|
|TELEGRAM_TOKEN |✅| Bot token |
|TELEGRAM_ADMIN |✅| ChatId of the administrator (you can get it by writing /id to the Rose bot). It takes several, separated by commas. For example 12345,54431,55944 |
|TELEGRAM_GROUP |❌| ChatId of the group, if the bot is going to be in one. It has to be an administrator of the group |
|TELEGRAM_THREAD |❌| Topic within a supergroup; a number (2,3,4..). 1 by default. Used together with TELEGRAM_GROUP |
|TZ |❌| Time zone of the log, for example Europe/Madrid. UTC by default |
|LANGUAGE |❌| Language it starts with, ES or EN. ES by default. It is changed later in `/settings` |
|TELEMETRY |❌| `false` to turn the [anonymous statistics](#anonymous-statistics) off without going through `/settings` |

<details>
<summary>🔄 Coming from 0.9 or 1.x? You do not have to change anything</summary>

- Your devices are still where they were, and the buttons of old messages still work.
- `tty: true` is no longer needed to see the log. You can remove it or leave it.
- If you write to the bot in private it answers in private, even if you use a group.
- Removing a device now asks for confirmation.
- The [anonymous statistics](#anonymous-statistics) are on by default. You have 10 minutes from the first start to turn them off in `/settings` before anything is sent, or set `TELEMETRY=false` before updating.

</details>

## Commands

| COMMAND | WHAT IT DOES |
|:------------- | :-------------|
| `/start` | The panel: your devices, which ones answer and a button for everything. `/list` does the same |
| `/wake` · `/wake name` | Wakes a device |
| `/shutdown` · `/shutdown name` | Shuts it down over SSH, after confirming |
| `/reboot` · `/reboot name` | Reboots it over SSH, after confirming |
| `/add` | Adds a device |
| `/settings` | Language, the bot's SSH key and anonymous statistics |
| `/rename` · `/remove` · `/ssh` | Shortcuts to what is already on the page of each device |
| `/version` · `/donate` | The installed version, and how to support the project |

## Adding a device

![Adding a device by looking for it in the network](assets/new-en.png)

With the machine **on**, `/add` → *Look in my network*: tap it on the list and give it a name. If you would rather type its IP, the bot finds out the MAC. It only asks you for it if the machine is off or in another network.

For Wake on LAN to work the machine has to be wired and have it enabled, almost always in two places: in the BIOS/UEFI and in the network card of the operating system.

> 🟢 and 🔴 say whether the machine answers to ping. Windows blocks it by default, and then it looks off even if it is not: allow it in its firewall, in the rule *File and Printer Sharing (Echo Request - ICMPv4-In)*.

## Shutting down and rebooting

![Steps to set up the SSH of a machine, and the connection already tested](assets/ssh-en.png)

The bot logs into the machine over SSH and runs the command that shuts it down. On its page, *🔑 Set up shutdown*:

1. Type the user. For another address or port, `user@machine:2222`.
2. Pick the system: Linux or NAS, Windows, macOS, or your own commands.
3. Copy the command the bot gives you and run it **once** on the machine, so that it lets the bot in.
4. Press *🔌 Test the connection*. It does not shut anything down: it only checks that it gets in and is allowed to.

The key belongs to the bot, it is created by itself and the same one works for all your machines. What each one needs:

| System | What it needs |
|:---|:---|
| Linux | Its SSH server running. With a user other than `root`, permission to shut down without a password: the bot gives you that command too |
| NAS | Enable SSH in its panel, and the user needs a home folder: the key is stored there. On a Synology without the user home service there is none, and the command fails with `cannot create directory`. You can use `root` there, if your NAS lets it in with a key, running the command after a `sudo -i` |
| Windows | *OpenSSH Server*, in Optional features, and an administrator user |
| macOS | *Remote Login*, in System Settings → General → Sharing |

<details>
<summary>🔑 I would rather use my own key, or the one of docker-controller-bot</summary>

Mount the folder it is in, read-only:

```yaml
        volumes:
            - ~/.ssh:/root/.ssh:ro
```

The bot also tries `id_ed25519`, `id_ecdsa` and `id_rsa` from that folder, and honours its `config` and its `known_hosts`. They cannot have a passphrase: there is nobody to type it.

</details>

<details>
<summary>🛡️ How safe it is</summary>

- The bot never asks for or stores passwords.
- The first time it gets into a machine it remembers its key. If it changes one day it does not get in, and tells you: that is normal if you have reinstalled it, and if not, it may not be the same machine.
- The most prudent choice is a user just for this that can only shut down and reboot, which is exactly what the `sudo` command the bot gives you allows.
- It only obeys those in `TELEGRAM_ADMIN`.

</details>

## Machines in another VLAN

![Choosing how to wake a machine of another network](assets/vlan-en.png)

The signal that wakes a machine does not cross from one network to another by itself. There are three ways for it to get there, and the first two need no setup in the bot:

| Way | What it needs |
|:---|:---|
| **The server is in that VLAN too** | An interface in it with its IP. The bot sends the signal through all of them |
| **The router lets it through** | Allowing directed broadcasts to that VLAN, over UDP to port 9. Not every router can |
| **Another machine sends it for the bot** | One in that VLAN, always on and with its SSH already set up in the bot. The router needs no change, other than letting SSH through |

The third one is chosen on the page of the machine you want to wake: *✏️ Edit* → *🌐 How to wake it*. The one that sends the signal has to be a Linux, a NAS or a router with Python, Perl, `wakeonlan` or `etherwake`. You can also type the broadcast address there, if that network does not end in `.255`.

> If a machine in another VLAN wakes right after being shut down but not hours later, the signal is not getting across: at first the router still remembers its MAC and delivers it. Use one of the three ways above.

## Anonymous statistics

Since 2.0.0 the bot sends a few anonymous figures once a day, to know how many people use it and which features are used the most. They are public: [stats.dgongut.com/wakebot](https://stats.dgongut.com/wakebot).

**What is sent:** how many devices there are, how many have SSH or are in another network, the language, the version, the architecture, and how many times each command and button has been used. The whole list is on [the privacy page](https://stats.dgongut.com/wakebot/privacy), and the server drops anything that is not on it.

**What is never sent:** names, IPs, MACs, users, commands, Telegram IDs or anything you type. Your IP is not stored.

**How to turn it off:** from `/settings` → *Anonymous statistics*, or with `TELEMETRY=false`. Turning them off also deletes the installation's identifier. With *👀 See what is sent* you see exactly what the next one would carry.

Nothing is sent until the bot has been running for 10 minutes, nor if `/app/data` is not a volume.

## Development

The code is in `src/`, and in the image it goes to `/app`. Copy `.env-example` as `.env` with your values, using a bot other than your everyday one, and:

```bash
docker compose up -d --build
```

The tests need neither network nor Telegram:

```bash
pip install -r requirements.txt && python3 -m unittest discover -s tests
```

To try the bot without shutting anything real down there is a lab in Docker: two networks joined by a router, and machines that lose their IP when they are shut down and only start if their signal reaches them. It works on a Mac or Windows too, where `network_mode: host` does not reach the network:

```bash
dev/lab/lab.sh check
```

tests the whole cycle in a minute, without Telegram. `up` connects the bot of your `.env` to that home, `log` shows what happens to each machine and `down` takes it apart.
