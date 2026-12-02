"""Сущности: игроки, боты, пули, регдоллы, гранаты, бомба."""

import math
import random

import pygame

from .constants import (
    BOMB_DEFUSE_TIME, BOMB_PLANT_TIME, BOMB_TIMER, GRAVITY, KILL_REWARD,
    PLAYER_RADIUS, PLAYER_SPEED, TEAM_CT, TEAM_T,
)
from .weapons import WEAPONS, default_loadout


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class BloodParticle:
    __slots__ = ("pos", "vel", "life", "size")

    def __init__(self, pos, vel, life=0.6, size=3):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.life = life
        self.size = size

    def update(self, dt):
        self.life -= dt
        self.vel *= 0.92
        self.pos += self.vel * dt
        return self.life > 0


class Ragdoll:
    """Регдолл: тело с физикой ( Verlet-интеграция точек и связей)."""

    def __init__(self, pos, team, color=None, impulse=None):
        self.team = team
        self.color = color
        self.points = []
        self.sticks = []
        x, y = pos
        # точки: голова, грудь, таз, руки, ноги
        pts = [
            (x, y - 18), (x, y - 4), (x, y + 12),
            (x - 14, y + 2), (x + 14, y + 2),
            (x - 9, y + 30), (x + 9, y + 30),
            (x - 14, y - 22), (x + 14, y - 22),
        ]
        for px, py in pts:
            self.points.append({"p": pygame.Vector2(px, py), "pp": pygame.Vector2(px, py)})
        links = [
            (0, 1), (1, 2), (1, 3), (1, 4), (2, 5), (2, 6),
            (0, 7), (0, 8), (3, 7), (4, 8), (0, 2), (3, 4), (5, 6),
        ]
        for a, b in links:
            dist = (self.points[a]["p"] - self.points[b]["p"]).length()
            self.sticks.append((a, b, dist))
        self.life = 12.0
        if impulse:
            for pt in self.points:
                pt["pp"] -= pygame.Vector2(impulse) * random.uniform(0.008, 0.02)

    def update(self, dt, game_map):
        self.life -= dt
        for pt in self.points:
            vel = (pt["p"] - pt["pp"]) * 0.985
            pt["pp"] = pygame.Vector2(pt["p"])
            pt["p"] += vel + pygame.Vector2(0, GRAVITY) * dt * dt
        for _ in range(4):
            for a, b, dist in self.sticks:
                pa, pb = self.points[a]["p"], self.points[b]["p"]
                delta = pb - pa
                d = delta.length() or 0.001
                diff = (d - dist) / d
                off = delta * 0.5 * diff
                pa += off
                pb -= off
            for pt in self.points:
                p = pt["p"]
                r = 5
                if p.x < r:
                    p.x = r
                if p.x > game_map.w - r:
                    p.x = game_map.w - r
                if p.y < r:
                    p.y = r
                if p.y > game_map.h - r:
                    p.y = game_map.h - r
                if game_map.blocked(p.x, p.y, r):
                    pt["p"] = pygame.Vector2(pt["pp"])
        return self.life > 0

    def draw(self, surf, cam, settings):
        col = self.color or ((90, 150, 220) if self.team == TEAM_CT else (215, 150, 70))
        dark = tuple(max(0, c - 45) for c in col)
        pts = [cam.apply(p["p"]) for p in self.points]
        for a, b in [(1, 3), (1, 4), (2, 5), (2, 6), (0, 1), (1, 2), (0, 7), (0, 8)]:
            pygame.draw.line(surf, dark, pts[a], pts[b], 5)
        pygame.draw.circle(surf, col, pts[0], 7)
        pygame.draw.circle(surf, dark, pts[0], 7, 2)


class Grenade:
    def __init__(self, pos, vel, kind, owner_team, owner_id):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.kind = kind  # he, flash, smoke
        self.team = owner_team
        self.owner = owner_id
        self.timer = 1.6
        self.radius = 7
        self.alive = True

    def update(self, dt, game_map, game):
        self.timer -= dt
        self.vel.y += GRAVITY * 0.5 * dt
        self.vel *= 0.995
        nxt = self.pos + self.vel * dt
        if game_map.blocked(nxt.x, self.pos.y, self.radius):
            self.vel.x *= -0.55
            self.vel *= 0.8
        else:
            self.pos.x = nxt.x
        if game_map.blocked(self.pos.x, nxt.y, self.radius):
            self.vel.y *= -0.55
            self.vel *= 0.8
        else:
            self.pos.y = nxt.y
        if self.timer <= 0:
            self.alive = False
            game.grenade_explode(self)
        return self.alive

    def draw(self, surf, cam):
        p = cam.apply(self.pos)
        col = {"he": (80, 110, 70), "flash": (220, 220, 200), "smoke": (160, 160, 170)}[self.kind]
        pygame.draw.circle(surf, col, p, self.radius)
        pygame.draw.circle(surf, (40, 40, 40), p, self.radius, 2)


class Bomb:
    def __init__(self):
        self.state = "idle"  # idle, carried, planted, defused
        self.carrier = None
        self.pos = pygame.Vector2(0, 0)
        self.site = None
        self.timer = BOMB_TIMER
        self.plant_progress = 0.0
        self.defuse_progress = 0.0
        self.planted_by = None
        self.beep_timer = 0.0

    def reset(self):
        self.__init__()

    def update(self, dt, game):
        if self.state == "planted":
            self.timer -= dt
            self.beep_timer -= dt
            if self.beep_timer <= 0:
                self.beep_timer = 0.25 if self.timer < 10 else (0.5 if self.timer < 20 else 1.0)
                game.sound.play("beep", 0.6)
            if self.timer <= 0:
                self.state = "exploded"
                game.on_bomb_exploded()


class SmokeCloud:
    def __init__(self, pos):
        self.pos = pygame.Vector2(pos)
        self.life = 14.0
        self.radius = 12

    def update(self, dt):
        self.life -= dt
        self.radius = min(130, self.radius + 90 * dt)
        return self.life > 0

    def draw(self, surf, cam):
        p = cam.apply(self.pos)
        s = pygame.Surface((int(self.radius * 2), int(self.radius * 2)), pygame.SRCALPHA)
        pygame.draw.circle(s, (180, 180, 190, 130), (int(self.radius), int(self.radius)), int(self.radius))
        surf.blit(s, (p[0] - self.radius, p[1] - self.radius))


class Bullet:
    __slots__ = ("pos", "vel", "damage", "team", "owner", "life", "trail")

    def __init__(self, pos, angle, speed, damage, team, owner):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * speed
        self.damage = damage
        self.team = team
        self.owner = owner
        self.life = 1.4
        self.trail = [pygame.Vector2(pos)]

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0:
            return False
        steps = max(1, int(self.vel.length() * dt / 20))
        step = self.vel * dt / steps
        for _ in range(steps):
            self.pos += step
            if game.game_map.blocked(self.pos.x, self.pos.y, 2):
                game.spawn_impact(self.pos)
                return False
            hit = game.hit_players(self)
            if hit:
                return False
        self.trail.append(pygame.Vector2(self.pos))
        if len(self.trail) > 5:
            self.trail.pop(0)
        return True

    def draw(self, surf, cam):
        if len(self.trail) >= 2:
            pts = [cam.apply(p) for p in self.trail]
            pygame.draw.lines(surf, (255, 230, 150), False, pts, 2)


class Player:
    _next_id = 1

    def __init__(self, name, team, pos, is_bot=False, pid=None):
        self.id = pid or Player._next_id
        Player._next_id = max(Player._next_id, self.id + 1)
        self.name = name
        self.team = team
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(0, 0)
        self.angle = 0.0
        self.hp = 100
        self.armor = 0
        self.alive = True
        self.is_bot = is_bot
        self.kills = 0
        self.deaths = 0
        self.money = 800
        self.has_kit = False
        self.weapons = default_loadout(team)
        self.current = 1
        self.ammo = {}
        for w in self.weapons:
            info = WEAPONS[w]
            self.ammo[w] = [info["mag"], info["reserve"]]
        self.grenades = {"he": 0, "flash": 0, "smoke": 0}
        self.fire_cd = 0.0
        self.reload_timer = 0.0
        self.flash_timer = 0.0
        self.respawn_timer = 0.0
        self.planting = False
        self.defusing = False
        self.radius = PLAYER_RADIUS
        self.speed = PLAYER_SPEED
        self.bot_state = {}
        self.net_target = None
        self.step_timer = 0.0

    # --- оружие ---
    def weapon(self):
        if not self.weapons:
            return "knife"
        self.current = clamp(self.current, 0, len(self.weapons) - 1)
        return self.weapons[self.current]

    def weapon_info(self):
        return WEAPONS[self.weapon()]

    def give(self, key):
        info = WEAPONS[key]
        if info.get("grenade"):
            if self.grenades.get(key, 0) >= 1:
                return False
            self.grenades[key] = self.grenades.get(key, 0) + 1
            if key not in self.weapons:
                self.weapons.append(key)
                self.ammo[key] = [1, 0]
            return True
        if info.get("armor"):
            self.armor = min(100, self.armor + 100)
            return True
        if info.get("kit"):
            self.has_kit = True
            return True
        if key in self.weapons:
            self.ammo[key][1] += info["reserve"]
            return True
        self.weapons.append(key)
        self.ammo[key] = [info["mag"], info["reserve"]]
        if info.get("scope"):
            self.current = len(self.weapons) - 1
        elif key in PISTOLS:
            self.current = self.weapons.index(key)
        else:
            self.current = len(self.weapons) - 1
        return True

    def switch(self, slot):
        if 0 <= slot < len(self.weapons):
            self.current = slot
            self.reload_timer = 0.0

    def start_reload(self):
        info = self.weapon_info()
        if info.get("melee") or info.get("grenade"):
            return
        if self.reload_timer > 0:
            return
        mag, reserve = self.ammo[self.weapon()]
        if mag >= info["mag"] or reserve <= 0:
            return
        self.reload_timer = info["reload"]

    def update_reload(self, dt):
        if self.reload_timer > 0:
            self.reload_timer -= dt
            if self.reload_timer <= 0:
                self.reload_timer = 0
                info = self.weapon_info()
                mag, reserve = self.ammo[self.weapon()]
                need = info["mag"] - mag
                take = min(need, reserve)
                self.ammo[self.weapon()] = [mag + take, reserve - take]

    def can_shoot(self):
        if not self.alive or self.fire_cd > 0 or self.reload_timer > 0:
            return False
        info = self.weapon_info()
        if info.get("melee") or info.get("grenade"):
            return True
        return self.ammo[self.weapon()][0] > 0

    def shoot(self, game):
        if game.round_state != "live":
            return False
        if not self.can_shoot():
            return False
        key = self.weapon()
        info = self.weapon_info()
        self.fire_cd = info["fire_rate"]
        if info.get("melee"):
            self.melee(game)
            return True
        if info.get("grenade"):
            if self.grenades.get(key, 0) <= 0:
                return False
            self.grenades[key] -= 1
            if self.grenades[key] <= 0:
                self.weapons.remove(key)
                self.current = max(0, self.current - 1)
            game.throw_grenade(self, key)
            return True
        self.ammo[key][0] -= 1
        if self.ammo[key][0] <= 0:
            self.start_reload()
        for _ in range(info["pellets"]):
            spread = info["spread"] * (1.6 if self.vel.length() > 40 else 1.0)
            ang = self.angle + random.uniform(-spread, spread)
            muzzle = self.pos + pygame.Vector2(math.cos(self.angle), math.sin(self.angle)) * 22
            game.bullets.append(Bullet(muzzle, ang, info["bullet_speed"], info["damage"],
                                       self.team, self.id))
        game.sound.play("shot_awp" if key == "awp" else
                        "shot_heavy" if key in ("ak47", "m4a4", "galil", "famas") else "shot")
        game.muzzle_flashes.append([pygame.Vector2(self.pos), self.angle, 0.05])
        # отдача
        self.angle += random.uniform(-0.008, 0.008)
        return True

    def melee(self, game):
        info = self.weapon_info()
        for p in game.players:
            if p is self or not p.alive or p.team == self.team:
                continue
            d = p.pos - self.pos
            if d.length() < 70 and abs(math.atan2(d.y, d.x) - self.angle) < 1.0:
                game.damage_player(p, info["damage"], self)
                game.sound.play("hit")
                return

    # --- движение ---
    def update(self, dt, game):
        self.fire_cd = max(0.0, self.fire_cd - dt)
        self.flash_timer = max(0.0, self.flash_timer - dt)
        self.step_timer -= dt
        self.update_reload(dt)
        if not self.alive:
            return
        if self.net_target is not None:
            self.pos += (self.net_target - self.pos) * min(1.0, dt * 12)
            return
        if self.vel.length() > 0:
            self.pos = game.game_map.move_circle(self.pos, self.vel * dt, self.radius)

    def take_damage(self, dmg, game, attacker=None, friendly=False):
        if not self.alive:
            return
        if self.armor > 0:
            absorbed = min(self.armor, dmg * 0.5)
            self.armor -= absorbed
            dmg -= absorbed
        self.hp -= dmg
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            self.deaths += 1
            game.on_player_death(self, attacker)

    def respawn(self, pos):
        self.pos = pygame.Vector2(pos)
        self.hp = 100
        self.alive = True
        self.vel = pygame.Vector2(0, 0)
        self.fire_cd = 0
        self.reload_timer = 0
        self.flash_timer = 0

    def reset_round(self, game):
        self.alive = True
        self.hp = 100
        self.armor = 0
        self.vel = pygame.Vector2(0, 0)
        self.fire_cd = 0
        self.reload_timer = 0
        self.flash_timer = 0
        self.planting = False
        self.defusing = False
        self.has_kit = False
        self.weapons = default_loadout(self.team)
        self.current = 1
        self.ammo = {}
        for w in self.weapons:
            info = WEAPONS[w]
            self.ammo[w] = [info["mag"], info["reserve"]]
        self.grenades = {"he": 0, "flash": 0, "smoke": 0}
        self.pos = game.game_map.spawn_for(self.team)
        if game.bomb.state == "carried" and game.bomb.carrier == self.id:
            game.bomb.reset()

    def to_net(self):
        return {
            "x": round(self.pos.x, 1), "y": round(self.pos.y, 1),
            "a": round(self.angle, 3), "hp": int(self.hp),
            "alive": self.alive, "w": self.weapon(),
            "team": self.team, "name": self.name,
            "kills": self.kills, "deaths": self.deaths,
        }


PISTOLS = {"glock", "usp", "p250", "deagle"}