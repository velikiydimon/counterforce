"""UI-виджеты и экраны: меню, настройки, вход, лобби, матчмейкинг."""

import random
import string
import time

import pygame

from .constants import (
    ACCENT, CT_COLOR, DARK, DARKER, GRAY, GREEN, RED, T_COLOR, WHITE,
    TEAM_CT, TEAM_T,
)
from .net import Firebase, gen_code


class Button:
    def __init__(self, rect, text, font, color=ACCENT, text_color=DARKER, data=None):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.font = font
        self.color = color
        self.text_color = text_color
        self.data = data
        self.hover = False

    def draw(self, surf, mouse_pos):
        self.hover = self.rect.collidepoint(mouse_pos)
        col = tuple(min(255, c + 25) for c in self.color) if self.hover else self.color
        pygame.draw.rect(surf, col, self.rect, border_radius=8)
        pygame.draw.rect(surf, tuple(max(0, c - 60) for c in self.color), self.rect, 2, border_radius=8)
        txt = self.font.render(self.text, True, self.text_color)
        surf.blit(txt, txt.get_rect(center=self.rect.center))

    def clicked(self, pos, button=1):
        return button == 1 and self.rect.collidepoint(pos)


class TextInput:
    def __init__(self, rect, font, placeholder="", password=False, max_len=24):
        self.rect = pygame.Rect(rect)
        self.font = font
        self.placeholder = placeholder
        self.password = password
        self.max_len = max_len
        self.text = ""
        self.active = False

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.active = self.rect.collidepoint(event.pos)
        if event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key == pygame.K_RETURN:
                return True
            elif event.key == pygame.K_TAB:
                return "tab"
            elif len(self.text) < self.max_len and event.unicode.isprintable():
                self.text += event.unicode
        return False

    def draw(self, surf):
        col = ACCENT if self.active else GRAY
        pygame.draw.rect(surf, (30, 32, 38), self.rect, border_radius=6)
        pygame.draw.rect(surf, col, self.rect, 2, border_radius=6)
        shown = "*" * len(self.text) if self.password else self.text
        if not shown and not self.active:
            txt = self.font.render(self.placeholder, True, (110, 110, 115))
        else:
            txt = self.font.render(shown, True, WHITE)
        surf.blit(txt, (self.rect.x + 10, self.rect.y + self.rect.height // 2 - txt.get_height() // 2))
        if self.active and int(time.time() * 2) % 2 == 0:
            x = self.rect.x + 12 + self.font.size(shown)[0]
            pygame.draw.line(surf, WHITE, (x, self.rect.y + 8),
                             (x, self.rect.bottom - 8), 2)


def panel(surf, rect, alpha=235):
    s = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
    s.fill((18, 20, 24, alpha))
    surf.blit(s, (rect[0], rect[1]))
    pygame.draw.rect(surf, (70, 72, 78), rect, 2, border_radius=8)


def title_text(surf, text, font, y, color=ACCENT):
    txt = font.render(text, True, color)
    surf.blit(txt, (surf.get_width() // 2 - txt.get_width() // 2, y))


class Screen:
    def __init__(self, app):
        self.app = app

    def handle(self, event):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass


class MenuScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = []
        self.error = ""
        self.notice = ""

    def on_enter(self):
        self.buttons = []

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for b in self.buttons:
                if b.clicked(event.pos):
                    self.app.sound.play("click")
                    self.on_button(b.data)

    def on_button(self, data):
        pass

    def draw_bg(self, surf):
        surf.fill(DARKER)
        random.seed(7)
        for i in range(70):
            x = random.randrange(0, surf.get_width())
            y = random.randrange(0, surf.get_height())
            r = random.randrange(1, 3)
            pygame.draw.circle(surf, (35, 37, 42), (x, y), r)
        random.seed()


class MainMenu(MenuScreen):
    def on_enter(self):
        self.buttons = [
            Button((0, 0, 300, 58), "ИГРАТЬ", self.app.font_big, data="play"),
            Button((0, 0, 300, 58), "НАСТРОЙКИ", self.app.font_big, data="settings"),
        ]

    def on_button(self, data):
        if data == "play":
            self.app.show("play")
        elif data == "settings":
            self.app.show("settings")
        elif data == "quit":
            self.app.running = False

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "COUNTERFORCE", self.app.font_title, 120)
        sub = self.app.font_mid.render("2D tactical shooter", True, GRAY)
        surf.blit(sub, (surf.get_width() // 2 - sub.get_width() // 2, 190))
        y = 300
        for b in self.buttons:
            b.rect.centerx = surf.get_width() // 2
            b.rect.y = y
            b.draw(surf, pygame.mouse.get_pos())
            y += 76
        user = self.app.username or "гость"
        info = self.app.font_small.render(f"Игрок: {user}   |   сервер: Firebase RTDB",
                                          True, (150, 150, 155))
        surf.blit(info, (20, surf.get_height() - 34))
        auth = self.app.font_small.render("[F1] сменить аккаунт" if self.app.username else
                                          "[F1] вход / регистрация", True, (150, 150, 155))
        surf.blit(auth, (surf.get_width() - auth.get_width() - 20, surf.get_height() - 34))

    def handle(self, event):
        super().handle(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F1:
            self.app.show("auth")


class PlayMenu(MenuScreen):
    def on_enter(self):
        self.buttons = [
            Button((0, 0, 360, 58), "ТРЕНИРОВКА С БОТАМИ", self.app.font_big, data="bots"),
            Button((0, 0, 360, 58), "ОНЛАЙН", self.app.font_big, data="online"),
            Button((0, 0, 360, 58), "НАЗАД", self.app.font_big, data="back"),
        ]

    def on_button(self, data):
        if data == "bots":
            self.app.show("team")
        elif data == "online":
            if not self.app.username:
                self.app.show("auth", next_screen="online")
            else:
                self.app.show("online")
        elif data == "back":
            self.app.show("menu")

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ИГРАТЬ", self.app.font_title, 110)
        y = 270
        for b in self.buttons:
            b.rect.centerx = surf.get_width() // 2
            b.rect.y = y
            b.draw(surf, pygame.mouse.get_pos())
            y += 78
        hint = self.app.font_small.render("Тренировка: 5x5 с ботами, возрождение, огонь по своим, бомба",
                                          True, GRAY)
        surf.blit(hint, (surf.get_width() // 2 - hint.get_width() // 2, 540))


class SettingsScreen(MenuScreen):
    LABELS = {
        "sound": "Звук",
        "blood": "Кровь",
        "ragdoll": "Регдолл",
        "shadows": "Тени",
    }

    def on_enter(self):
        self.buttons = []

    def on_button(self, data):
        if data == "back":
            self.app.show(self.app.settings_return)
        elif data in self.LABELS:
            self.app.settings.toggle(data)
            self.app.sound.play("click")

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "НАСТРОЙКИ", self.app.font_title, 100)
        self.buttons = []
        y = 240
        for key, label in self.LABELS.items():
            rect = pygame.Rect(0, 0, 460, 56)
            rect.centerx = surf.get_width() // 2
            rect.y = y
            val = self.app.settings.get(key)
            b = Button(rect, f"{label}:  {'ВКЛ' if val else 'ВЫКЛ'}", self.app.font_big,
                       color=GREEN if val else RED, text_color=DARKER, data=key)
            b.draw(surf, pygame.mouse.get_pos())
            self.buttons.append(b)
            y += 72
        # громкость
        rect = pygame.Rect(0, 0, 460, 56)
        rect.centerx = surf.get_width() // 2
        rect.y = y
        vol = int(self.app.settings.get("volume") * 100)
        b = Button(rect, f"Громкость: {vol}%  (клик +10)", self.app.font_big, data="volume")
        b.draw(surf, pygame.mouse.get_pos())
        self.buttons.append(b)
        y += 72
        back = Button((0, 0, 460, 56), "НАЗАД", self.app.font_big, data="back")
        back.rect.centerx = surf.get_width() // 2
        back.rect.y = y
        back.draw(surf, pygame.mouse.get_pos())
        self.buttons.append(back)

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for b in self.buttons:
                if b.clicked(event.pos):
                    self.app.sound.play("click")
                    if b.data == "volume":
                        v = self.app.settings.get("volume") + 0.1
                        if v > 1.0:
                            v = 0.0
                        self.app.settings.set("volume", round(v, 2))
                    else:
                        self.on_button(b.data)


class AuthScreen(MenuScreen):
    def __init__(self, app):
        super().__init__(app)
        self.login = TextInput((0, 0, 420, 48), app.font_mid, "Логин")
        self.password = TextInput((0, 0, 420, 48), app.font_mid, "Пароль", password=True)
        self.buttons = []
        self.message = ""
        self.message_color = RED
        self.next_screen = "online"
        self.busy = False

    def on_enter(self, next_screen=None):
        if next_screen:
            self.next_screen = next_screen
        self.message = ""
        self.busy = False
        self.buttons = [
            Button((0, 0, 200, 50), "ВОЙТИ", self.app.font_big, data="login"),
            Button((0, 0, 200, 50), "РЕГИСТРАЦИЯ", self.app.font_big, data="register"),
            Button((0, 0, 200, 50), "НАЗАД", self.app.font_big, data="back"),
        ]

    def on_button(self, data):
        if data == "back":
            self.app.show("menu")
            return
        if self.busy:
            return
        login = self.login.text.strip()
        pw = self.password.text
        if not login or not pw:
            self.message, self.message_color = "Введите логин и пароль", RED
            return
        self.busy = True
        self.message, self.message_color = "Соединение с сервером...", GRAY
        if data == "login":
            self.app.worker.submit(self.app.fb.login, self._auth_done, login, pw)
        else:
            self.app.worker.submit(self.app.fb.register, self._reg_done, login, pw)

    def _auth_done(self, result):
        self.busy = False
        if not isinstance(result, tuple):
            self.message, self.message_color = "Ошибка сети", RED
            return
        ok, data = result
        if ok is True:
            self.app.username = data.get("name", self.login.text.strip())
            self.app.settings.set("player_name", self.app.username)
            self.app.sound.play("win")
            self.app.show(self.next_screen)
        else:
            self.message, self.message_color = str(data), RED

    def _reg_done(self, result):
        self.busy = False
        if not isinstance(result, tuple):
            self.message, self.message_color = "Ошибка сети", RED
            return
        ok, msg = result
        if ok is True:
            self.app.username = self.login.text.strip()
            self.app.settings.set("player_name", self.app.username)
            self.app.sound.play("win")
            self.app.show(self.next_screen)
        else:
            self.message, self.message_color = str(msg), RED

    def handle(self, event):
        r = self.login.handle(event)
        if r == "tab":
            self.login.active = False
            self.password.active = True
        elif r:
            self.on_button("login")
        r = self.password.handle(event)
        if r == "tab":
            self.password.active = False
            self.login.active = True
        elif r:
            self.on_button("login")
        super().handle(event)

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ВХОД / РЕГИСТРАЦИЯ", self.app.font_title, 90)
        cx = surf.get_width() // 2
        self.login.rect.centerx = cx
        self.login.rect.y = 220
        self.password.rect.centerx = cx
        self.password.rect.y = 290
        self.login.draw(surf)
        self.password.draw(surf)
        x = cx - 310
        for b in self.buttons:
            b.rect.x = x
            b.rect.y = 380
            b.draw(surf, pygame.mouse.get_pos())
            x += 215
        if self.message:
            m = self.app.font_mid.render(self.message, True, self.message_color)
            surf.blit(m, (cx - m.get_width() // 2, 460))
        hint = self.app.font_small.render("Аккаунт хранится в Firebase Realtime Database. "
                                          "Без сети доступна тренировка с ботами.", True, GRAY)
        surf.blit(hint, (cx - hint.get_width() // 2, 520))


class OnlineMenu(MenuScreen):
    def on_enter(self):
        self.buttons = [
            Button((0, 0, 460, 58), "ПОИСК МАТЧА", self.app.font_big, data="matchmaking"),
            Button((0, 0, 460, 58), "СОЗДАТЬ ЗАКРЫТОЕ ЛОББИ", self.app.font_big, data="create"),
            Button((0, 0, 460, 58), "ВОЙТИ ПО КОДУ", self.app.font_big, data="join"),
            Button((0, 0, 460, 58), "НАЗАД", self.app.font_big, data="back"),
        ]

    def on_button(self, data):
        if data == "matchmaking":
            self.app.show("matchmaking")
        elif data == "create":
            self.app.show("lobby", create=True)
        elif data == "join":
            self.app.show("join")
        elif data == "back":
            self.app.show("play")

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ОНЛАЙН", self.app.font_title, 100)
        y = 250
        for b in self.buttons:
            b.rect.centerx = surf.get_width() // 2
            b.rect.y = y
            b.draw(surf, pygame.mouse.get_pos())
            y += 76


class MatchmakingScreen(MenuScreen):
    def __init__(self, app):
        super().__init__(app)
        self.searching = False
        self.status = ""
        self.timer = 0.0
        self.poll_timer = 0.0
        self.queue = []
        self.buttons = []
        self.poll_busy = False

    def on_enter(self):
        self.searching = True
        self.timer = 0.0
        self.poll_timer = 0.0
        self.status = "Поиск игроков..."
        self.queue = []
        self.buttons = [Button((0, 0, 300, 54), "ОТМЕНА", self.app.font_big, data="cancel")]
        self.app.worker.submit(self.app.fb.join_queue, None, self.app.username)

    def on_button(self, data):
        if data == "cancel":
            self.cancel()
            self.app.show("online")

    def cancel(self):
        if self.searching and self.app.username:
            self.app.worker.submit(self.app.fb.leave_queue, None, self.app.username)
        self.searching = False

    def update(self, dt):
        if not self.searching:
            return
        self.timer += dt
        self.poll_timer -= dt
        if self.poll_timer <= 0 and not self.poll_busy:
            self.poll_busy = True
            self.poll_timer = 2.0
            self.app.worker.submit(self.app.fb.matchmake, self._queue_done, self.app.username)

    def _queue_done(self, result):
        self.poll_busy = False
        if not self.searching:
            return
        if not isinstance(result, dict):
            self.status = "Нет связи с Firebase / доступ запрещён"
            return
        self.queue = result.get("queue", [])
        self.status = "Ищем реальных игроков; пустые слоты займут боты"
        match = result.get("match")
        if match:
            self.searching = False
            teams = match["teams"]
            self.app.start_online_game(match["id"], teams[self.app.username],
                                       list(teams), teams,
                                       is_host=match["host"] == self.app.username)

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ПОИСК МАТЧА", self.app.font_title, 110)
        cx = surf.get_width() // 2
        dots = "." * (int(self.timer * 2) % 4)
        st = self.app.font_big.render(self.status + dots, True, WHITE)
        surf.blit(st, (cx - st.get_width() // 2, 250))
        info = self.app.font_mid.render(f"В очереди: {len(self.queue)}  |  "
                                        f"время: {int(self.timer)} c", True, GRAY)
        surf.blit(info, (cx - info.get_width() // 2, 300))
        y = 350
        for q in self.queue[:10]:
            t = self.app.font_small.render(f"• {q['name']}", True, (200, 200, 205))
            surf.blit(t, (cx - t.get_width() // 2, y))
            y += 24
        for b in self.buttons:
            b.rect.centerx = cx
            b.rect.y = 600
            b.draw(surf, pygame.mouse.get_pos())


class JoinLobbyScreen(MenuScreen):
    def __init__(self, app):
        super().__init__(app)
        self.code = TextInput((0, 0, 300, 54), app.font_big, "6-значный код", max_len=6)
        self.message = ""
        self.buttons = []

    def on_enter(self):
        self.message = ""
        self.code.text = ""
        self.buttons = [
            Button((0, 0, 240, 54), "ВОЙТИ", self.app.font_big, data="join"),
            Button((0, 0, 240, 54), "НАЗАД", self.app.font_big, data="back"),
        ]

    def on_button(self, data):
        if data == "back":
            self.app.show("online")
            return
        code = "".join(ch for ch in self.code.text if ch.isdigit())
        if len(code) != 6:
            self.message = "Код должен содержать 6 цифр"
            return
        self.message = "Подключение..."
        self.app.worker.submit(self.app.fb.join_lobby, self._joined, code,
                               self.app.username, TEAM_T)

    def _joined(self, result):
        if not isinstance(result, tuple):
            self.message = "Ошибка сети"
            return
        ok, msg = result
        if ok is True:
            self.app.show("lobby", code=self.code.text)
        else:
            self.message = str(msg)

    def handle(self, event):
        if self.code.handle(event):
            self.on_button("join")
        super().handle(event)

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ЗАКРЫТОЕ ЛОББИ", self.app.font_title, 110)
        cx = surf.get_width() // 2
        self.code.rect.centerx = cx
        self.code.rect.y = 260
        self.code.draw(surf)
        x = cx - 250
        for b in self.buttons:
            b.rect.x = x
            b.rect.y = 350
            b.draw(surf, pygame.mouse.get_pos())
            x += 260
        if self.message:
            m = self.app.font_mid.render(self.message, True, RED)
            surf.blit(m, (cx - m.get_width() // 2, 440))


class LobbyScreen(MenuScreen):
    def __init__(self, app):
        super().__init__(app)
        self.code = None
        self.is_host = False
        self.data = None
        self.poll_timer = 0.0
        self.message = ""
        self.buttons = []
        self.team = TEAM_CT

    def on_enter(self, create=False, code=None):
        self.poll_timer = 0.0
        self.message = ""
        self.data = None
        self.launched = False
        if create:
            self.is_host = True
            self.team = TEAM_CT
            self.code = None
            self.message = "Создание лобби..."
            self.app.worker.submit(self.app.fb.create_lobby, self._created,
                                   self.app.username, TEAM_CT)
        else:
            self.is_host = False
            self.code = code
            self.team = TEAM_T
        self.buttons = [
            Button((0, 0, 220, 50), "CT", self.app.font_big, color=CT_COLOR, data="ct"),
            Button((0, 0, 220, 50), "T", self.app.font_big, color=T_COLOR, data="t"),
            Button((0, 0, 220, 50), "ГОТОВ", self.app.font_big, color=GREEN, data="ready"),
            Button((0, 0, 220, 50), "СТАРТ", self.app.font_big, color=ACCENT, data="start"),
            Button((0, 0, 220, 50), "ПОКИНУТЬ", self.app.font_big, color=RED, data="leave"),
        ]

    def _created(self, code):
        if isinstance(code, str) and len(code) == 6:
            self.code = code
            self.message = ""
        else:
            self.message = "Не удалось создать лобби: проверьте сеть и правила Firebase"

    def on_button(self, data):
        if not self.code:
            if data == "leave":
                self.app.show("online")
            return
        if data == "leave":
            self.app.worker.submit(self.app.fb.leave_lobby, None, self.code, self.app.username)
            self.app.show("online")
        elif data == "ct":
            self.team = TEAM_CT
            self.app.worker.submit(self.app.fb.set_team, None, self.code, self.app.username, TEAM_CT)
        elif data == "t":
            self.team = TEAM_T
            self.app.worker.submit(self.app.fb.set_team, None, self.code, self.app.username, TEAM_T)
        elif data == "ready":
            self.app.worker.submit(self.app.fb.set_ready, None, self.code, self.app.username, True)
        elif data == "start":
            if self.is_host and self.data:
                self.message = "Запуск... Остальные игроки должны нажать ГОТОВ"
                self.app.worker.submit(self.app.fb.start_lobby, self._started, self.code, self.app.username)

    def _started(self, data):
        if self.app.screen is not self:
            return
        if not isinstance(data, dict):
            self.message = "Не удалось запустить: проверьте готовность игроков и сеть"
            return
        self.data = data
        self._launch()

    def _launch(self):
        if self.launched or not self.data:
            return
        self.launched = True
        players = (self.data or {}).get("players", {})
        names = [v.get("name", k) for k, v in players.items()]
        teams = {v.get("name", k): v.get("team", TEAM_T) for k, v in players.items()}
        if not names:
            names = [self.app.username]
            teams = {self.app.username: self.team}
        match_id = self.data.get("match_id", "lobby_" + self.code)
        me_team = teams.get(self.app.username, self.team)
        self.app.start_online_game(match_id, me_team, names, teams, is_host=self.is_host,
                                   lobby_code=self.code)

    def update(self, dt):
        if not self.code or self.launched:
            return
        self.poll_timer -= dt
        if self.poll_timer <= 0:
            self.poll_timer = 1.5
            self.app.worker.submit(self.app.fb.get_lobby, self._lobby_done, self.code)

    def _lobby_done(self, data):
        if self.app.screen is not self or self.launched:
            return
        if not isinstance(data, dict):
            self.message = "Лобби закрыто или нет соединения"
            return
        self.data = data
        if data.get("state") == "starting" and not self.is_host:
            self.is_host = False
            self._launch()
        if data.get("host") == self.app.username:
            self.is_host = True

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ЗАКРЫТОЕ ЛОББИ", self.app.font_title, 80)
        cx = surf.get_width() // 2
        code = self.app.font_title.render(f"КОД: {self.code}", True, ACCENT)
        surf.blit(code, (cx - code.get_width() // 2, 160))
        hint = self.app.font_small.render("Отправь этот 6-значный код другу — он введёт его в "
                                          "«Войти по коду»", True, GRAY)
        surf.blit(hint, (cx - hint.get_width() // 2, 225))
        players = (self.data or {}).get("players", {})
        y = 280
        for key, val in list(players.items())[:10]:
            if not isinstance(val, dict):
                continue
            team = val.get("team", TEAM_T)
            col = CT_COLOR if team == TEAM_CT else T_COLOR
            ready = " ✓" if val.get("ready") else ""
            host = " (host)" if val.get("name") == (self.data or {}).get("host") else ""
            t = self.app.font_mid.render(f"[{team}] {val.get('name', key)}{host}{ready}",
                                         True, col)
            surf.blit(t, (cx - t.get_width() // 2, y))
            y += 34
        if not players:
            t = self.app.font_mid.render("Ожидание игроков...", True, GRAY)
            surf.blit(t, (cx - t.get_width() // 2, y))
        x = cx - 560
        for b in self.buttons:
            if b.data == "start" and not self.is_host:
                continue
            b.rect.x = x
            b.rect.y = 600
            b.draw(surf, pygame.mouse.get_pos())
            x += 230
        if self.message:
            m = self.app.font_small.render(self.message, True, RED)
            surf.blit(m, (cx - m.get_width() // 2, 560))


class ScoreboardScreen(Screen):
    def __init__(self, app, game):
        super().__init__(app)
        self.game = game

    def draw(self, surf):
        self.game.draw(surf)
        ov = pygame.Surface((surf.get_width(), surf.get_height()), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 170))
        surf.blit(ov, (0, 0))
        cx = surf.get_width() // 2
        title = self.app.font_big.render(
            f"СЧЁТ   CT {self.game.score[TEAM_CT]} : {self.game.score[TEAM_T]} T",
            True, WHITE)
        surf.blit(title, (cx - title.get_width() // 2, 110))
        y = 180
        for team, rows in self.game.scoreboard():
            col = CT_COLOR if team == TEAM_CT else T_COLOR
            t = self.app.font_mid.render(team, True, col)
            surf.blit(t, (cx - 330, y))
            y += 34
            for name, kills, deaths, money, is_bot in rows:
                tag = " [BOT]" if is_bot else ""
                txt = self.app.font_small.render(f"{name[:22]}{tag}", True, (220, 220, 220))
                k = self.app.font_small.render(str(kills), True, (220, 220, 220))
                d = self.app.font_small.render(str(deaths), True, (220, 220, 220))
                m = self.app.font_small.render(f"${money}", True, (120, 220, 130))
                surf.blit(txt, (cx - 320, y))
                surf.blit(k, (cx + 80, y))
                surf.blit(d, (cx + 150, y))
                surf.blit(m, (cx + 230, y))
                y += 26
            y += 16
        hint = self.app.font_small.render("TAB — закрыть", True, GRAY)
        surf.blit(hint, (cx - hint.get_width() // 2, surf.get_height() - 80))


class PauseScreen(Screen):
    def __init__(self, app, game):
        super().__init__(app)
        self.game = game
        self.buttons = [
            Button((0, 0, 340, 54), "ПРОДОЛЖИТЬ", app.font_big, data="resume"),
            Button((0, 0, 340, 54), "НАСТРОЙКИ", app.font_big, data="settings"),
            Button((0, 0, 340, 54), "В МЕНЮ", app.font_big, color=RED, data="menu"),
        ]

    def handle(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.show_game()
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for b in self.buttons:
                if b.clicked(event.pos):
                    self.app.sound.play("click")
                    if b.data == "resume":
                        self.app.show_game()
                    elif b.data == "settings":
                        self.app.show("settings", return_to="pause")
                    elif b.data == "menu":
                        self.game.cleanup()
                        self.app.game = None
                        self.app.show("menu")

    def draw(self, surf):
        self.game.draw(surf)
        ov = pygame.Surface((surf.get_width(), surf.get_height()), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 175))
        surf.blit(ov, (0, 0))
        title_text(surf, "ПАУЗА", self.app.font_title, 150)
        y = 300
        for b in self.buttons:
            b.rect.centerx = surf.get_width() // 2
            b.rect.y = y
            b.draw(surf, pygame.mouse.get_pos())
            y += 72

class TeamScreen(MenuScreen):
    def on_enter(self):
        self.buttons = [Button((360, 280, 240, 70), "CT", self.app.font_big, CT_COLOR, data="CT"),
                        Button((680, 280, 240, 70), "T", self.app.font_big, T_COLOR, data="T")]

    def on_button(self, data):
        self.app.start_game(team=data)

    def draw(self, surf):
        self.draw_bg(surf)
        title_text(surf, "ВЫБЕРИТЕ КОМАНДУ", self.app.font_title, 140)
        for b in self.buttons:
            b.draw(surf, pygame.mouse.get_pos())
