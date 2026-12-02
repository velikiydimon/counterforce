"""Карты: стены (прямоугольники), точки спавна, пленты, точки установки бомбы."""

import pygame


class GameMap:
    def __init__(self, name, w, h, walls, ct_spawns, t_spawns, bomb_sites, player_walls=None):
        self.name = name
        self.w = w
        self.h = h
        self.walls = [pygame.Rect(r) for r in walls]
        self.ct_spawns = [pygame.Vector2(p) for p in ct_spawns]
        self.t_spawns = [pygame.Vector2(p) for p in t_spawns]
        self.bomb_sites = [pygame.Rect(r) for r in bomb_sites]
        self.player_walls = [pygame.Rect(r) for r in (player_walls or [])]

    def blocked(self, x, y, radius=0):
        p = pygame.Rect(x - radius, y - radius, radius * 2, radius * 2)
        for w in self.walls:
            if p.colliderect(w):
                return True
        return False

    def move_circle(self, pos, delta, radius):
        """Движение круга с коллизией по осям."""
        new = pygame.Vector2(pos)
        nx = new.x + delta.x
        if not self.blocked(nx, new.y, radius):
            new.x = nx
        ny = new.y + delta.y
        if not self.blocked(new.x, ny, radius):
            new.y = ny
        new.x = max(radius, min(self.w - radius, new.x))
        new.y = max(radius, min(self.h - radius, new.y))
        return new

    def line_of_sight(self, a, b):
        """Проверка видимости: луч не пересекает стены."""
        for w in self.walls:
            if w.clipline(a.x, a.y, b.x, b.y):
                return False
        return True

    def spawn_for(self, team):
        import random
        pts = self.ct_spawns if team == "CT" else self.t_spawns
        return pygame.Vector2(random.choice(pts))


DUST2 = GameMap(
    "dust2",
    2400, 1600,
    walls=[
        (0, 0, 2400, 40), (0, 1560, 2400, 40), (0, 0, 40, 1600), (2360, 0, 40, 1600),
        # центр
        (560, 560, 300, 60), (560, 620, 60, 240), (860, 560, 60, 300),
        (1120, 400, 180, 60), (1120, 460, 60, 180),
        (1480, 720, 320, 60), (1480, 780, 60, 220), (1740, 720, 60, 280),
        # плент A
        (1600, 120, 60, 320), (1760, 120, 360, 60), (1960, 180, 60, 200),
        # плент B
        (200, 1180, 360, 60), (200, 1180, 60, 240), (420, 1300, 60, 180),
        # мид
        (1040, 800, 320, 60),
        # коридоры
        (380, 240, 60, 280), (700, 240, 360, 60),
        (1500, 1220, 60, 240), (1500, 1400, 360, 60),
        (900, 1100, 60, 200), (700, 1100, 200, 60),
    ],
    ct_spawns=[(1180, 1440), (1260, 1440), (1340, 1440), (1420, 1440), (1420, 1520)],
    t_spawns=[(120, 140), (200, 140), (280, 140), (360, 140), (440, 140)],
    bomb_sites=[(1820, 240, 240, 240), (260, 1260, 280, 220)],
)

MAPS = {"dust2": DUST2}


def get_map(name="dust2"):
    return MAPS.get(name, DUST2)