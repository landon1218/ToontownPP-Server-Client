"""Execute production lifecycle methods with the real RelatedObjectMgr, no server."""
import ast
import os
import sys
import types
import unittest
from functools import partial

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from direct.distributed.RelatedObjectMgr import RelatedObjectMgr
from direct.showbase.MessengerGlobal import messenger


def methods(path, class_name, names, namespace):
    with open(os.path.join(ROOT, path)) as source:
        tree = ast.parse(source.read(), path)
    cls = next(node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == class_name)
    cls.bases = []
    cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef)
                and node.name in names]
    tree.body = [cls]
    exec(compile(tree, path, 'exec'), namespace)
    return namespace[class_name]


Elevator = methods('toontown/building/DistributedElevator.py', 'DistributedElevator',
                   ['fillSlot', 'emptySlot', 'emptySlot5', 'gotToon', 'setBldgDoId',
                    'gotBldg', 'disable'],
                   {'PythonUtil': types.SimpleNamespace(Functor=partial),
                    'DistributedObject': types.SimpleNamespace(DistributedObject=
                        types.SimpleNamespace(disable=lambda obj: None))})
Exterior = methods('toontown/building/DistributedElevatorExt.py', 'DistributedElevatorExt',
                   ['setFloor'], {'LIGHT_OFF_COLOR': 'off', 'LIGHT_ON_COLOR': 'on'})
News = methods('toontown/ai/NewsManager.py', 'NewsManager', ['getPopulation'], {})


class ElevatorTests(unittest.TestCase):
    def setUp(self):
        self.cr = types.SimpleNamespace(doId2do={}, doId2ownerView={})
        self.manager = RelatedObjectMgr(self.cr)
        self.cr.relatedObjectMgr = self.manager
        self.e = Elevator()
        self.e.cr = self.cr
        self.e.doId = 123
        self.e.toonRequests = {}
        self.e.deferredSlots = []
        self.e.bldgRequest = None
        self.e.fillSlotTrack = None
        self.e.isSetup = False
        self.e.notify = types.SimpleNamespace(debug=lambda *a: None, warning=lambda *a: None)

    def tearDown(self):
        self.manager.destroy()

    def generate(self, doId):
        obj = types.SimpleNamespace(doId=doId)
        self.cr.doId2do[doId] = obj
        messenger.send('generate-%s' % doId, [obj])
        return obj

    def test_exit_cancels_late_toon(self):
        self.e.fillSlot(0, 456, 1)
        self.e.emptySlot(0, 456, 0, 0)
        self.generate(456)
        self.assertEqual(self.e.deferredSlots, [])
        self.assertEqual(self.manager.pendingObjects, {})

    def test_zero_ram_fill_cancels_late_toon(self):
        self.e.fillSlot(0, 456)
        self.e.fillSlot(0, 0)
        self.generate(456)
        self.assertEqual(self.e.deferredSlots, [])

    def test_zero_ram_exit_does_not_cancel_current_boarder(self):
        self.e.fillSlot(0, 456, 1)
        self.e.emptySlot(0, 0, 0, 0)
        self.generate(456)
        self.assertEqual(self.e.deferredSlots, [(0, 456, 1)])

    def test_latest_seat_update_wins(self):
        self.generate(456)
        self.generate(789)
        self.e.fillSlot(0, 456)
        self.e.fillSlot(1, 456)
        self.e.fillSlot(0, 789)
        self.assertEqual(self.e.deferredSlots, [(1, 456, 0), (0, 789, 0)])
        self.e.fillSlot(0, 0)
        self.assertEqual(self.e.deferredSlots, [(1, 456, 0)])

    def test_late_toon_retains_boarding_show(self):
        self.e.fillSlot(0, 456, 1)
        self.generate(456)
        self.assertEqual(self.e.deferredSlots, [(0, 456, 1)])

    def test_disable_cancels_all_pending_objects_and_seats(self):
        self.e.setBldgDoId(999)
        self.e.fillSlot(0, 456)
        self.e.deferredSlots = [(1, 789, 0)]
        self.e.clearToonTracks = lambda: None
        self.e.fsm = types.SimpleNamespace(request=lambda *a: None)
        self.e.disable()
        self.generate(456)
        self.generate(999)
        self.assertEqual(self.manager.pendingObjects, {})
        self.assertEqual(self.e.deferredSlots, [])

    def test_building_request_has_no_expiring_deadline(self):
        self.e.setBldgDoId(999)
        self.assertIsNone(self.e.bldgRequest[-1])  # RelatedObjectMgr timeout task
        setups = []
        self.e.setupElevator = lambda: setups.append(True)
        self.generate(999)
        self.assertEqual(setups, [True])

    def test_replaced_building_request_is_cancelled(self):
        self.e.setBldgDoId(999)
        self.e.setBldgDoId(888)
        self.assertNotIn(999, self.manager.pendingObjects)
        self.assertIn(888, self.manager.pendingObjects)

    def test_sixth_seat_forwards_server_countdown(self):
        calls = []
        self.e.emptySlot = lambda *args: calls.append(args)
        self.e.emptySlot5(456, 1, 22, 7)
        self.assertEqual(calls, [(5, 456, 1, 22, 7)])

    def test_floor_arrives_before_building(self):
        e = Exterior()
        e.currentFloor = -1
        e.setFloor(2)
        self.assertEqual(e.currentFloor, 2)
        colors = []
        e.bldg = types.SimpleNamespace(floorIndicator=[None, None,
            types.SimpleNamespace(setColor=colors.append)])
        e.setFloor(e.currentFloor)
        self.assertEqual(colors[-1], 'on')
        e.setFloor(-1)
        self.assertEqual(colors[-1], 'off')
        e.setFloor(5)  # Never index beyond the loaded indicators.

    def test_population_getter(self):
        news = News()
        news.population = 17
        self.assertEqual(news.getPopulation(), 17)


if __name__ == '__main__':
    unittest.main(verbosity=2)
