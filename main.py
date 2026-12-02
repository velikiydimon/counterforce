"""Counterforce — python main.py (Python 3.10+)."""
import argparse
import pygame
from cf.constants import WIDTH, HEIGHT, FPS, TITLE
from cf.settings import Settings
from cf.sound import SoundManager
from cf.net import Firebase, AsyncWorker
from cf.game import Game
from cf.ui import (MainMenu, PlayMenu, SettingsScreen, AuthScreen, OnlineMenu,
                   MatchmakingScreen, JoinLobbyScreen, LobbyScreen, PauseScreen,
                   ScoreboardScreen, TeamScreen)


class App:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 1, 512)
        pygame.init()
        self.width, self.height = WIDTH, HEIGHT
        self.surface = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption(TITLE)
        for name, size in [('title', 52), ('big', 25), ('mid', 22), ('small', 17), ('tiny', 14)]:
            setattr(self, 'font_' + name, pygame.font.SysFont('dejavusans,arial', size))
        self.settings = Settings()
        self.sound = SoundManager(self.settings)
        self.fb, self.worker = Firebase(), AsyncWorker()
        self.username = None
        self.running, self.game = True, None
        self.screens = {k: cls(self) for k, cls in [
            ('team', TeamScreen), ('menu', MainMenu), ('play', PlayMenu), ('settings', SettingsScreen),
            ('auth', AuthScreen), ('online', OnlineMenu), ('matchmaking', MatchmakingScreen),
            ('join', JoinLobbyScreen), ('lobby', LobbyScreen)]}
        self.settings_return = 'menu'
        self.show('menu')

    def show(self, name, **kwargs):
        if name == 'pause':
            self.screen = PauseScreen(self, self.game)
        else:
            self.screen = self.screens[name]
            if name == 'settings':
                self.settings_return = kwargs.pop('return_to', 'menu')
            self.screen.on_enter(**kwargs)
        pygame.mouse.set_visible(True)

    def show_game(self):
        self.screen = None
        pygame.mouse.set_visible(False)

    def start_game(self, mode='bots', team='CT'):
        self.game = Game(self, mode=mode, human_team=team)
        self.show_game()

    def start_online_game(self, match_id, team, names, teams, is_host=True, lobby_code=None):
        self.roster = teams
        self.game = Game(self, mode='online', online=True, match_id=match_id,
                         human_team=team, is_host=is_host, server=self.fb)
        self.show_game()

    def run(self, frames=0):
        clock, count = pygame.time.Clock(), 0
        while self.running:
            dt = min(clock.tick(FPS) / 1000, .05)
            self.worker.poll()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif self.screen:
                    if event.type == pygame.KEYUP and event.key == pygame.K_TAB and isinstance(self.screen, ScoreboardScreen, TeamScreen):
                        self.show_game()
                    else:
                        self.screen.handle(event)
                elif self.game:
                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE:
                            self.show('pause')
                        elif event.key == pygame.K_TAB:
                            self.screen = ScoreboardScreen(self, self.game)
                        else:
                            self.game.handle_key(event.key)
                    elif event.type == pygame.MOUSEBUTTONDOWN:
                        self.game.click_buy(event.pos)
            if self.game and (self.screen is None or (self.game.online and isinstance(self.screen, (PauseScreen, ScoreboardScreen, TeamScreen)))):
                self.game.update(dt)
            if self.screen:
                self.screen.update(dt)
                self.screen.draw(self.surface)
            elif self.game:
                self.game.draw(self.surface)
            pygame.display.flip()
            count += 1
            if frames and count >= frames:
                break
        self.screens['matchmaking'].cancel()
        if self.game:
            self.game.cleanup()
        pygame.quit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke', type=int, default=0, help='Quit after N frames')
    parser.add_argument('--bots', action='store_true')
    args = parser.parse_args()
    app = App()
    if args.bots:
        app.start_game()
    app.run(args.smoke)
