"""Server-owner/admin account names, read from local configuration.

Admin account names are deliberately not hardcoded in source.  They come from
``config/admin_book_roles.json`` (git-ignored, per-server)::

    {"admins": {"myaccount": ["owner"]}, "rolePermissions": {...}}

On a remote player's machine the file is absent, so nobody is an admin there;
the server makes the real decisions from its own copy.
"""
import json
import os

ADMIN_CONFIG_PATH = os.path.join('config', 'admin_book_roles.json')


def _normalize(name):
    return str(name or '').strip().lower()


def _loadAdmins(path=ADMIN_CONFIG_PATH):
    try:
        if not os.path.isfile(path):
            return {}
        with open(path) as data:
            admins = json.load(data).get('admins', {})
    except Exception:
        return {}
    if not isinstance(admins, dict):
        return {}
    result = {}
    for name, roles in admins.items():
        name = _normalize(name)
        if name:
            result[name] = [str(r) for r in roles] if isinstance(roles, (list, tuple)) else []
    return result


def getAdminAccounts(path=ADMIN_CONFIG_PATH):
    """Every configured admin account name (normalized)."""
    return set(_loadAdmins(path))


def getOwnerAccounts(path=ADMIN_CONFIG_PATH):
    """Admin accounts holding the 'owner' role (normalized)."""
    return set(name for name, roles in _loadAdmins(path).items() if 'owner' in roles)


def isAdminAccount(name, path=ADMIN_CONFIG_PATH):
    name = _normalize(name)
    return bool(name) and name in getAdminAccounts(path)


def isOwnerAccount(name, path=ADMIN_CONFIG_PATH):
    name = _normalize(name)
    return bool(name) and name in getOwnerAccounts(path)
