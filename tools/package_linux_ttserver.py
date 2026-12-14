"""Build the small, private Linux server transfer archive from this checkout.

Run with the game's Panda Python on Windows. The archive includes live account,
player, bot and access-key data; transfer it only to the intended server.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / 'Linux-TTServer.zip'
PACKAGE_ROOT = 'Linux-TTServer'
SOURCE_SUFFIXES = {'.py', '.json'}
EXCLUDED_NAMES = {'__pycache__', '.pytest_cache', '.git', 'backups'}
EXCLUDED_SUFFIXES = {'.bak', '.log', '.pyc', '.pyo', '.pyd', '.so', '.dll', '.exe'}


def add_file(files, path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    resolved = path.resolve()
    resolved.relative_to(ROOT.resolve())
    files.add(path)


def add_tree(files, folder, allowed_suffixes=None):
    for path in (ROOT / folder).rglob('*'):
        if not path.is_file() or any(part in EXCLUDED_NAMES for part in path.parts):
            continue
        if path.suffix.lower() in EXCLUDED_SUFFIXES or 'backup' in path.name.lower():
            continue
        if allowed_suffixes and path.suffix.lower() not in allowed_suffixes:
            continue
        add_file(files, path)


def model_paths():
    models = set()
    for dna in (ROOT / 'resources').rglob('*.dna'):
        # DNA storage uses hood_model and place_model for most neighborhood
        # buildings and props; omitting them makes an AI district crash while
        # loading its storage DNA even though the server initially starts.
        models.update(re.findall(r'(?m)^\s*(?:model|hood_model|place_model)\s+"([^"]+)"',
                                 dna.read_text(encoding='utf-8', errors='replace')))

    def inspect(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in ('model', 'collisionModel') and isinstance(value, str) \
                        and value.startswith('phase_'):
                    models.add(value)
                else:
                    inspect(value)
        elif isinstance(obj, list):
            for value in obj:
                inspect(value)

    for filename in ('bot_interiors.json', 'bot_waypoints.json', 'bot_waypoints_auto.json'):
        inspect(json.loads((ROOT / 'config' / filename).read_text(encoding='utf-8')))
    return models


def resource_files(files):
    resources = ROOT / 'resources'
    for path in resources.rglob('*.dna'):
        add_file(files, path)
    add_tree(files, 'resources/phase_3/etc')
    # Server imports instantiate NameGenerator, which loads the localized
    # interface font before UberDOG can finish starting. Other font choices
    # are selected later for names and labels.
    add_tree(files, 'resources/phase_3/models/fonts')

    # BotCollisionWorld generates playable collision geometry from DNA models,
    # and loads configured interior models. Select their complete model/texture
    # closure instead of copying every client animation, song and image.
    from panda3d.core import loadPrcFileData
    loadPrcFileData('Linux server packaging',
                    'window-type none\naudio-library-name null\n'
                    'model-path %s\ndefault-model-extension .bam\n'
                    'notify-level-loader error' % str(resources).replace('\\', '/'))
    from direct.showbase.ShowBase import ShowBase
    base = ShowBase()
    models = model_paths()
    textures = set()
    for name in sorted(models):
        if not re.match(r'^phase_[0-9.]+/[A-Za-z0-9_./-]+$', name) or '..' in name:
            raise ValueError('Unexpected DNA/config model path: %r' % name)
        candidate = None
        for suffix in ('.bam', '.egg', '.egg.pz'):
            path = resources / (name + suffix)
            if path.is_file():
                candidate = path
                break
        if candidate is None:
            raise FileNotFoundError('Model required by DNA/config: %s' % name)
        add_file(files, candidate)
        node = base.loader.loadModel(name)
        if node is None or node.isEmpty():
            raise RuntimeError('Could not load required model: %s' % name)
        for texture in node.findAllTextures():
            for filename in (texture.getFilename(), texture.getAlphaFilename()):
                value = filename.getFullpath().replace('\\', '/')
                marker = '/resources/'
                if marker in value.lower():
                    rel = value[value.lower().index(marker) + len(marker):]
                    texture_path = resources / rel
                    if not texture_path.is_file():
                        raise FileNotFoundError('Model texture: %s' % texture_path)
                    textures.add(texture_path)
    for path in textures:
        add_file(files, path)
    print('Resources: %d DNA models, %d linked textures' % (len(models), len(textures)))


def required_files():
    files = set()
    for folder in ('otp', 'toontown'):
        add_tree(files, folder, SOURCE_SUFFIXES)
    for folder in ('config', 'data', 'astron/databases/astrondb'):
        add_tree(files, folder)
    for name in ('etc/Configrc.prc', 'etc/otp.dc', 'etc/toon.dc',
                 'astron/config/astrond.yml', 'astron/databases/accounts.json',
                 'astron/databases/estate-gardens.json',
                 'tools/client_dist/__init__.py', 'tools/client_dist/accesskeys.py',
                 'tools/client_dist/access_keys.json', 'requirements.txt',
                 'setup-linux.sh', 'run', 'stop', 'linux/server_control.py',
                 'linux/README-server.md', 'LICENSE'):
        add_file(files, ROOT / name)
    resource_files(files)
    return sorted(files, key=lambda path: path.relative_to(ROOT).as_posix())


def main():
    files = required_files()
    total = sum(path.stat().st_size for path in files)
    print('Packaging %d files (%.1f MiB before compression)' %
          (len(files), total / 1048576.0))
    staging = ARCHIVE.with_suffix('.zip.tmp')
    try:
        with zipfile.ZipFile(staging, 'w', compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6, allowZip64=True) as archive:
            for path in files:
                relative = path.relative_to(ROOT).as_posix()
                info = zipfile.ZipInfo(PACKAGE_ROOT + '/' + relative)
                info.create_system = 3
                info.external_attr = (0o100755 if relative in ('run', 'stop', 'setup-linux.sh')
                                      else 0o100644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                info.flag_bits |= 0x800
                original = path.stat()
                contents = path.read_bytes()
                if path.stat().st_size != original.st_size or path.stat().st_mtime_ns != original.st_mtime_ns:
                    raise RuntimeError('Source changed during packaging: %s' % relative)
                archive.writestr(info, contents, compress_type=zipfile.ZIP_DEFLATED,
                                 compresslevel=6)
            archive.writestr(PACKAGE_ROOT + '/START-HERE.txt',
                'Private Linux Toontown server package. Contains accounts, player '
                'progress and access keys. Transfer via SFTP.\n\n'
                'On Ubuntu, log in as your normal user, then:\n'
                '  cd ~/Linux-TTServer\n'
                '  bash setup-linux.sh\n\n'
                'After setup, log in normally and from your home directory type:\n'
                '  ./run\n'
                'Daily: ./stop, ./run status, ./run logs.\n'
                'Client media and Windows binaries are intentionally omitted.\n'
                'Stop the old server before final migration and do not run both '
                'against copied progression data.\n')
        with zipfile.ZipFile(staging) as archive:
            bad = archive.testzip()
            if bad:
                raise RuntimeError('Archive CRC failed: %s' % bad)
            expected = {PACKAGE_ROOT + '/' + path.relative_to(ROOT).as_posix()
                        for path in files}
            expected.add(PACKAGE_ROOT + '/START-HERE.txt')
            if set(archive.namelist()) != expected:
                raise RuntimeError('Archive contents differ from selected files')
        os.replace(staging, ARCHIVE)
    except Exception:
        if staging.exists():
            staging.unlink()
        raise
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    print('%s | %.1f MiB | SHA-256 %s' %
          (ARCHIVE, ARCHIVE.stat().st_size / 1048576.0, digest))


if __name__ == '__main__':
    sys.exit(main())
