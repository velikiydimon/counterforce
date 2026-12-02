"""REST contract tests against an in-memory RTDB transport; no live writes."""
import io
import json
import unittest
import urllib.error
from unittest.mock import patch
from cf.net import Firebase


class Response(io.BytesIO):
    def __init__(self, data, revision):
        super().__init__(json.dumps(data).encode())
        self.headers = {'ETag': str(revision)}


class Database:
    def __init__(self):
        self.data = {}
        self.revision = 0

    def open(self, request, timeout=0):
        path = request.full_url.split('.app/', 1)[1].removesuffix('.json')
        node = self.data
        keys = path.split('/')
        for key in keys[:-1]:
            node = node.setdefault(key, {})
        key = keys[-1]
        if request.get_method() == 'PUT':
            match = request.get_header('If-match')
            if match is not None and match != str(self.revision):
                raise urllib.error.HTTPError(request.full_url, 412, 'conflict', {}, None)
            node[key] = json.loads(request.data)
            self.revision += 1
        elif request.get_method() == 'PATCH':
            node.setdefault(key, {}).update(json.loads(request.data))
            self.revision += 1
        return Response(node.get(key), self.revision)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.transport = patch('urllib.request.urlopen', side_effect=self.db.open)
        self.transport.start()
        self.addCleanup(self.transport.stop)
        self.fb = Firebase()

    def test_shared_match_assignment_and_bot_slots(self):
        with patch('cf.net.time.time', return_value=100):
            self.assertIsNone(self.fb.matchmake('alice')['match'])
            self.assertIsNone(self.fb.matchmake('bob')['match'])
        with patch('cf.net.time.time', return_value=113):
            alice = self.fb.matchmake('alice')['match']
            bob = self.fb.matchmake('bob')['match']
        self.assertEqual(alice['id'], bob['id'])
        self.assertEqual(alice['host'], bob['host'])
        self.assertEqual(set(alice['teams']), {'alice', 'bob'})
        self.assertEqual(len(set(alice['teams'].values())), 2)

    def test_auth_no_overwrite(self):
        self.assertTrue(self.fb.register('alice', 'secret')[0])
        self.assertFalse(self.fb.register('alice', 'changed')[0])
        self.assertFalse(self.fb.login('alice', 'wrong')[0])
        self.assertTrue(self.fb.login('alice', 'secret')[0])
        self.assertNotIn('secret', json.dumps(self.db.data))

    def test_start_requires_ready_and_returns_frozen_roster(self):
        code = self.fb.create_lobby('alice')
        self.fb.join_lobby(code, 'bob')
        self.assertIsNone(self.fb.start_lobby(code, 'bob'))
        self.assertIsNone(self.fb.start_lobby(code, 'alice'))
        self.fb.set_ready(code, 'bob', True)
        result = self.fb.start_lobby(code, 'alice')
        self.assertEqual(result['state'], 'starting')
        self.assertTrue(result['match_id'].startswith('lobby_'))
        self.assertIsNone(self.fb.set_team(code, 'bob', 'CT'))
        self.assertFalse(self.fb.join_lobby(code, 'charlie')[0])
        self.assertEqual(self.fb.get_lobby(code)['match_id'], result['match_id'])

    def test_null_queue_from_realtime_database(self):
        self.db.data['matchmaking'] = {'queue': None, 'assignments': None}
        self.assertIsNone(self.fb.matchmake('alice')['match'])

    def test_team_capacity(self):
        code = self.fb.create_lobby('alice')
        for index in range(9):
            self.assertTrue(self.fb.join_lobby(code, f'user{index}', 'CT')[0])
        players = self.fb.get_lobby(code)['players']
        self.assertEqual(sum(p['team'] == 'CT' for p in players.values()), 5)
        self.assertEqual(sum(p['team'] == 'T' for p in players.values()), 5)
        self.assertFalse(self.fb.join_lobby(code, 'overflow')[0])

    def test_lobby_join(self):
        code = self.fb.create_lobby('alice')
        self.assertTrue(self.fb.join_lobby(code, 'bob')[0])
        lobby = self.fb.get_lobby(code)
        self.assertEqual(set(lobby['players']), {'alice', 'bob'})
        self.assertEqual(lobby['host'], 'alice')
        self.fb.set_lobby_state(code, 'starting')
        self.assertFalse(self.fb.join_lobby(code, 'charlie')[0])


if __name__ == '__main__':
    unittest.main()
