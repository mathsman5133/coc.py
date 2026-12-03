import json
import unittest
from pathlib import Path
from types import SimpleNamespace

import coc
from coc.enums import BattleType
from coc.miscmodels import BattleLogEntry, BattleLogResource
from coc.players import Player

MOCK_BATTLE_LOG = json.loads(
    (Path(__file__).parent / "mockdata" / "players" / "battle_log" / "FOUND.json").read_text()
)["body"]


class TestBattleType(unittest.TestCase):
    def test_values(self):
        self.assertEqual(BattleType.home_village.value, "homeVillage")
        self.assertEqual(BattleType.ranked.value, "ranked")
        self.assertEqual(BattleType.legend.value, "legend")

    def test_lookup_by_value(self):
        self.assertIs(BattleType("homeVillage"), BattleType.home_village)
        self.assertIs(BattleType("ranked"), BattleType.ranked)
        self.assertIs(BattleType("legend"), BattleType.legend)

    def test_string_equality(self):
        self.assertEqual(BattleType.legend, "legend")
        self.assertEqual(BattleType.home_village, "homeVillage")
        self.assertNotEqual(BattleType.ranked, "legend")


class TestBattleLogResource(unittest.TestCase):
    def test_parsing(self):
        resource = BattleLogResource(data={"name": "Gold", "amount": 523000})
        self.assertEqual(resource.name, "Gold")
        self.assertEqual(resource.amount, 523000)

    def test_defaults(self):
        resource = BattleLogResource(data={})
        self.assertEqual(resource.name, "")
        self.assertEqual(resource.amount, 0)

    def test_equality(self):
        self.assertEqual(
            BattleLogResource(data={"name": "Gold", "amount": 1}),
            BattleLogResource(data={"name": "Gold", "amount": 1}),
        )
        self.assertNotEqual(
            BattleLogResource(data={"name": "Gold", "amount": 1}),
            BattleLogResource(data={"name": "Elixir", "amount": 1}),
        )

    def test_repr(self):
        self.assertEqual(repr(BattleLogResource(data={"name": "Gold", "amount": 5})),
                         "<BattleLogResource name='Gold' amount=5>")


class TestBattleLogEntry(unittest.TestCase):
    def test_parsing(self):
        item = MOCK_BATTLE_LOG["items"][0]
        entry = BattleLogEntry(data=item)
        self.assertIs(entry.battle_type, BattleType.home_village)
        self.assertIs(entry.attack, False)
        self.assertEqual(entry.army_share_code, item["armyShareCode"])
        self.assertEqual(entry.opponent_player_tag, item["opponentPlayerTag"])
        self.assertEqual(entry.opponent_name, item["opponentName"])
        self.assertEqual(entry.opponent_town_hall_level, item["opponentTownHallLevel"])
        self.assertEqual(entry.stars, item["stars"])
        self.assertEqual(entry.destruction_percentage, item["destructionPercentage"])
        self.assertEqual(entry.battle_time, item["battleTime"])
        self.assertIsInstance(entry.battle_time, int)
        self.assertEqual(entry.battle_timestamp, item["battleTimestamp"])

    def test_looted_resources(self):
        item = MOCK_BATTLE_LOG["items"][0]
        entry = BattleLogEntry(data=item)
        self.assertEqual(entry.looted_resources, [BattleLogResource(data=r) for r in item["lootedResources"]])
        self.assertTrue(all(isinstance(r, BattleLogResource) for r in entry.looted_resources))
        self.assertEqual(entry.looted_resources[0], BattleLogResource(data={"name": "Elixir", "amount": 1425222}))
        self.assertEqual(len(entry.extra_looted_resources), len(item["extraLootedResources"]))
        self.assertEqual(len(entry.available_loot), len(item["availableLoot"]))

    def test_enum_types(self):
        entries = [BattleLogEntry(data=item) for item in MOCK_BATTLE_LOG["items"]]
        self.assertEqual([e.battle_type for e in entries], [BattleType.home_village])
        self.assertIs(BattleLogEntry(data={"battleType": "ranked"}).battle_type, BattleType.ranked)
        self.assertIs(BattleLogEntry(data={"battleType": "legend"}).battle_type, BattleType.legend)

    def test_defaults_on_empty_data(self):
        entry = BattleLogEntry(data={})
        self.assertIsNone(entry.battle_type)
        self.assertIs(entry.attack, False)
        self.assertEqual(entry.stars, 0)
        self.assertEqual(entry.destruction_percentage, 0)
        self.assertEqual(entry.looted_resources, [])
        self.assertEqual(entry.opponent_name, "")

    def test_equality(self):
        first = BattleLogEntry(data=MOCK_BATTLE_LOG["items"][0])
        second = BattleLogEntry(data=MOCK_BATTLE_LOG["items"][0])
        other = BattleLogEntry(data={"battleType": "ranked", "stars": 2})
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)

    def test_repr(self):
        entry = BattleLogEntry(data={"battleType": "legend"})
        self.assertEqual(repr(entry), "<BattleLogEntry battleType=<BattleType.legend: 'legend'>>")


class TestBattleLogClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.client = coc.Client()

        async def fake_get_battle_log(player_tag, **kwargs):
            return MOCK_BATTLE_LOG

        self.client.http = SimpleNamespace(get_battle_log=fake_get_battle_log)

    async def test_get_battle_log(self):
        entries = await self.client.get_battle_log("#2PP")
        self.assertEqual(len(entries), len(MOCK_BATTLE_LOG["items"]))
        self.assertTrue(all(isinstance(e, BattleLogEntry) for e in entries))
        self.assertIs(entries[0].battle_type, BattleType.home_village)
        self.assertEqual(entries[0].opponent_name, MOCK_BATTLE_LOG["items"][0]["opponentName"])

    async def test_get_battle_log_cls_validation(self):
        with self.assertRaises(TypeError):
            await self.client.get_battle_log("#2PP", cls=BattleLogResource)

    async def test_get_battle_log_custom_cls(self):
        class MyEntry(BattleLogEntry):
            pass

        entries = await self.client.get_battle_log("#2PP", cls=MyEntry)
        self.assertTrue(all(isinstance(e, MyEntry) for e in entries))

    async def test_player_battle_log(self):
        player = Player(data={"tag": "#2PP", "name": "Morgil"}, client=self.client)
        entries = await player.battle_log()
        self.assertEqual(len(entries), len(MOCK_BATTLE_LOG["items"]))
        self.assertIs(entries[0].battle_type, BattleType.home_village)


class TestBattleLogRoute(unittest.TestCase):
    def test_route(self):
        from coc.http import HTTPClient, Route

        captured = {}

        def fake_request(route, **kwargs):
            captured["route"] = route
            return "response"

        http = HTTPClient.__new__(HTTPClient)
        http.base_url = "https://api.clashofclans.com/v1"
        http.request = fake_request
        result = http.get_battle_log("#2PP")
        self.assertEqual(result, "response")
        self.assertEqual(captured["route"].method, "GET")
        self.assertIn("/players/%232PP/battlelog", captured["route"].url)


if __name__ == "__main__":
    unittest.main()
