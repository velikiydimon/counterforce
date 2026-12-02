"""Оружие, патроны, отдача, цены для закупки."""

WEAPONS = {
    # key: name, price, damage, fire_rate, mag, reserve, reload, spread, auto, bullet_speed, pellets, team
    "knife": dict(name="Knife", price=0, damage=55, fire_rate=0.45, mag=0, reserve=0,
                  reload=0, spread=0.0, auto=False, bullet_speed=0, pellets=1,
                  team="any", melee=True),
    "glock": dict(name="Glock-18", price=200, damage=22, fire_rate=0.16, mag=20, reserve=80,
                  reload=1.6, spread=0.045, auto=False, bullet_speed=1700, pellets=1, team="T"),
    "usp": dict(name="USP-S", price=200, damage=25, fire_rate=0.18, mag=12, reserve=60,
                reload=1.7, spread=0.035, auto=False, bullet_speed=1750, pellets=1, team="CT"),
    "p250": dict(name="P250", price=300, damage=32, fire_rate=0.17, mag=13, reserve=52,
                 reload=1.8, spread=0.04, auto=False, bullet_speed=1750, pellets=1, team="any"),
    "deagle": dict(name="Desert Eagle", price=700, damage=58, fire_rate=0.3, mag=7, reserve=35,
                   reload=2.0, spread=0.02, auto=False, bullet_speed=1900, pellets=1, team="any"),
    "mp5": dict(name="MP5", price=1500, damage=24, fire_rate=0.075, mag=30, reserve=90,
                reload=2.0, spread=0.055, auto=True, bullet_speed=1700, pellets=1, team="any"),
    "p90": dict(name="P90", price=2350, damage=22, fire_rate=0.06, mag=50, reserve=100,
                reload=2.4, spread=0.06, auto=True, bullet_speed=1750, pellets=1, team="any"),
    "ak47": dict(name="AK-47", price=2700, damage=36, fire_rate=0.1, mag=30, reserve=90,
                 reload=2.3, spread=0.035, auto=True, bullet_speed=2000, pellets=1, team="T"),
    "m4a4": dict(name="M4A4", price=3100, damage=32, fire_rate=0.09, mag=30, reserve=90,
                 reload=2.2, spread=0.03, auto=True, bullet_speed=2050, pellets=1, team="CT"),
    "galil": dict(name="Galil", price=1800, damage=30, fire_rate=0.095, mag=35, reserve=90,
                  reload=2.3, spread=0.045, auto=True, bullet_speed=1900, pellets=1, team="T"),
    "famas": dict(name="FAMAS", price=2250, damage=29, fire_rate=0.09, mag=25, reserve=90,
                  reload=2.2, spread=0.04, auto=True, bullet_speed=2000, pellets=1, team="CT"),
    "awp": dict(name="AWP", price=4750, damage=115, fire_rate=1.4, mag=5, reserve=25,
                reload=3.0, spread=0.002, auto=False, bullet_speed=3000, pellets=1, team="any",
                scope=True),
    "nova": dict(name="Nova", price=1200, damage=22, fire_rate=0.8, mag=8, reserve=32,
                 reload=2.6, spread=0.16, auto=False, bullet_speed=1500, pellets=8, team="any"),
    "xm1014": dict(name="XM1014", price=2000, damage=18, fire_rate=0.3, mag=7, reserve=28,
                   reload=2.8, spread=0.13, auto=False, bullet_speed=1550, pellets=6, team="any"),
    "he": dict(name="HE Grenade", price=300, damage=95, fire_rate=1.0, mag=1, reserve=0,
               reload=0, spread=0, auto=False, bullet_speed=700, pellets=1, team="any", grenade=True),
    "flash": dict(name="Flashbang", price=200, damage=0, fire_rate=1.0, mag=1, reserve=0,
                  reload=0, spread=0, auto=False, bullet_speed=700, pellets=1, team="any", grenade=True),
    "smoke": dict(name="Smoke", price=300, damage=0, fire_rate=1.0, mag=1, reserve=0,
                  reload=0, spread=0, auto=False, bullet_speed=700, pellets=1, team="any", grenade=True),
    "kevlar": dict(name="Kevlar Vest", price=650, damage=0, fire_rate=0, mag=0, reserve=0,
                   reload=0, spread=0, auto=False, bullet_speed=0, pellets=0, team="any", armor=True),
    "kit": dict(name="Defuse Kit", price=400, damage=0, fire_rate=0, mag=0, reserve=0,
                reload=0, spread=0, auto=False, bullet_speed=0, pellets=0, team="CT", kit=True),
}

# Слоты закупки
BUY_MENU = [
    ("Пистолеты", ["glock", "usp", "p250", "deagle"]),
    ("ПП", ["mp5", "p90"]),
    ("Винтовки", ["galil", "famas", "ak47", "m4a4", "awp"]),
    ("Дробовики", ["nova", "xm1014"]),
    ("Снаряжение", ["he", "flash", "smoke", "kevlar", "kit"]),
]

PISTOLS = {"glock", "usp", "p250", "deagle"}


def default_loadout(team):
    return ["knife", "usp" if team == "CT" else "glock"]


def weapon_info(key):
    return WEAPONS[key]


def can_buy(key, team, money):
    w = WEAPONS[key]
    if w["price"] > money:
        return False
    if w["team"] not in ("any", team):
        return False
    return True