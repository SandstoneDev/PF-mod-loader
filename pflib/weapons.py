"""Weapon registry + Data/Weapons/weapons.inp parsing (for the Weapon hub).

RE (EBOOT base 0, IDA-confirmed):
- weapons.inp = .inp tree; root 'Main' -> one child node per weapon (node name =
  weapon name, ordered key/value pairs = editable params). Parsed by sub_12E728
  -> per-param sub_12E954.
- Canonical 28-name registry off_1DC688 (weapon ID 0..27); GetIDFromName sub_12E8D4.
- 'Model' key = e.g. copHandgun.N3D, but the engine LOADS Data\\Weapons\\<base>.pspp3d
  (sub_12E954 forces the .pspp3d extension) -> resolve accordingly.
- MuzzleFlash param = integer index into GunFlash table off_1DAEF8 (17 entries ->
  Data\\Effects\\GunFlash*.pspp3d). sub_51568 forces each GunFlash material additive.
"""
import os
from . import script

# off_1DC688 — canonical weapon IDs 0..27 (engine order)
REGISTRY = [
    "Handgun", "HandCannon", "MiniCannon", "CeramicHandgun", "SemiShotgun", "TommyGun",
    "Magnum", "Rivet_Gun", "Shotgun", "MachinePistol", "HeavyHandgun", "AssaultRifle",
    "RocketLauncher", "GrenadeLauncher", "SniperRifle", "Whip", "BallAndChain",
    "FlameThrower", "RLVixen", "Molotov", "HeliGun", "LimoGun", "VixenHeliGun",
    "MilitaryHeliBomb", "MilitaryBossMortar", "MilitaryBossMissile", "VixenBossMissile",
    "Pickup",
]

# off_1DAEF8 — MuzzleFlash index -> GunFlash logical name (matched to the real
# Data/Effects/GunFlash*.pspp3d at runtime; index from the weapon's MuzzleFlash key)
GUNFLASH = [
    "CopGun", "CopCannon", "Minigun", "Ceramic", "ArmourCannon", "SemiAutoShotgun",
    "Tommygun", "Revolver", "Rivetgun", "Shotgun", "Uzi", "DesertEagle", "AssaultRifle",
    "RocketLauncher", "Grenade", "SniperRifle", "ChopperMinigun",
]

# Param -> friendly meaning (for the editor UI; from sub_12E954 RE)
PARAM_HELP = {
    "DamageCharacter": "dmg vs peds", "DamageVehicle": "dmg vs vehicles",
    "Magazine": "rounds per mag", "Rechamber": "time between shots (fire rate)",
    "Reload": "reload time (s)", "Accuracy": "0..1", "Recoil": "recoil amount",
    "Velocity": "projectile speed", "BurstSize": "rounds per burst",
    "MuzzleFlash": "GunFlash index (0..16, -1=none)", "Fire": "Full / Semi / Burst",
    "AmmoType": "Bullet/Rocket/Grenade/Flame/...", "MinRange": "min range",
    "MaxRange": "max range", "Class": "Projectile / Stream / Hand",
}


def list_weapons(inp_bytes):
    """Parse weapons.inp -> [{name, pairs:[[k,v],...]}] (one per weapon node)."""
    root = script.parse(inp_bytes)
    return [{"name": c.name, "pairs": [[k, v] for k, v in c.pairs]}
            for c in root.children if c.name]


def model_rel(model_value):
    """weapons.inp 'Model' value (e.g. copHandgun.N3D) -> the .pspp3d the engine
    actually loads (Data/Weapons/<base>.pspp3d)."""
    if not model_value:
        return None
    base = os.path.splitext(os.path.basename(str(model_value).strip()))[0]
    return "Data/Weapons/" + base + ".pspp3d"


def gunflash_name(muzzle_value):
    """MuzzleFlash key value -> the GunFlash logical name (or None)."""
    try:
        idx = int(str(muzzle_value).strip())
    except (TypeError, ValueError):
        return None
    if 0 <= idx < len(GUNFLASH):
        return GUNFLASH[idx]
    return None


def save_weapon(inp_bytes, name, pairs):
    """Write edited params for one weapon back into weapons.inp bytes (byte-safe,
    offsets rebuilt by script.write). `pairs` = list of [key, value]."""
    root = script.parse(inp_bytes)
    for c in root.children:
        if c.name == name:
            c.pairs = [[str(k), ("" if v is None else str(v))] for k, v in pairs]
            return script.write(root)
    raise KeyError(f"weapon {name!r} not found in weapons.inp")
