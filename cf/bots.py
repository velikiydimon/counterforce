"""ИИ ботов: движение, стрельба, плент/дефуз, закупка, гранаты."""

import math
import random

import pygame

from .constants import BOMB_DEFUSE_TIME, BOMB_PLANT_TIME, TEAM_CT, TEAM_T
from .weapons import BUY_MENU, WEAPONS, can_buy


class BotBrain:
    def __init__(self, player):
        self.p = player
        self.think_timer = random.uniform(0, 0.3)
        self.target = None
        self.goal = None
        self.goal_timer = 0.0
        self.strafe = random.choice([-1, 1])
        self.strafe_timer = 0.0
        self.aim_error = random.uniform(0.02, 0.12)
        self.skill = random.uniform(0.6, 1.0)
        self.bought = False
        self.last_seen = None
        self.last_seen_timer = 0.0

    def buy(self, game):
        p = self.p
        if self.bought:
            return
        self.bought = True
        money = p.money
        # броня
        if money >= 650 + 1000 and p.team == TEAM_CT:
            p.money -= 650
            p.give("kevlar")
            money = p.money
        elif money >= 650 + 700:
            p.money -= 650
            p.give("kevlar")
            money = p.money
        # кит для CT
        if p.team == TEAM_CT and money >= 400 + 1500:
            p.money -= 400
            p.give("kit")
            money = p.money
        # основная пушка
        choices = []
        if p.team == TEAM_T:
            choices = [("ak47", 2700), ("galil", 1800), ("mp5", 1500)]
        else:
            choices = [("m4a4", 3100), ("famas", 2250), ("mp5", 1500)]
        for key, price in choices:
            if money >= price:
                p.money -= price
                p.give(key)
                money = p.money
                break
        # пистолет если нет основного (deagle)
        if money >= 700 and random.random() < 0.4:
            p.money -= 700
            p.give("deagle")
            money = p.money
        # гранаты
        for g in ("he", "flash", "smoke"):
            if money >= WEAPONS[g]["price"] and random.random() < 0.6:
                p.money -= WEAPONS[g]["price"]
                p.give(g)
                money = p.money
        p.current = max(0, len(p.weapons) - 1)

    def reset_round(self):
        self.bought = False
        self.target = None
        self.goal = None
        self.goal_timer = 0.0
        self.last_seen = None

    def visible_enemy(self, game):
        p = self.p
        best = None
        best_d = 1e9
        for e in game.players:
            if e is p or not e.alive or e.team == p.team:
                continue
            d = (e.pos - p.pos).length()
            if d > 950:
                continue
            if not game.game_map.line_of_sight(p.pos, e.pos):
                continue
            if d < best_d:
                best_d = d
                best = e
        return best, best_d

    def update(self, dt, game):
        self.dt = dt
        p = self.p
        if not p.alive:
            return
        self.think_timer -= dt
        self.goal_timer -= dt
        self.strafe_timer -= dt
        self.last_seen_timer -= dt
        if self.strafe_timer <= 0:
            self.strafe_timer = random.uniform(0.5, 1.5)
            self.strafe = random.choice([-1, 1])

        enemy, dist = self.visible_enemy(game)
        if enemy:
            self.last_seen = pygame.Vector2(enemy.pos)
            self.last_seen_timer = 2.5
        elif self.last_seen_timer <= 0:
            self.last_seen = None

        if self.think_timer <= 0:
            self.think_timer = 0.2 + random.uniform(0, 0.15)
            self._decide(game, enemy, dist)

        if enemy:
            self.target = enemy
            self._combat(game, enemy, dist, dt)
        else:
            self.target = None
            self._move_to_goal(game, dt)

    def _decide(self, game, enemy, dist):
        p = self.p
        bomb = game.bomb
        if p.team == TEAM_T:
            if bomb.state == "carried" and bomb.carrier == p.id and not enemy:
                site = game.nearest_site(p.pos)
                if site and site.collidepoint(p.pos):
                    self.goal = None
                elif site:
                    self.goal = pygame.Vector2(site.center)
            elif bomb.state == "planted":
                self.goal = pygame.Vector2(bomb.pos) if random.random() < 0.5 else None
            elif enemy is None:
                if bomb.state == "idle" or (bomb.state == "carried" and bomb.carrier != p.id):
                    if self.goal is None or self.goal_timer <= 0:
                        self.goal = pygame.Vector2(game.game_map.bomb_sites[
                            random.randrange(len(game.game_map.bomb_sites))].center)
                        self.goal_timer = random.uniform(4, 8)
        else:
            if bomb.state == "planted":
                self.goal = pygame.Vector2(bomb.pos)
            elif enemy is None:
                if self.goal is None or self.goal_timer <= 0:
                    if random.random() < 0.5:
                        self.goal = pygame.Vector2(random.choice(game.game_map.bomb_sites).center)
                    else:
                        self.goal = pygame.Vector2(random.choice(game.game_map.ct_spawns))
                    self.goal_timer = random.uniform(4, 8)
        if self.goal_timer <= 0:
            self.goal_timer = random.uniform(2, 5)

    def _combat(self, game, enemy, dist, dt):
        p = self.p
        target_angle = math.atan2(enemy.pos.y - p.pos.y, enemy.pos.x - p.pos.x)
        err = self.aim_error * (1.5 if dist > 500 else 1.0)
        desired = target_angle + random.uniform(-err, err) * 0.3
        diff = (desired - p.angle + math.pi) % (2 * math.pi) - math.pi
        p.angle += clamp(diff, -4.5 * dt, 4.5 * dt)
        # движение: стрейф + держать дистанцию
        move = pygame.Vector2(0, 0)
        forward = pygame.Vector2(math.cos(p.angle), math.sin(p.angle))
        side = pygame.Vector2(-forward.y, forward.x) * self.strafe
        if dist > 420:
            move += forward
        elif dist < 180:
            move -= forward * 0.7
        move += side * 0.8
        if move.length() > 0:
            move = move.normalize() * p.speed * self.skill
        p.vel = move
        # стрельба
        if abs(diff) < 0.12 and dist < 950:
            info = p.weapon_info()
            if info.get("melee"):
                if dist < 60:
                    p.shoot(game)
            elif info.get("grenade"):
                if dist > 250 and dist < 700 and random.random() < 0.02:
                    p.shoot(game)
            else:
                if info.get("scope"):
                    if abs(diff) < 0.03:
                        p.shoot(game)
                else:
                    p.shoot(game)
                    if p.ammo.get(p.weapon(), [1])[0] <= 0:
                        p.start_reload()
        # плент/дефуз
        self._objective(game)

    def _move_to_goal(self, game, dt):
        p = self.p
        p.vel = pygame.Vector2(0, 0)
        if self.goal is None:
            # wander
            if random.random() < 0.01:
                p.angle += random.uniform(-1, 1)
            p.vel = pygame.Vector2(math.cos(p.angle), math.sin(p.angle)) * p.speed * 0.4
        else:
            d = self.goal - p.pos
            if d.length() < 40:
                self.goal = None
                self._objective(game)
                return
            dirv = d.normalize()
            target_angle = math.atan2(dirv.y, dirv.x)
            diff = (target_angle - p.angle + math.pi) % (2 * math.pi) - math.pi
            p.angle += clamp(diff, -5 * dt, 5 * dt)
            p.vel = dirv * p.speed * self.skill
            # обход стен: пробуем стороны
            if game.game_map.blocked(p.pos.x + dirv.x * 45, p.pos.y + dirv.y * 45, p.radius):
                side = pygame.Vector2(-dirv.y, dirv.x) * self.strafe
                p.vel = side * p.speed * 0.9
                if random.random() < 0.05:
                    self.strafe *= -1
        self._objective(game)

    def _objective(self, game):
        p = self.p
        bomb = game.bomb
        if p.team == TEAM_T and bomb.state == "carried" and bomb.carrier == p.id:
            site = game.nearest_site(p.pos)
            if site and site.collidepoint(p.pos):
                p.planting = True
                bomb.plant_progress += self.dt
                if bomb.plant_progress >= BOMB_PLANT_TIME:
                    game.plant_bomb(p, site)
            else:
                p.planting = False
        elif p.team == TEAM_CT and bomb.state == "planted":
            if p.pos.distance_to(bomb.pos) < 70:
                p.defusing = True
                bomb.defuse_progress += self.dt
                need = BOMB_DEFUSE_TIME * (0.5 if p.has_kit else 1.0)
                if bomb.defuse_progress >= need:
                    game.defuse_bomb(p)
            else:
                p.defusing = False
        else:
            p.planting = False
            p.defusing = False


def clamp(v, lo, hi):
    return max(lo, min(hi, v))