# Linux server deployment

## Easy commands (new)

Copy `Linux-TTServer.zip` to the Linux machine and unzip it in your home
directory. It contains the selected server resources and current private server
data, so keep the archive private. Log in as the normal user who will run it,
change into the extracted `Linux-TTServer` folder, then run:

```sh
bash setup-linux.sh
```

Setup creates `~/run` and `~/stop` shortcuts. On future logins, you start in
your home directory and can type `./run` immediately. The shortcuts refuse to
replace files already in your home directory; move any conflicting `run` or
`stop` file before setup.

Setup targets Ubuntu/Debian with systemd. It asks for sudo for build packages and
enabling your user service to survive SSH logout. Run setup WITHOUT sudo itself.
The first setup compiles Panda3D and Astron and can take a long time. Allow several
GB of free disk space and build memory; compilation defaults to two jobs. Use
`BUILD_JOBS=1 bash setup-linux.sh` on a machine short on RAM. It records pinned
source revisions and keeps build files/venv under `.linux-server`, so retries can
reuse work. It never replaces or initializes your account/player database.

Daily commands, from your login home directory:

```sh
./run          # start and wait for all servers to report ready
./stop         # stop districts, then UberDOG, then Astron
./run status   # show service state
./run logs     # follow server output; Ctrl+C only exits the log viewer
```

The service keeps running after SSH logout. It does not start at boot unless you
configure that separately. Running `./run` twice does not create another instance.
If any component exits unexpectedly, the controller stops the rest and reports
failure instead of leaving a partially working server. Inspect logs and use
`./run` to start again. Keep this folder in place after setup: the service records
absolute paths. Stop before rerunning setup, changing
districts, copying databases, or launching the old scripts. Do not run both sets
of launchers together. The controller uses the current default local ports
7197/7198/7199 and existing channel allocations.

The first native Linux build and full server launch have NOT been run from this
Windows workspace. Controller regression tests and shell syntax checks are
available; successful setup requires the custom module imports to pass. This is
an implemented setup path awaiting Linux acceptance, not a pretested Linux binary
distribution. The native sources are pinned to Panda3D
`06615744481946654610833679a0893589114504` and Astron
`c1436f90c94d916778f35db419b1d1fe658e2366`.

If you already have working Linux runtimes, skip source builds:

```sh
PYTHON=/path/to/venv/bin/python ASTRON=/path/to/astrond bash setup-linux.sh --use-installed
```

The service is installed only for your current user at
`~/.config/systemd/user/opentt.service`. It refuses to overwrite a service owned
by another installation. Existing database files and game/DC configuration are
not changed. The package install does not open your firewall; allow the client
TCP port 7198 as appropriate for your network. Keep 7199 and 7197 private.

The manual deployment details below are retained for troubleshooting.

Native Linux hosting is feasible: Astron, UberDOG and AI are separate server
processes, and `otp/ai/AIBase.py` does not create a game window. Windows clients
can connect to them. This checkout has NOT been started on Linux during this
review; treat the following as deployment preparation, not a production signoff.

## Required runtime

- Linux Astron `astrond`, placed at `astron/linux/astrond` and made executable.
  This checkout currently supplies a Windows binary, not a Linux one.
- Python 3 and a compatible Panda3D runtime INCLUDING `panda3d.otp`,
  `panda3d.toontown` and the Astron-compatible distributed support. The runtime
  used for this review was Python 3.9.13 / custom Panda3D 1.11.0 on Windows.
  That records the tested baseline, not a recommendation to install an old
  unsupported interpreter on a public server. Validate the Linux runtime you
  select against this source. Windows DLLs/PYD files cannot serve as Linux modules.
- `pytz` from `requirements.txt`, installed into that same interpreter.
- The source, `etc`, `config`, `resources`, and the server data described below.
  AI needs resource/DNA files even without a display. Preserve path capitalization.

Upstream references:

- [OpenToontown requirements and server order](https://github.com/open-toontown/open-toontown)
- [Panda3D fork and Linux build instructions](https://github.com/open-toontown/panda3d)
- [OTP/Toontown native modules](https://github.com/darktohka/libtoontown)
- [Astron source and build documentation](https://github.com/Astron/Astron)

Do not assume `pip install panda3d` supplies the custom modules. Choose compatible
engine/module revisions and record the exact revisions used after successful
testing; the checkout does not identify a reproducible Linux binary build.

## Preflight and initial launch

From the repository root, using your chosen environment:

```sh
export PYTHON=/absolute/path/to/venv/bin/python
"$PYTHON" -m pip install -r requirements.txt
"$PYTHON" -c 'import panda3d.core, panda3d.direct, panda3d.otp, panda3d.toontown, pytz; from panda3d.toontown import DNAStorage, loadDNAFile; print("Native imports OK")'
"$PYTHON" -m toontown.uberdog.UDStart --help
"$PYTHON" -m toontown.ai.AIStart --help
"$PYTHON" tools/tests/test_elevator_lifecycle.py
"$PYTHON" tools/test_cog_building_handshake.py
"$PYTHON" tools/test_shard_list_wait.py
"$PYTHON" tools/test_account_signup.py
```

`--help` checks the entrypoint only, not full repository initialization. Run the
remaining `tools/tests/test_*.py` suites separately as well. The existing batch
runner is Windows-specific. Retain Unix LF endings for the `.sh` files (enforced
by `.gitattributes`). In three separate terminals, in this order:

```sh
sh linux/start-astron-server.sh
sh linux/start-uberdog-server.sh
sh linux/start-ai-server.sh
```

Wait for each service to initialize before starting the next. The AI launcher
reads `config/districts.txt`; with the present three entries it assigns channels
401000000, 402000000 and 403000000. For one district:

```sh
sh linux/start-ai-server.sh 'Blinky Bluffs' 401000000
```

Never run the all-district launcher and a duplicate single-district instance
together. For unattended operation use systemd services with a dedicated user,
an explicit working directory/environment, journal logging and restart delay.
Keep systemd's control-group process cleanup: the all-district shell launcher
creates child processes. Prefer separate AI service units for independent
district restart/monitoring. Do not use `nohup` alone as process supervision.

The Astron launcher deliberately runs from `astron/linux`: YAML DC, database
and log paths are relative to that directory. UberDOG and AI run from the root.

## Data and networking

Stop the old server and take a consistent backup before moving writable data.
Preserve the complete `astron/databases` tree (including `accounts.json` and
`astrondb`), `data`, configuration, and the access-key file configured by
`access-key-file` (default `tools/client_dist/access_keys.json`). Keep those
private. Do not regenerate accounts or boot against an empty database as a
substitute for migration. Give the service user write permission on database,
data and log directories. Retain the backup on the old machine.

Any existing DBM stores also need their backend checked on Linux; their file
formats are backend-dependent. JSON/YAML data does not need Windows binaries.
Validate copied accounts and Toon progress before switching clients over.

The current Astron config exposes client TCP port 7198. Message Director TCP
7199 and Event Logger UDP 7197 bind to loopback and should remain private for a
single-host deployment. Point the client's server address at the Linux host.
Use exactly the same `etc/otp.dc`, `etc/toon.dc` and server-version setting on
both sides. Ship the changed client Python files to Windows clients too; a
server-only copy cannot repair client elevator behavior.

## Acceptance before promotion

Use a copied test database and two clients. Check login/reconnect, district
changes, tunnels, boarding/exiting elevators rapidly, delayed object generation,
Cog building entry with a player and a bot, Field Offices, and disconnecting
while boarding. Confirm both clients see the same occupants/countdown and that
progress survives a clean restart. Check client, AI, UberDOG and Astron logs.

Review status: offline regression checks and Windows syntax checks PASS; Linux
startup and live two-client replay NOT RUN. This review is not an exhaustive
proof that all gameplay paths are crash-free.
