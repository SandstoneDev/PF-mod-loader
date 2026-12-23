"""
pflib.adapters - container adapters for games whose archives are not the Pursuit Force PAK/STF.

A GameProfile with `adapter` set (e.g. 'other') hands the archive work of a project to the adapter
registered under that name; an empty `adapter` keeps the built-in PF1/PFEJ code in pflib.project
and pflib.copies. Game packages register themselves when imported:

    from pflib import adapters, profile
    profile.register(GameProfile(...))
    adapters.register('other', OtherAdapter())

Adapter protocol (every method gets the Project; its profile is project.profile):
    mount(project, progress) -> list[str]   unpack the archives under working/ after the ISO was extracted
                                            and fill pristine/ (Project.open writes project.json after it)
    build(project, out_iso, progress)       put edited files back into the archives and write the image
    restore_paths(project) -> set[str]      optional: pristine rels that restore_all must not copy back
    logical(rel) -> str | None              optional, copies: game logical path of a project rel
    find(project, target, progress=None)    optional, copies: same result format as pflib.copies.find
    summary(project, target, progress=None) optional, copies: same as pflib.copies.summary
    sync(project, target, data, source_original=None, include_variants=False, progress=None)
                                            optional, copies: same result format as pflib.copies.sync
Missing optional methods fall back to the profile-driven code in pflib.copies.

KNOWN_MODULES are imported lazily (load_known) by profile detection and by get(); an ImportError of a
module that is not installed is ignored.
"""
import importlib

KNOWN_MODULES = ()

_ADAPTERS = {}
_loaded = False


def register(name, adapter):
    """Register (or replace) the adapter object for GameProfile.adapter == name."""
    if not name:
        raise ValueError("adapter name must not be empty")
    _ADAPTERS[name] = adapter
    return adapter


def unregister(name):
    _ADAPTERS.pop(name, None)


def load_known():
    """Import KNOWN_MODULES once so that they register their profiles and adapters."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    for mod in KNOWN_MODULES:
        try:
            importlib.import_module(mod)
        except ImportError:
            pass


def get(name):
    """The adapter registered under `name`; KeyError if there is none."""
    if name not in _ADAPTERS:
        load_known()
    return _ADAPTERS[name]


def of(profile):
    """Adapter of a profile, or None for the built-in PF1/PFEJ handling."""
    name = getattr(profile, "adapter", "") or ""
    return get(name) if name else None


def method(profile, name):
    """Bound adapter method `name` for the profile, or None (no adapter or method not provided)."""
    ad = of(profile)
    return getattr(ad, name, None) if ad is not None else None


def names():
    load_known()
    return sorted(_ADAPTERS)
