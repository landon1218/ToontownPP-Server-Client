# Toontown ++ Server & Client

An all-in-one Toontown server and game client built on [Open Toontown](https://github.com/open-toontown/open-toontown).
Everything needed to run it on your own PC is in this repository: the Astron server,
the UberDOG and AI (district) servers, the game client, the game resources, server-side
Toon bots, and a bundled copy of Panda3D, so **you do not need to install Python or Panda3D**.

This guide sets up the server and the client on **one Windows PC**, connecting to
`127.0.0.1` (your own machine).

---

## 1. Requirements

* Windows 10 or 11, 64-bit
* About 2 GB of free disk space
* [Git](https://git-scm.com/download/win) (or use **Code → Download ZIP** on GitHub)

## 2. Download

```powershell
git clone https://github.com/landon1218/ToontownPP-Server-Client.git
cd ToontownPP-Server-Client
```

If you downloaded the ZIP instead, extract it anywhere (spaces in the folder path are fine).

Check that these folders exist; the game will not start without them:

| Folder | What it is |
| --- | --- |
| `Panda3D-1.11.0-x64\` | The bundled Panda3D engine and Python |
| `resources\` | The game's models, textures, sounds and maps (`phase_3` … `phase_13`) |
| `astron\` | The Astron server (`astron\win32\astrond.exe`) |

## 3. Start the server

Double-click **`win32\Launch Servers.bat`**.

It opens one window per server, in this order:

1. **Astron**: the message director and client agent. It listens for game clients on `127.0.0.1:7198`.
2. **UberDOG**: logins, accounts and friends.
3. **AI districts**: one window per district listed in `config\districts.txt`
   (Blinky Bluffs, Nutty River, Nutty Summit by default). Each district runs its own Cogs, buildings and bots.
4. **Toon Bots Log**: a live log of the server-side bot Toons.

Wait until each AI window stops scrolling startup messages (usually 20–60 seconds)
before starting the client. Leave all of these windows open while you play.

You can also start the pieces one at a time from the `win32\` folder, in this order:

```text
start_astron_server.bat
start_uberdog_server.bat
start_ai_server.bat        (one district)
```

Windows Firewall may ask to allow `astrond.exe` or `ppython.exe` the first time. Allowing
**Private networks** is enough for local play.

## 4. Create your account

Accounts are protected by single-use **access keys**. To make a key for yourself, open
PowerShell in the repository folder and run:

```powershell
Panda3D-1.11.0-x64\python\ppython.exe -m tools.client_dist.publish_update keygen
```

It prints a key like `TT-XXXXX-XXXXX-XXXXX`. Copy it.

> Just playing by yourself? You can turn keys off instead: open `etc\Configrc.prc`, change
> `want-access-key-gate #t` to `want-access-key-gate #f`, and restart the servers.

## 5. Start the client

Run **`win32\start_game.bat login`** from PowerShell or a Command Prompt:

```powershell
win32\start_game.bat login
```

(Double-clicking `start_game.bat` without `login` tries a password-free developer login,
which only works for accounts that have already been set up for it. Use `login` the first time.)

The client connects to `127.0.0.1` automatically. On the login screen:

1. Click **Create Account**.
2. Choose a username and password, and paste your access key.
3. Log in, make a Toon, and play.

From then on, log in with your username and password.

## 6. Make yourself an admin (optional)

Admin tools and Magic Words are only given to accounts listed in
`config\admin_book_roles.json`. To set it up:

1. Copy `config\admin_book_roles.example.json` to `config\admin_book_roles.json`.
2. Replace `youraccountname` with the username you created.
3. Restart the servers.

## 7. Stopping the server

Close the server windows, or run `win32\Kill_Toontown_Server_Processes.bat` to stop every
Astron and server process at once.

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| *"Could not find Panda3D Python"* | `Panda3D-1.11.0-x64\` is missing or incomplete. Download the repository again. |
| Client says it can't connect | Astron isn't running or hasn't finished starting. Check the Astron window, wait for the AI windows to settle, then try again. |
| *"No account by that name"* | Start the client with `start_game.bat login` and use **Create Account**. |
| Account creation asks for a key | Make one (step 4) or turn keys off in `etc\Configrc.prc`. |
| Black screen or missing models | Make sure `resources\phase_3` … `resources\phase_13` exist. |
| A port is already in use | Another copy of the server is running. Run `win32\Kill_Toontown_Server_Processes.bat`. |
| Doors, Cogs or battles missing after changing zones; Toon frozen after touching a Cog | The Astron log shows `Interest operation timed out; forcing.` and `Received object entrance into interest with unknown context`: the server was too slow to send the zone's objects, and Astron drops the late ones. Raise `tuning: interest_timeout` (milliseconds) under the `clientagent` role in `astron\config\astrond.yml` and restart Astron. |

Server logs are written to `logs\` and `astron\logs\`. Client logs are also written to `logs\`.

To use a different Panda3D install, put the full path of its `ppython.exe` in a file named
`PPYTHON_PATH` in the repository folder.

## Repository layout

| Folder | Contents |
| --- | --- |
| `toontown\`, `otp\` | Game client, AI and UberDOG source code |
| `astron\` | Astron server binaries and `config\astrond.yml` |
| `resources\` | Game assets (phase files) |
| `Panda3D-1.11.0-x64\` | Bundled Panda3D runtime used by every start script |
| `etc\` | `Configrc.prc` (server/client settings) and the DC files |
| `config\` | Districts, bots, boss waves and other server settings |
| `win32\`, `linux\`, `darwin\` | Start scripts per platform |
| `tools\` | Content editors, account tools, and regression tests |
| `launcher\` | Optional auto-updating launcher for distributing the client |

## Tests

Each test runs on its own with the bundled Python; no server is needed:

```powershell
Panda3D-1.11.0-x64\python\ppython.exe tools\tests\test_local_suit_planner.py
```

## Legal

Toontown Online and its assets are the property of The Walt Disney Company. This is a
non-commercial fan preservation project; see `LICENSE` for the source code license.
