"""Игровой матч: раунды, бомба, урон по своим, регдоллы, синхронизация."""

import math
import random
import time

import pygame

from .bots import BotBrain
from .constants import (
    BOMB_DEFUSE_TIME, BOMB_PLANT_TIME, BOMB_TIMER, FREEZE_TIME, GRAVITY,
    KILL_REWARD, LOSE_REWARD, MAX_MONEY, RESPAWN_DELAY, ROUND_TIME,
    ROUNDS_TO_WIN, TEAM_CT, TEAM_T, WIN_REWARD,
)
from .entities import Bomb, Bullet, Grenade, Player, Ragdoll, SmokeCloud
from .maps import get_map
from .weapons import WEAPONS


class Camera:
    def __init__(self, w, h, map_w, map_h):
        self.w, self.h = w, h
        self.map_w, self.map_h = map_w, map_h
        self.x = 0.0
        self.y = 0.0

    def follow(self, pos):
        self.x = pos.x - self.w / 2
        self.y = pos.y - self.h / 2
        self.x = max(0, min(self.map_w - self.w, self.x))
        self.y = max(0, min(self.map_h - self.h, self.y))

    def apply(self, pos):
        return (int(pos[0] - self.x), int(pos[1] - self.y))

    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)


class Game:
    def __init__(self, app, mode="bots", match_id=None, online=False, is_host=True,
                 human_team=TEAM_CT, player_name="Player", server=None):
        self.app = app
        self.settings = app.settings
        self.sound = app.sound
        self.mode = mode
        self.online = online
        self.is_host = is_host
        self.match_id = match_id
        self.server = server  # net.Firebase
        self.game_map = get_map("dust2")
        self.cam = Camera(app.width, app.height, self.game_map.w, self.game_map.h)
        self.players = []
        self.bullets = []
        self.grenades = []
        self.ragdolls = []
        self.smokes = []
        self.particles = []
        self.muzzle_flashes = []
        self.impacts = []
        self.bomb = Bomb()
        self.human = None
        self.human_team = human_team
        self.score = {TEAM_CT: 0, TEAM_T: 0}
        self.round_no = 1
        self.round_state = "freeze"  # freeze, live, end, gameover
        self.round_timer = ROUND_TIME
        self.freeze_timer = FREEZE_TIME
        self.end_timer = 0.0
        self.message = ""
        self.message_timer = 0.0
        self.winner = None
        self.match_over = False
        self.buy_open = False
        self.chat = []
        self.killfeed = []
        self.damage_flash = 0.0
        self.bomb_exploded_flash = 0.0
        self.net_timer = 0.0
        self.net_events = []
        self.last_event_keys = set()
        self.remote_players = {}
        self.started_at = time.time()
        self.stats_sent = False
        self.net_last_ok = time.monotonic()
        self.net_status = "Ожидание соединения"
        self.net_revision = 0
        self.net_received_revision = -1
        self.net_busy = False
        self.commands = {}
        self.local_action = None
        self.action_seq = 0
        self.seen_actions = {}
        self.setup_match()

    # ---------- setup ----------
    def add_player(self, name, team, is_bot, pid=None, human=False):
        pos = self.game_map.spawn_for(team)
        p = Player(name, team, pos, is_bot=is_bot, pid=pid)
        self.players.append(p)
        if human:
            self.human = p
        if is_bot:
            p.bot = BotBrain(p)
        p.money = 800
        return p

    def setup_match(self):
        self.players = []
        self.ragdolls = []
        self.bullets = []
        self.grenades = []
        self.smokes = []
        self.bomb.reset()
        if self.mode == "bots":
            self.add_player(self.settings.get("player_name"), self.human_team, False, human=True)
            for team in (TEAM_CT, TEAM_T):
                for i in range(5 - int(team == self.human_team)):
                    self.add_player(f"{team} Bot {i+1}", team, True)
        elif self.mode == "online":
            self.setup_online()
        self.reset_round(first=True)

    def setup_online(self):
        roster = dict(self.app.roster)
        counts = {TEAM_CT: 0, TEAM_T: 0}
        for index, (name, team) in enumerate(sorted(roster.items())):
            self.add_player(name, team, False, pid=index + 1,
                            human=name == self.app.username)
            counts[team] += 1
        for team in (TEAM_CT, TEAM_T):
            for i in range(max(0, 5 - counts[team])):
                self.add_player(f"{team} Bot {i + 1}", team, True,
                                pid=100 + (0 if team == TEAM_CT else 10) + i)

    def reset_round(self, first=False):
        self.round_state = "freeze"
        self.round_timer = ROUND_TIME
        self.freeze_timer = FREEZE_TIME
        self.bullets = []
        self.grenades = []
        self.smokes = []
        self.muzzle_flashes = []
        self.impacts = []
        self.bomb.reset()
        for p in self.players:
            p.reset_round(self)
            if p.is_bot:
                p.bot.reset_round()
                if not first:
                    p.bot.buy(self)
        if first:
            for p in self.players:
                if p.is_bot:
                    p.bot.buy(self)
        terrorists = [p for p in self.players if p.team == TEAM_T]
        if terrorists:
            self.bomb.state = "carried"
            self.bomb.carrier = terrorists[0].id
            self.bomb.pos = pygame.Vector2(terrorists[0].pos)
        self.buy_open = False
        self.message = f"Раунд {self.round_no}"
        self.message_timer = 2.0

    def next_round(self):
        self.round_no += 1
        if self.score[TEAM_CT] >= ROUNDS_TO_WIN or self.score[TEAM_T] >= ROUNDS_TO_WIN:
            self.match_over = True
            self.winner = TEAM_CT if self.score[TEAM_CT] > self.score[TEAM_T] else TEAM_T
            self.round_state = "gameover"
            self.sound.play("win")
            if not self.stats_sent:
                self.stats_sent = True
                if self.app.username:
                    self.app.worker.submit(
                        self.server.add_stats if self.server else (lambda *a, **k: None),
                        None, self.app.username,
                        self.winner == self.human_team,
                        self.human.kills if self.human else 0)
            return
        self.reset_round()

    # ---------- события ----------
    def say(self, text, color=(235, 235, 235)):
        self.chat.append((text, color, time.time()))
        self.chat = self.chat[-6:]

    def feed(self, text, color=(235, 235, 235)):
        self.killfeed.append((text, color, time.time()))
        self.killfeed = self.killfeed[-5:]

    def on_player_death(self, victim, attacker):
        self.sound.play("death")
        if self.settings.get("ragdoll"):
            impulse = None
            if attacker:
                delta = victim.pos - attacker.pos
                impulse = delta.normalize() * 240 if delta.length_squared() else pygame.Vector2(80, 0)
            self.ragdolls.append(Ragdoll(victim.pos, victim.team, impulse=impulse))
        if self.settings.get("blood"):
            self.spawn_blood(victim.pos, 26)
        if attacker and attacker is not victim:
            attacker.kills += 1
            attacker.money = min(MAX_MONEY, attacker.money + KILL_REWARD)
            if attacker.team != victim.team:
                self.feed(f"{attacker.name}  [{'тиммейт' if attacker.team == victim.team else '☠'}]  {victim.name}",
                          (220, 90, 90) if attacker.team != victim.team else (240, 170, 70))
            else:
                self.feed(f"{attacker.name} убил своего {victim.name}", (240, 170, 70))
        else:
            self.feed(f"{victim.name} погиб", (160, 160, 160))
        if self.online:
            self.net_events.append({"t": "kill", "victim": victim.id, "attacker": attacker.id if attacker else 0,
                                    "ts": time.time()})
        if self.bomb.state == "carried" and self.bomb.carrier == victim.id:
            others = [p for p in self.players if p.alive and p.team == TEAM_T]
            if others:
                self.bomb.carrier = others[0].id
        self.check_round_end()

    def damage_player(self, victim, dmg, attacker=None, friendly=True):
        """Урон с учётом огня по своим."""
        if not victim.alive:
            return
        if attacker and attacker.team == victim.team and not friendly:
            return
        victim.take_damage(dmg, self, attacker)
        if victim is self.human:
            self.damage_flash = 0.25
            self.sound.play("hurt")
        if attacker and attacker is self.human and victim is not self.human:
            self.sound.play("hit")
        if self.settings.get("blood") and victim.alive:
            self.spawn_blood(victim.pos, 5)

    def hit_players(self, bullet):
        for p in self.players:
            if not p.alive or p.id == bullet.owner:
                continue
            if (p.pos - bullet.pos).length() <= p.radius + 3:
                attacker = self.get_player(bullet.owner)
                # огонь по своим включён
                self.damage_player(p, bullet.damage, attacker, friendly=True)
                if self.settings.get("blood"):
                    self.spawn_blood(bullet.pos, 7)
                return True
        return False

    def get_player(self, pid):
        for p in self.players:
            if p.id == pid:
                return p
        return None

    def spawn_blood(self, pos, count):
        for _ in range(count):
            ang = random.uniform(0, math.pi * 2)
            sp = random.uniform(30, 240)
            self.particles.append({
                "pos": pygame.Vector2(pos),
                "vel": pygame.Vector2(math.cos(ang) * sp, math.sin(ang) * sp),
                "life": random.uniform(0.3, 0.9),
                "size": random.randint(2, 5),
            })

    def spawn_impact(self, pos):
        self.impacts.append([pygame.Vector2(pos), 0.15])

    def throw_grenade(self, player, kind):
        ang = player.angle
        pos = player.pos + pygame.Vector2(math.cos(ang), math.sin(ang)) * 24
        vel = pygame.Vector2(math.cos(ang), math.sin(ang)) * WEAPONS[kind]["bullet_speed"]
        self.grenades.append(Grenade(pos, vel, kind, player.team, player.id))
        self.sound.play("shot")

    def grenade_explode(self, grenade):
        if grenade.kind == "he":
            self.sound.play("explode")
            self.bomb_exploded_flash = 0.12
            for p in self.players:
                if not p.alive:
                    continue
                d = p.pos.distance_to(grenade.pos)
                if d < 260:
                    dmg = 95 * (1 - d / 300)
                    self.damage_player(p, dmg, self.get_player(grenade.owner), friendly=True)
            self.spawn_blood(grenade.pos, 8)
        elif grenade.kind == "flash":
            self.sound.play("shot")
            for p in self.players:
                if not p.alive:
                    continue
                d = p.pos.distance_to(grenade.pos)
                if d < 650 and self.game_map.line_of_sight(grenade.pos, p.pos):
                    p.flash_timer = min(3.5, 3.5 * (1 - d / 900) + 0.5)
        elif grenade.kind == "smoke":
            self.smokes.append(SmokeCloud(grenade.pos))
            self.sound.play("shot")
        if self.online:
            self.net_events.append({"t": "nade", "kind": grenade.kind,
                                    "x": grenade.pos.x, "y": grenade.pos.y, "ts": time.time()})

    # ---------- бомба ----------
    def nearest_site(self, pos):
        best = None
        bd = 1e9
        for s in self.game_map.bomb_sites:
            d = pygame.Vector2(s.center).distance_to(pos)
            if d < bd:
                bd = d
                best = s
        return best

    def plant_bomb(self, player, site):
        if self.bomb.state != "carried":
            return
        self.bomb.state = "planted"
        self.bomb.pos = pygame.Vector2(site.center)
        self.bomb.site = site
        self.bomb.timer = BOMB_TIMER
        self.bomb.planted_by = player.id
        player.planting = False
        self.bomb.plant_progress = 0
        self.sound.play("plant")
        self.say(f"Бомба установлена на {chr(65 + self.game_map.bomb_sites.index(site))}!", (220, 90, 90))
        if self.online:
            self.net_events.append({"t": "plant", "x": self.bomb.pos.x, "y": self.bomb.pos.y,
                                    "ts": time.time()})

    def defuse_bomb(self, player):
        if self.bomb.state != "planted":
            return
        self.bomb.state = "defused"
        self.bomb.defuse_progress = 0
        player.defusing = False
        self.sound.play("defuse")
        self.say("Бомба обезврежена!", (90, 200, 110))
        self.end_round(TEAM_CT, "Бомба обезврежена")

    def on_bomb_exploded(self):
        self.sound.play("explode")
        self.bomb_exploded_flash = 0.8
        for p in self.players:
            if p.alive and p.pos.distance_to(self.bomb.pos) < 700:
                p.take_damage(200, self, None)
        self.spawn_blood(self.bomb.pos, 30)
        self.end_round(TEAM_T, "Бомба взорвалась")

    # ---------- раунды ----------
    def end_round(self, winner, reason):
        if self.round_state != "live":
            return
        self.round_state = "end"
        self.end_timer = 4.0
        self.score[winner] += 1
        self.message = f"{'CT' if winner == TEAM_CT else 'T'} победили — {reason}"
        self.message_timer = 4.0
        for p in self.players:
            if p.team == winner:
                p.money = min(MAX_MONEY, p.money + WIN_REWARD)
            else:
                p.money = min(MAX_MONEY, p.money + LOSE_REWARD)
        self.feed(self.message, (90, 200, 110) if winner == self.human_team else (220, 90, 90))
        if self.online:
            self.net_events.append({"t": "round", "winner": winner, "reason": reason, "ts": time.time()})

    def check_round_end(self):
        if self.round_state != "live":
            return
        if self.bomb.state == "planted":
            return
        ct = any(p.alive and p.team == TEAM_CT for p in self.players)
        t = any(p.alive and p.team == TEAM_T for p in self.players)
        if not ct and t:
            self.end_round(TEAM_T, "CT уничтожены")
        elif not t and ct:
            self.end_round(TEAM_CT, "T уничтожены")
        elif not ct and not t:
            self.end_round(TEAM_CT, "Ничья")

    def time_expired(self):
        if self.bomb.state == "planted":
            return
        self.end_round(TEAM_CT, "Время вышло")

    # ---------- update ----------
    def update(self, dt):
        self.dt = dt
        if self.online and not self.is_host:
            self.update_net(dt)
            if self.human:
                self.cam.follow(self.human.pos)
            return
        if self.online:
            self.apply_commands(dt)
        if self.match_over:
            self.update_net(dt)
            return
        self.damage_flash = max(0, self.damage_flash - dt)
        self.bomb_exploded_flash = max(0, self.bomb_exploded_flash - dt)
        self.message_timer = max(0, self.message_timer - dt)
        for i in self.impacts:
            i[1] -= dt
        self.impacts = [i for i in self.impacts if i[1] > 0]
        for m in self.muzzle_flashes:
            m[2] -= dt
        self.muzzle_flashes = [m for m in self.muzzle_flashes if m[2] > 0]
        for p in self.particles:
            p["life"] -= dt
            p["vel"] *= 0.9
            p["pos"] += p["vel"] * dt
        self.particles = [p for p in self.particles if p["life"] > 0]
        self.ragdolls = [r for r in self.ragdolls if r.update(dt, self.game_map)]
        self.smokes = [s for s in self.smokes if s.update(dt)]

        if self.round_state == "freeze":
            self.freeze_timer -= dt
            if self.freeze_timer <= 0:
                self.round_state = "live"
                self.buy_open = False
                self.say("Раунд начался!", (90, 200, 110))
        elif self.round_state == "live":
            self.round_timer -= dt
            if self.round_timer <= 0:
                self.time_expired()
            if not any(p.planting for p in self.players):
                self.bomb.plant_progress = 0
            if not any(p.defusing for p in self.players):
                self.bomb.defuse_progress = 0
            self.bomb.update(dt, self)
        elif self.round_state == "end":
            self.end_timer -= dt
            if self.end_timer <= 0:
                self.next_round()
            self.update_net(dt)
            return
        elif self.round_state == "gameover":
            return

        for p in self.players:
            if self.round_state == "freeze":
                p.vel.update(0, 0)
            if p.is_bot and self.round_state == "live":
                p.bot.update(dt, self)
            p.update(dt, self)
            if p is self.human:
                self.update_human(p, dt)
            if not p.alive and self.mode == "bots":
                p.respawn_timer += dt
                if p.respawn_timer >= RESPAWN_DELAY and self.round_state == "live" and self.bomb.state != "planted":
                    p.respawn(self.game_map.spawn_for(p.team))
                    p.respawn_timer = 0
            if p.alive:
                p.respawn_timer = 0
            if self.bomb.state == "carried" and self.bomb.carrier == p.id:
                self.bomb.pos = pygame.Vector2(p.pos)

        self.bullets = [b for b in self.bullets if b.update(dt, self)]
        self.grenades = [g for g in self.grenades if g.update(dt, self.game_map, self)]

        if self.human:
            self.cam.follow(self.human.pos)
        self.update_net(dt)

    def update_human(self, p, dt):
        if not p.alive or self.round_state != "live" or self.buy_open:
            p.vel.update(0, 0)
            return
        keys = pygame.key.get_pressed()
        move = pygame.Vector2(0, 0)
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            move.y -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            move.y += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            move.x -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            move.x += 1
        if move.length() > 0:
            move = move.normalize() * p.speed
        p.vel = move
        mx, my = pygame.mouse.get_pos()
        world = pygame.Vector2(mx + self.cam.x, my + self.cam.y)
        p.angle = math.atan2(world.y - p.pos.y, world.x - p.pos.x)
        mouse = pygame.mouse.get_pressed()
        if mouse[0]:
            if p.weapon_info().get("auto"):
                p.shoot(self)
            elif not getattr(self, "_mouse_held", False):
                p.shoot(self)
        self._mouse_held = mouse[0]
        if keys[pygame.K_r]:
            p.start_reload()
        # установка / разминирование
        if self.round_state == "live":
            if keys[pygame.K_e]:
                self.human_use(p)
            else:
                p.planting = False
                p.defusing = False

    def human_use(self, p):
        if p.team == TEAM_T and self.bomb.state == "carried" and self.bomb.carrier == p.id:
            site = self.nearest_site(p.pos)
            if site and site.collidepoint(p.pos):
                p.planting = True
                self.bomb.plant_progress += self.dt
                if self.bomb.plant_progress >= BOMB_PLANT_TIME:
                    self.plant_bomb(p, site)
            else:
                p.planting = False
        elif p.team == TEAM_CT and self.bomb.state == "planted":
            if p.pos.distance_to(self.bomb.pos) < 75:
                p.defusing = True
                need = BOMB_DEFUSE_TIME * (0.5 if p.has_kit else 1.0)
                self.bomb.defuse_progress += self.dt
                if self.bomb.defuse_progress >= need:
                    self.defuse_bomb(p)
            else:
                p.defusing = False

    def handle_key(self, key):
        if self.online and not self.is_host and key != pygame.K_b:
            self.action_seq += 1
            self.local_action = {"seq": self.action_seq, "key": key}
            return
        if not self.human:
            return
        p = self.human
        if key == pygame.K_b and self.round_state == "freeze":
            self.buy_open = not self.buy_open
        if key == pygame.K_ESCAPE:
            self.buy_open = False
        if key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5):
            p.switch(key - pygame.K_1)
        if key == pygame.K_q:
            p.switch((p.current + 1) % len(p.weapons))
        if key == pygame.K_g:
            for i, w in enumerate(p.weapons):
                if w in ("he", "flash", "smoke"):
                    p.switch(i)
                    p.shoot(self)
                    break

    def buy(self, key):
        if self.online and not self.is_host:
            self.action_seq += 1
            self.local_action = {"seq": self.action_seq, "buy": key}
            return True, "Запрос закупки отправлен"
        p = self.human
        if not p or self.round_state != "freeze":
            return False, "Закупка только в начале раунда"
        from .weapons import can_buy
        info = WEAPONS[key]
        if not can_buy(key, p.team, p.money):
            return False, "Недостаточно денег / недоступно"
        if not p.give(key):
            return False, "Уже есть"
        p.money -= info["price"]
        self.sound.play("buy")
        return True, f"Куплено: {info['name']}"

    # ---------- online ----------
    def input_state(self):
        keys = pygame.key.get_pressed()
        if self.app.screen is not None:
            return {"dx": 0, "dy": 0, "fire": False, "use": False, "ts": time.time()}
        mx, my = pygame.mouse.get_pos()
        return {"dx": int(keys[pygame.K_d]) - int(keys[pygame.K_a]),
                "dy": int(keys[pygame.K_s]) - int(keys[pygame.K_w]),
                "a": math.atan2(my + self.cam.y - self.human.pos.y,
                                mx + self.cam.x - self.human.pos.x),
                "fire": bool(pygame.mouse.get_pressed()[0]) and not self.buy_open,
                "reload": bool(keys[pygame.K_r]), "use": bool(keys[pygame.K_e]),
                "action": self.local_action, "ts": time.time()}

    def apply_commands(self, dt):
        for pid, cmd in list(self.commands.items()):
            if not str(pid).isdigit() or not isinstance(cmd, dict):
                continue
            p = self.get_player(int(pid))
            if not p or p is self.human or p.is_bot:
                continue
            if time.time() - cmd.get("ts", 0) > 3:
                p.vel.update(0, 0)
                continue
            if self.round_state == "live" and p.alive:
                move = pygame.Vector2(cmd.get("dx", 0), cmd.get("dy", 0))
                p.vel = move.normalize() * p.speed if move.length_squared() else move
                p.angle = float(cmd.get("a", 0))
                if cmd.get("fire"):
                    p.shoot(self)
                if cmd.get("reload"):
                    p.start_reload()
                p.planting = p.defusing = False
                if cmd.get("use"):
                    self.human_use(p)
            action = cmd.get("action") or {}
            seq = action.get("seq", 0)
            if seq > self.seen_actions.get(pid, 0):
                self.seen_actions[pid] = seq
                original = self.human
                self.human = p
                try:
                    if action.get("buy") in WEAPONS:
                        self.buy(action["buy"])
                    elif "key" in action:
                        self.handle_key(action["key"])
                finally:
                    self.human = original

    def snapshot(self):
        self.net_revision += 1
        return {"revision": self.net_revision, "acks": self.seen_actions.copy(),"players": {str(p.id): dict(p.to_net(), money=p.money, armor=p.armor,
                weapons=p.weapons, ammo=p.ammo, current=p.current, grenades=p.grenades)
                for p in self.players},
                "round": self.round_state, "timer": self.round_timer,
                "freeze": self.freeze_timer, "score": self.score, "number": self.round_no,
                "over": self.match_over, "message": self.message,
                "bullets": [{"x": b.pos.x, "y": b.pos.y, "vx": b.vel.x, "vy": b.vel.y,
                             "owner": b.owner, "team": b.team} for b in self.bullets],
                "smokes": [{"x": v.pos.x, "y": v.pos.y, "r": v.radius} for v in self.smokes],
                "bomb": {"state": self.bomb.state, "carrier": self.bomb.carrier,
                         "x": self.bomb.pos.x, "y": self.bomb.pos.y, "timer": self.bomb.timer}}

    def update_net(self, dt):
        if not self.online or self.net_busy:
            return
        self.net_timer -= dt
        if self.net_timer > 0:
            return
        self.net_timer = .05
        self.net_busy = True
        self.net_events.clear()
        snapshot = self.snapshot() if self.is_host else None
        command = self.input_state() if not self.is_host else None
        def exchange():
            if self.is_host:
                result = self.server.put(f"matches/{self.match_id}/snapshot", snapshot)
                if result is None:
                    return None
                inputs = self.server.get(f"matches/{self.match_id}/inputs")
                if self.server.last_error:
                    return None
                if isinstance(inputs, list):
                    inputs = {str(i): v for i, v in enumerate(inputs) if v is not None}
                return inputs or {}
            if self.server.put(f"matches/{self.match_id}/inputs/{self.human.id}", command) is None:
                return None
            return self.server.get(f"matches/{self.match_id}/snapshot")
        self.app.worker.submit(exchange, self.receive_net)

    def receive_net(self, data):
        self.net_busy = False
        if not isinstance(data, dict):
            self.net_status = self.server.last_error or "Ожидание хоста / повторное подключение"
            return
        self.net_status = ""
        if self.is_host:
            self.net_last_ok = time.monotonic()
            self.commands = data
            return
        revision = data.get("revision", 0)
        if revision <= self.net_received_revision:
            return
        self.net_received_revision = revision
        self.net_last_ok = time.monotonic()
        self.bullets = []
        for st in data.get("bullets") or []:
            b = Bullet((st["x"], st["y"]), math.atan2(st["vy"], st["vx"]),
                       math.hypot(st["vx"], st["vy"]), 0, st["team"], st["owner"])
            b.trail = [b.pos - b.vel * .025, pygame.Vector2(b.pos)]
            self.bullets.append(b)
        self.smokes = []
        for st in data.get("smokes") or []:
            smoke = SmokeCloud((st["x"], st["y"]))
            smoke.radius = st["r"]
            self.smokes.append(smoke)
        for pid, st in (data.get("players") or {}).items():
            p = self.get_player(int(pid))
            if not p:
                continue
            if p.alive and not st["alive"]:
                if self.settings.get("ragdoll"):
                    self.ragdolls.append(Ragdoll(p.pos, p.team))
                if self.settings.get("blood"):
                    self.spawn_blood(p.pos, 20)
            p.pos.update(st["x"], st["y"])
            p.angle, p.hp, p.alive = st["a"], st["hp"], st["alive"]
            for attr in ("money", "armor", "weapons", "ammo", "current", "grenades", "kills", "deaths"):
                if attr in st:
                    value = st[attr]
                    if value is None and attr in ("ammo", "grenades"):
                        value = {}
                    setattr(p, attr, value)
        self.round_state = data["round"]
        self.round_timer, self.freeze_timer = data["timer"], data["freeze"]
        self.score, self.round_no = data["score"], data["number"]
        self.match_over = data["over"]
        self.message, self.message_timer = data["message"], 1
        bomb = data["bomb"]
        self.bomb.state, self.bomb.carrier = bomb["state"], bomb.get("carrier")
        self.bomb.timer = bomb["timer"]
        self.bomb.pos.update(bomb["x"], bomb["y"])
        self.ragdolls = [r for r in self.ragdolls if r.update(.12, self.game_map)]
        self.particles = []

    # ---------- draw ----------
    def draw(self, surf):
        surf.fill((20, 22, 24))
        cam = self.cam
        # пол
        pygame.draw.rect(surf, (48, 50, 46), (0, 0, self.game_map.w, self.game_map.h))
        # сетка песка
        tile = 80
        start_x = int(cam.x // tile) * tile
        start_y = int(cam.y // tile) * tile
        for x in range(start_x, start_x + cam.w + tile, tile):
            for y in range(start_y, start_y + cam.h + tile, tile):
                r = pygame.Rect(x - cam.x, y - cam.y, tile, tile)
                if (x // tile + y // tile) % 2 == 0:
                    pygame.draw.rect(surf, (54, 55, 49), r)
        # пленты
        for i, site in enumerate(self.game_map.bomb_sites):
            r = pygame.Rect(site.x - cam.x, site.y - cam.y, site.w, site.h)
            pygame.draw.rect(surf, (85, 75, 55), r)
            pygame.draw.rect(surf, (160, 135, 70), r, 3)
            label = self.app.font_big.render(chr(65 + i), True, (200, 170, 90))
            surf.blit(label, (r.centerx - label.get_width() // 2, r.centery - label.get_height() // 2))
        # тени
        if self.settings.get("shadows"):
            for p in self.players:
                if p.alive:
                    sp = cam.apply(p.pos + pygame.Vector2(7, 10))
                    sh = pygame.Surface((44, 22), pygame.SRCALPHA)
                    pygame.draw.ellipse(sh, (0, 0, 0, 90), (0, 0, 44, 22))
                    surf.blit(sh, (sp[0] - 22, sp[1] - 11))
        # стены
        for w in self.game_map.walls:
            r = pygame.Rect(w.x - cam.x, w.y - cam.y, w.w, w.h)
            if r.colliderect(surf.get_rect()):
                pygame.draw.rect(surf, (105, 100, 90), r)
                pygame.draw.rect(surf, (140, 132, 115), r, 3)
                pygame.draw.line(surf, (75, 72, 65), r.topleft, r.bottomleft, 4)
        # бомба
        if self.bomb.state == "planted":
            bp = cam.apply(self.bomb.pos)
            pygame.draw.rect(surf, (40, 40, 40), (bp[0] - 12, bp[1] - 8, 24, 16))
            blink = int(self.bomb.timer * 4) % 2 == 0
            pygame.draw.circle(surf, (255, 60, 50) if blink else (120, 20, 20), (bp[0], bp[1] - 12), 4)
        elif self.bomb.state == "carried":
            carrier = self.get_player(self.bomb.carrier)
            if carrier and carrier.alive:
                bp = cam.apply(carrier.pos + pygame.Vector2(0, -24))
                pygame.draw.rect(surf, (60, 50, 30), (bp[0] - 8, bp[1] - 6, 16, 12))
        # дым
        for s in self.smokes:
            s.draw(surf, cam)
        # кровь/частицы
        if self.settings.get("blood"):
            for p in self.particles:
                pp = cam.apply(p["pos"])
                pygame.draw.circle(surf, (170, 20, 25), pp, p["size"])
        for imp in self.impacts:
            pygame.draw.circle(surf, (240, 220, 160), cam.apply(imp[0]), 4)
        for b in self.bullets:
            b.draw(surf, cam)
        for g in self.grenades:
            g.draw(surf, cam)
        for r in self.ragdolls:
            r.draw(surf, cam, self.settings)
        for p in self.players:
            if p.alive:
                self.draw_player(surf, p)
        for pos, ang, t in self.muzzle_flashes:
            mp = cam.apply(pos + pygame.Vector2(math.cos(ang), math.sin(ang)) * 26)
            pygame.draw.circle(surf, (255, 240, 160), mp, 8)
        self.draw_hud(surf)

    def draw_player(self, surf, p):
        cam = self.cam
        pos = cam.apply(p.pos)
        col = (90, 150, 220) if p.team == TEAM_CT else (215, 150, 70)
        if p is self.human:
            pygame.draw.circle(surf, (255, 255, 255), pos, p.radius + 3, 2)
        pygame.draw.circle(surf, col, pos, p.radius)
        pygame.draw.circle(surf, tuple(max(0, c - 50) for c in col), pos, p.radius, 3)
        # направление/оружие
        end = (pos[0] + math.cos(p.angle) * 26, pos[1] + math.sin(p.angle) * 26)
        pygame.draw.line(surf, (35, 35, 35), pos, end, 6)
        # полоска HP
        if p.hp < 100 or p is not self.human:
            w = 36
            pygame.draw.rect(surf, (30, 30, 30), (pos[0] - w // 2, pos[1] - 30, w, 5))
            pygame.draw.rect(surf, (90, 200, 110) if p.hp > 35 else (220, 70, 70),
                             (pos[0] - w // 2, pos[1] - 30, int(w * p.hp / 100), 5))
        name = self.app.font_tiny.render(p.name[:14], True, (230, 230, 230))
        surf.blit(name, (pos[0] - name.get_width() // 2, pos[1] - 46))
        if p.planting or p.defusing:
            txt = "Установка..." if p.planting else "Разминирование..."
            t = self.app.font_tiny.render(txt, True, (255, 220, 120))
            surf.blit(t, (pos[0] - t.get_width() // 2, pos[1] - 62))

    def draw_hud(self, surf):
        app = self.app
        if self.online:
            elapsed = time.monotonic() - self.net_last_ok
            status = self.net_status
            if elapsed > 5:
                status = "Нет обновлений от хоста / Firebase. Переподключение..."
            if status:
                label = app.font_small.render(status[:100], True, (255, 140, 80))
                surf.blit(label, (20, 120))
        # верхняя панель
        bar = pygame.Surface((app.width, 58), pygame.SRCALPHA)
        bar.fill((10, 12, 14, 200))
        surf.blit(bar, (0, 0))
        ct = app.font_mid.render(f"CT  {self.score[TEAM_CT]}", True, (90, 150, 220))
        tt = app.font_mid.render(f"{self.score[TEAM_T]}  T", True, (215, 150, 70))
        surf.blit(ct, (24, 14))
        surf.blit(tt, (app.width - tt.get_width() - 24, 14))
        if self.round_state == "freeze":
            tstr = f"Закупка: {max(0, int(self.freeze_timer)) + 1}"
        elif self.round_state == "live":
            t = max(0, int(self.round_timer))
            tstr = f"{t // 60}:{t % 60:02d}"
            if self.bomb.state == "planted":
                tstr = f"💣 {max(0, int(self.bomb.timer)) + 1}"
        else:
            tstr = "—"
        tc = app.font_mid.render(tstr, True, (235, 235, 235))
        surf.blit(tc, (app.width // 2 - tc.get_width() // 2, 14))
        # деньги и HP
        if self.human:
            p = self.human
            money = app.font_mid.render(f"$ {p.money}", True, (120, 220, 130))
            surf.blit(money, (24, app.height - 66))
            hp = app.font_big.render(f"{max(0, int(p.hp))} HP", True,
                                     (235, 235, 235) if p.hp > 35 else (220, 70, 70))
            surf.blit(hp, (24, app.height - 40))
            armor = app.font_small.render(f"Броня: {int(p.armor)}", True, (160, 190, 220))
            surf.blit(armor, (150, app.height - 56))
            wname = p.weapon_info()["name"]
            ammo = ""
            if not p.weapon_info().get("melee") and not p.weapon_info().get("grenade"):
                a = p.ammo.get(p.weapon(), [0, 0])
                ammo = f"  {a[0]} / {a[1]}"
            elif p.weapon_info().get("grenade"):
                ammo = f"  x{p.grenades.get(p.weapon(), 0)}"
            wt = app.font_mid.render(wname + ammo, True, (235, 235, 235))
            surf.blit(wt, (app.width - wt.get_width() - 24, app.height - 50))
            if p.reload_timer > 0:
                rt = app.font_small.render("Перезарядка...", True, (240, 200, 120))
                surf.blit(rt, (app.width - rt.get_width() - 24, app.height - 78))
            if not p.alive:
                dt = app.font_big.render("Вы погибли", True, (220, 70, 70))
                surf.blit(dt, (app.width // 2 - dt.get_width() // 2, app.height // 2 - 120))
                if self.mode == "bots":
                    rt = app.font_small.render("Возрождение через "
                                               f"{max(0, RESPAWN_DELAY - p.respawn_timer):.1f}",
                                               True, (230, 230, 230))
                    surf.blit(rt, (app.width // 2 - rt.get_width() // 2, app.height // 2 - 85))
            if p.flash_timer > 0:
                alpha = int(min(1.0, p.flash_timer) * 245)
                fl = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
                fl.fill((255, 255, 255, alpha))
                surf.blit(fl, (0, 0))
        # прицел
        if self.human and self.human.alive:
            mx, my = pygame.mouse.get_pos()
            col = (255, 90, 90) if self.human.team == TEAM_T else (140, 200, 255)
            pygame.draw.circle(surf, col, (mx, my), 9, 1)
            pygame.draw.line(surf, col, (mx - 14, my), (mx - 5, my), 1)
            pygame.draw.line(surf, col, (mx + 5, my), (mx + 14, my), 1)
            pygame.draw.line(surf, col, (mx, my - 14), (mx, my - 5), 1)
            pygame.draw.line(surf, col, (mx, my + 5), (mx, my + 14), 1)
        # сообщения
        if self.message_timer > 0:
            mt = app.font_big.render(self.message, True, (245, 245, 245))
            surf.blit(mt, (app.width // 2 - mt.get_width() // 2, 92))
        y = 70
        for text, color, ts in self.killfeed[-5:]:
            if time.time() - ts > 6:
                continue
            kt = app.font_small.render(text, True, color)
            surf.blit(kt, (app.width - kt.get_width() - 20, y))
            y += 22
        y = app.height - 160
        for text, color, ts in self.chat[-5:]:
            if time.time() - ts > 10:
                continue
            ct = app.font_small.render(text, True, color)
            surf.blit(ct, (20, y))
            y += 20
        if self.buy_open:
            self.draw_buy_menu(surf)
        if self.damage_flash > 0:
            d = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
            d.fill((200, 30, 30, int(self.damage_flash * 300)))
            surf.blit(d, (0, 0))
        if self.bomb_exploded_flash > 0:
            d = pygame.Surface((app.width, app.height), pygame.SRCALPHA)
            d.fill((255, 220, 150, int(min(1.0, self.bomb_exploded_flash) * 200)))
            surf.blit(d, (0, 0))
        hint = app.font_tiny.render("WASD — движение | ЛКМ — огонь | R — перезарядка | "
                                    "B — закупка | 1-5 / Q — оружие | E — плент/дефуз | G — граната | Esc — меню",
                                    True, (200, 200, 200))
        surf.blit(hint, (app.width // 2 - hint.get_width() // 2, app.height - 18))

    def draw_buy_menu(self, surf):
        from .weapons import BUY_MENU
        app = self.app
        w, h = 760, 560
        x, y = (app.width - w) // 2, (app.height - h) // 2
        bg = pygame.Surface((w, h), pygame.SRCALPHA)
        bg.fill((15, 17, 20, 235))
        surf.blit(bg, (x, y))
        pygame.draw.rect(surf, (225, 170, 60), (x, y, w, h), 2)
        title = app.font_big.render("ЗАКУПКА", True, (225, 170, 60))
        surf.blit(title, (x + 20, y + 14))
        money = app.font_mid.render(f"$ {self.human.money}", True, (120, 220, 130))
        surf.blit(money, (x + w - money.get_width() - 20, y + 20))
        self.buy_buttons = []
        col_x = [x + 20, x + 260, x + 500]
        row = 0
        for idx, (section, items) in enumerate(BUY_MENU):
            cx = col_x[idx % 3]
            cy = y + 70 + (idx // 3) * 200
            st = app.font_mid.render(section, True, (235, 235, 235))
            surf.blit(st, (cx, cy))
            for j, key in enumerate(items):
                info = WEAPONS[key]
                by = cy + 32 + j * 34
                can = info["price"] <= self.human.money and info["team"] in ("any", self.human.team)
                rect = pygame.Rect(cx, by, 220, 28)
                pygame.draw.rect(surf, (45, 50, 45) if can else (45, 40, 40), rect)
                pygame.draw.rect(surf, (90, 100, 90) if can else (80, 70, 70), rect, 1)
                txt = app.font_small.render(f"{info['name']}  ${info['price']}", True,
                                            (235, 235, 235) if can else (130, 130, 130))
                surf.blit(txt, (cx + 8, by + 5))
                self.buy_buttons.append((rect, key))

    def click_buy(self, pos):
        if not self.buy_open:
            return
        for rect, key in getattr(self, "buy_buttons", []):
            if rect.collidepoint(pos):
                ok, msg = self.buy(key)
                self.say(msg, (120, 220, 130) if ok else (220, 90, 90))
                return

    def scoreboard(self):
        rows = []
        for team in (TEAM_CT, TEAM_T):
            rows.append((team, [(p.name, p.kills, p.deaths, p.money, p.is_bot)
                                for p in self.players if p.team == team]))
        return rows

    def cleanup(self):
        if self.online and self.server and self.match_id and not self.is_host:
            self.app.worker.submit(self.server.delete, None, f"matches/{self.match_id}/inputs/{self.human.id}")


FPS = 60