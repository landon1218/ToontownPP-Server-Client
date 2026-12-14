# Toontown ++ Server & Client

An all-in-one Toontown server and client built on [Open Toontown](https://github.com/open-toontown/open-toontown):
Astron server binaries, the UberDOG/AI (district) server, the game client, a bundled
Panda3D 1.11 runtime, server-side Toon bots, and the editing tools used to build new content.

## What's included

| Folder | Contents |
| --- | --- |
| `toontown/`, `otp/` | Game client, AI and UberDOG source |
| `astron/` | Astron message director / state server (Windows, macOS) + `config/astrond.yml` |
| `Panda3D-1.11.0-x64/` | Bundled Panda3D runtime (Windows x64) used by every start script |
| `etc/` | `Configrc.prc`, DC files |
| `win32/`, `linux/`, `darwin/` | Start scripts and server managers per platform |
| `launcher/` | Optional auto-updating client launcher |
| `tools/` | Content editors, account/key tools, and the regression test suites |
| `config/` | Server configuration (local JSON files are git-ignored) |

## Requirements

* Windows 10/11 x64 (Linux/macOS scripts are included but less tested)
* The Toontown resources (phase files) extracted into `resources/` —
  use the [Open Toontown resources](https://github.com/open-toontown/resources) repository.

## Running locally (Windows)

1. Clone this repository and put the resources in `resources/`.
2. Start the servers: `win32\Launch Servers.bat`
   (or individually: `start_astron_server.bat`, `start_uberdog_server.bat`, `start_ai_server.bat`).
3. Start the game: `win32\start_game.bat` (add `login` to show the login screen).

The scripts use the bundled Panda3D automatically. To use a different install, put the
path to its `ppython.exe` in a file named `PPYTHON_PATH` in the repository root.

To connect to a remote server, edit `GAME_SERVER` in `win32\ConnectTTServer.bat` and run it.

## Admin accounts

No admin accounts are built in. Create `config/admin_book_roles.json`:

```json
{
  "admins": { "youraccount": ["owner"] },
  "rolePermissions": { "owner": ["all"] }
}
```

`owner` accounts get every admin tool and the staff medallion.

## Tests

```powershell
Panda3D-1.11.0-x64\python\ppython.exe tools\tests\test_local_suit_planner.py
tools\tests\run_all.bat
```

Every `tools\test_*.py` and `tools\tests\test_*.py` script runs standalone with the bundled Python; no server is needed.

## Legal

Toontown Online assets are the property of The Walt Disney Company. This project is a
non-commercial fan preservation effort; see `LICENSE` for the source code license.
