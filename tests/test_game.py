import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
import unittest
from unittest.mock import patch
import pygame
from main import App
from cf.game import Game
from cf.constants import TEAM_CT, TEAM_T, BOMB_PLANT_TIME
from cf.net import Firebase, gen_code
from cf.entities import SmokeCloud


class GameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def game(self, team=TEAM_CT):
        return Game(self.app, human_team=team)

    def test_menus_render(self):
        for name in ('menu', 'play', 'team', 'settings', 'auth', 'online', 'join'):
            self.app.show(name)
            self.app.screen.draw(self.app.surface)

    def test_teams_and_bomb(self):
        for team in (TEAM_CT, TEAM_T):
            g = self.game(team)
            self.assertEqual([sum(p.team == t for p in g.players) for t in (TEAM_CT, TEAM_T)], [5, 5])
            self.assertEqual(g.get_player(g.bomb.carrier).team, TEAM_T)
            self.assertEqual(g.bomb.state, 'carried')

    def test_friendly_fire_ragdoll_and_blood(self):
        g = self.game()
        friend = next(p for p in g.players if p is not g.human and p.team == g.human.team)
        friend.pos = pygame.Vector2(g.human.pos)
        g.damage_player(friend, 999, g.human)
        self.assertFalse(friend.alive)
        self.assertTrue(g.ragdolls)
        self.assertTrue(g.particles)
        g.draw(self.app.surface)

    def test_buy(self):
        g = self.game()
        g.human.money = 4000
        self.assertTrue(g.buy('m4a4')[0])
        self.assertIn('m4a4', g.human.weapons)
        self.assertEqual(g.human.money, 900)
        self.assertFalse(g.buy('ak47')[0])
        g.buy_open = True
        g.draw(self.app.surface)

    def test_plant_defuse(self):
        g = self.game(TEAM_T)
        g.dt = .1
        g.round_state = 'live'
        g.bomb.carrier = g.human.id
        g.human.pos.update(g.game_map.bomb_sites[0].center)
        for _ in range(31):
            g.human_use(g.human)
        self.assertEqual(g.bomb.state, 'planted')
        ct = next(p for p in g.players if p.team == TEAM_CT)
        ct.pos.update(g.bomb.pos)
        for _ in range(51):
            g.human_use(ct)
        self.assertEqual(g.bomb.state, 'defused')
        self.assertEqual(g.score[TEAM_CT], 1)

    def test_bots_simulation(self):
        g = self.game()
        for _ in range(3600):
            g.update(1 / 60)
        g.draw(self.app.surface)

    def test_smoke(self):
        g = self.game()
        smoke = SmokeCloud(g.human.pos)
        smoke.update(.1)
        smoke.draw(self.app.surface, g.cam)

    def test_online_roster_and_snapshot(self):
        self.app.roster = {'Alice': 'CT', 'Bob': 'T'}
        self.app.username = 'Alice'
        host = Game(self.app, mode='online', online=True, server=self.app.fb)
        self.app.username = 'Bob'
        client = Game(self.app, mode='online', online=True, is_host=False, server=self.app.fb, human_team='T')
        self.assertEqual(len(host.players), 10)
        self.assertEqual(sum(not p.is_bot for p in host.players), 2)
        self.assertEqual([(p.id, p.name) for p in host.players], [(p.id, p.name) for p in client.players])
        host.human.pos.update(1200, 700)
        state = host.snapshot()
        state["bullets"] = None
        state["smokes"] = None
        client.receive_net(state)
        self.assertEqual(client.get_player(host.human.id).pos, host.human.pos)
        host.commands = {str(client.human.id): {'dx': 1, 'dy': 0, 'ts': __import__('time').time()}}
        host.round_state = 'live'
        host.apply_commands(.1)
        self.assertGreater(host.get_player(client.human.id).vel.x, 0)
        self.app.username = None

    def test_code(self):
        for _ in range(100):
            code = gen_code()
            self.assertEqual(len(code), 6)
            self.assertTrue(code.isdigit())

    def test_network_failures(self):
        fb = Firebase()
        with patch.object(fb, '_req', return_value=None), patch.object(fb, 'create_if_absent', return_value=False):
            self.assertFalse(fb.register('alice', 'secret')[0])
            self.assertFalse(fb.login('alice', 'secret')[0])
            self.assertIsNone(fb.create_lobby('alice'))
            self.assertFalse(fb.join_lobby('123456', 'bob')[0])


if __name__ == '__main__':
    unittest.main()
