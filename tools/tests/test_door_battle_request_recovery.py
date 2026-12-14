"""Regression checks for black doors and the Cog-collision freeze.

* A DistributedDoor disabled while its door is opening/open (zone change while
  a Toon or bot uses it) used to leave the street geometry with the door swung
  open and the black doorFrameHole showing; the next generate starts 'closed'
  and never closed it again.
* A Cog collision parks the client in WaitForBattle until the AI answers.  The
  AI must always answer, and the client must not wait forever.

Runs with the bundled Panda3D Python; no server or window is needed.  Client
modules that need a running game are stubbed.
"""
import ast
import builtins
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from panda3d.core import NodePath, Vec3


def _stubModule(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


class _FakeLoader:
    def loadSfx(self, path):
        return None


_render = NodePath('render')
_fakeBase = types.SimpleNamespace(loader=_FakeLoader(), render=_render, destroy=lambda: None)
builtins.base = _fakeBase

# DistributedDoor imports client-only modules; stub just those.
_stubModule('toontown.toonbase.ToonBaseGlobal', base=_fakeBase)
try:
    import panda3d.otp  # noqa: F401
except ImportError:
    _stubModule('panda3d.otp', Nametag=object, NametagGroup=object)
_stubModule('toontown.suit.Suit', Suit=type('Suit', (), {}))
_stubModule('toontown.toontowngui.TeaserPanel', TeaserPanel=object)

from toontown.building import DistributedDoor as DoorModule  # noqa: E402
from toontown.building import DoorTypes  # noqa: E402

BLOCK = 20


def _buildHq(geom):
    """A Toon HQ landmark shaped like the DNA output the door code searches."""
    building = geom.attachNewNode('tb%d:toon_landmark_hqTT_DNARoot' % BLOCK)
    origin = building.attachNewNode('door_origin_0')
    origin.setPos(10, 5, 0)
    origin.setH(90)
    door = origin.attachNewNode('door_0')
    nodes = {}
    for name in ('rightDoor', 'leftDoor', 'doorFrameHoleRight', 'doorFrameHoleLeft'):
        nodes[name] = door.attachNewNode(name)
    nodes['doorFrameHoleRight'].hide()
    nodes['doorFrameHoleLeft'].hide()
    door.attachNewNode('door_trigger_%d' % BLOCK)
    return building, nodes


class _FakeCR:
    """Just enough ClientRepository for a DistributedObject's life cycle."""

    def __init__(self, geom):
        self.doId2do = {}
        self.playGame = types.SimpleNamespace(
            hood=types.SimpleNamespace(loader=types.SimpleNamespace(geom=geom)))

    def __getattr__(self, name):
        # openAutoInterests, closeAutoInterests, ... are no-ops here.
        return lambda *args, **kwargs: None


def _makeDoor(geom):
    cr = _FakeCR(geom)
    door = DoorModule.DistributedDoor(cr)
    door.generate()
    door.doId = 1000
    door.setZoneIdAndBlock(2000, BLOCK)
    door.setDoorType(DoorTypes.EXT_HQ)
    door.setDoorIndex(0)
    door.setSwing(3)
    door.setState('closed', 0)
    door.setExitDoorState('closed', 0)
    door.setupNametag = lambda: None    # needs a running client
    door.doPostAnnounceGenerate()
    return door


def _looksOpen(nodes, side, origin):
    door = nodes['%sDoor' % side]
    hole = nodes['doorFrameHole%s' % side.capitalize()]
    return (not hole.node().isOverallHidden()) or abs(door.getH(origin)) > 1.0


class DoorVisualResetTests(unittest.TestCase):
    def setUp(self):
        self.geom = _render.attachNewNode('geom')
        self.building, self.nodes = _buildHq(self.geom)
        self.origin = self.building.find('**/door_origin_0')

    def tearDown(self):
        self.geom.removeNode()

    def _interruptedOpen(self, exitDoor):
        door = _makeDoor(self.geom)
        if exitDoor:
            door.exitDoorFSM.request('opening', [0])
            door.doorExitTrack.finish()
        else:
            door.fsm.request('opening', [0])
            door.doorTrack.finish()
        side = 'left' if exitDoor else 'right'
        # This is the state a zone change used to freeze into the geometry.
        self.assertTrue(_looksOpen(self.nodes, side, self.origin))
        return door, side

    def test_disable_closes_entrance_door_left_open(self):
        door, side = self._interruptedOpen(exitDoor=False)
        door.disable()
        self.assertFalse(_looksOpen(self.nodes, side, self.origin))

    def test_disable_closes_exit_door_left_open(self):
        door, side = self._interruptedOpen(exitDoor=True)
        door.disable()
        self.assertFalse(_looksOpen(self.nodes, side, self.origin))

    def test_new_closed_generate_closes_door_left_open(self):
        # Geometry left open by some earlier object (e.g. older client code).
        self.nodes['rightDoor'].setH(self.origin, 100)
        self.nodes['doorFrameHoleRight'].show()
        self.nodes['leftDoor'].setH(self.origin, -100)
        self.nodes['doorFrameHoleLeft'].show()
        _makeDoor(self.geom)   # generates in 'closed' and announces
        self.assertFalse(_looksOpen(self.nodes, 'right', self.origin))
        self.assertFalse(_looksOpen(self.nodes, 'left', self.origin))

    def test_closed_door_is_not_moved(self):
        self.nodes['rightDoor'].setPos(1, 2, 3)
        before = self.nodes['rightDoor'].getMat(self.geom)
        door = _makeDoor(self.geom)
        door.resetDoorVisuals()
        self.assertTrue(self.nodes['rightDoor'].getMat(self.geom).almostEqual(before))
        self.assertTrue(self.nodes['doorFrameHoleRight'].node().isOverallHidden())

    def test_reset_without_cached_building_is_harmless(self):
        door = _makeDoor(self.geom)
        door.__dict__.pop('building', None)
        door.resetDoorVisuals()


def _extractMethods(path, className, names, namespace):
    with open(os.path.join(ROOT, path)) as source:
        tree = ast.parse(source.read())
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == className:
            body = [n for n in node.body
                    if (isinstance(n, ast.FunctionDef) and n.name in names)
                    or (isinstance(n, ast.Assign) and any(getattr(t, 'id', None) in names for t in n.targets))]
            node.body = body
            node.bases = []
            node.decorator_list = []
            module = ast.Module(body=[node], type_ignores=[])
            exec(compile(module, path, 'exec'), namespace)
            return namespace[className]
    raise AssertionError('no class %s in %s' % (className, path))


class _Toon:
    def __init__(self, doId):
        self.doId = doId
        self.battleId = 0

    def getBattleId(self):
        return max(self.battleId, 0)

    def b_setBattleId(self, battleId):
        self.battleId = battleId


class _BattleMgr:
    def __init__(self, behaviour):
        self.behaviour = behaviour

    def newBattle(self, cellId, zoneId, pos, suit, toonId, *args):
        toon = self.air.doId2do[toonId]
        if self.behaviour == 'new':
            toon.b_setBattleId(-1)      # addToon before the battle has a doId
            toon.b_setBattleId(5555)    # DistributedBattleAI.generate
        elif self.behaviour == 'join':
            toon.b_setBattleId(5555)    # signupToon -> addToon
        elif self.behaviour == 'refuse':
            pass                        # signupToon -> denyLocalToonJoin
        elif self.behaviour == 'raise':
            raise RuntimeError('battle construction failed')


class SuitPlannerRequestBattleTests(unittest.TestCase):
    TOON = 4242
    ZONE = 2101

    def _planner(self, behaviour):
        from direct.directnotify import DirectNotifyGlobal
        ns = {'ZoneUtil': types.SimpleNamespace(getCanonicalZoneId=lambda z: z),
              'simbase': types.SimpleNamespace(config=types.SimpleNamespace(GetBool=lambda *a: False)),
              'SuitLeg': types.SimpleNamespace(TWalk=1)}
        cls = _extractMethods('toontown/suit/DistributedSuitPlannerAI.py', 'DistributedSuitPlannerAI',
                              ('requestBattle',), ns)
        planner = cls.__new__(cls)
        planner.notify = DirectNotifyGlobal.directNotify.newCategory('TestSP')
        self.toon = _Toon(self.TOON)
        planner.air = types.SimpleNamespace(doId2do={self.TOON: self.toon})
        planner.battlePosDict = {self.ZONE: Vec3(0, 0, 0)}
        planner.cellToGagBonusDict = {}
        planner.SuitHoodInfo = [[0] * 20]
        planner.hoodInfoIdx = 0
        planner.SUIT_HOOD_INFO_SMAX = 0
        planner.zoneInfo = {self.ZONE: []}
        planner.battleMgr = _BattleMgr(behaviour)
        planner.battleMgr.air = planner.air
        planner._DistributedSuitPlannerAI__battleFinished = None
        return planner

    def _request(self, behaviour):
        planner = self._planner(behaviour)
        suit = types.SimpleNamespace(doId=77)
        return planner.requestBattle(self.ZONE, suit, self.TOON)

    def test_new_battle_keeps_battle_id(self):
        self.assertEqual(self._request('new'), 1)
        self.assertEqual(self.toon.battleId, 5555)

    def test_join_existing_battle_keeps_battle_id(self):
        self.assertEqual(self._request('join'), 1)
        self.assertEqual(self.toon.battleId, 5555)

    def test_refused_join_releases_placeholder(self):
        self.assertEqual(self._request('refuse'), 0)
        self.assertEqual(self.toon.battleId, 0)

    def test_failed_battle_releases_placeholder(self):
        with self.assertRaises(RuntimeError):
            self._request('raise')
        self.assertEqual(self.toon.battleId, 0)

    def test_unknown_toon_is_refused(self):
        planner = self._planner('new')
        planner.air.doId2do.clear()
        self.assertEqual(planner.requestBattle(self.ZONE, types.SimpleNamespace(doId=77), self.TOON), 0)


class SuitRequestBattleAlwaysAnswersTests(unittest.TestCase):
    TOON = 4242

    def _suit(self, sp, toonKnown=True):
        from direct.directnotify import DirectNotifyGlobal
        import traceback
        ns = {'traceback': traceback, 'Point3': Vec3, 'Vec3': Vec3,
              'SuitLeg': types.SimpleNamespace(TWalk=1),
              'SuitDialog': types.SimpleNamespace(getBrushOffIndex=lambda name: 0)}
        cls = _extractMethods('toontown/suit/DistributedSuitAI.py', 'DistributedSuitAI',
                              ('requestBattle', '__requestBattle'), ns)
        suit = cls.__new__(cls)
        suit.notify = DirectNotifyGlobal.directNotify.newCategory('TestSuit')
        suit.notify.setWarning(False)
        suit.doId = 77
        suit.zoneId = 2101
        suit.pathState = 1
        suit.legType = 1
        suit.sp = sp
        suit.denied = []
        suit.air = types.SimpleNamespace(getAvatarIdFromSender=lambda: self.TOON,
                                         doId2do={self.TOON: object()} if toonKnown else {})
        suit.d_denyBattle = suit.denied.append
        suit.b_setBrushOff = lambda index: None
        suit.getStyleName = lambda: 'f'
        suit.getDoId = lambda: 77
        return suit

    def test_unknown_toon_is_denied(self):
        suit = self._suit(types.SimpleNamespace(requestBattle=lambda *a: 1), toonKnown=False)
        suit.requestBattle(0, 0, 0, 0, 0, 0)
        self.assertEqual(suit.denied, [self.TOON])

    def test_missing_planner_is_denied(self):
        suit = self._suit(None)
        suit.requestBattle(0, 0, 0, 0, 0, 0)
        self.assertEqual(suit.denied, [self.TOON])

    def test_planner_exception_is_denied(self):
        def boom(*args):
            raise RuntimeError('boom')
        suit = self._suit(types.SimpleNamespace(requestBattle=boom))
        suit.requestBattle(0, 0, 0, 0, 0, 0)
        self.assertEqual(suit.denied, [self.TOON])

    def test_accepted_battle_is_not_denied(self):
        suit = self._suit(types.SimpleNamespace(requestBattle=lambda *a: 1))
        suit.requestBattle(0, 0, 0, 0, 0, 0)
        self.assertEqual(suit.denied, [])

    def test_refused_battle_is_denied(self):
        suit = self._suit(types.SimpleNamespace(requestBattle=lambda *a: 0))
        suit.requestBattle(0, 0, 0, 0, 0, 0)
        self.assertEqual(suit.denied, [self.TOON])


class _FakeTaskMgr:
    def __init__(self):
        self.tasks = {}

    def remove(self, name):
        self.tasks.pop(name, None)

    def doMethodLater(self, delay, func, name):
        self.tasks[name] = (delay, func)


class _FakeFsm:
    def __init__(self, state):
        self.state = state

    def getCurrentState(self):
        return types.SimpleNamespace(getName=lambda: self.state)


class WaitForBattleTimeoutTests(unittest.TestCase):
    def _place(self, state):
        from direct.directnotify import DirectNotifyGlobal
        from panda3d.core import ConfigVariableDouble
        self.taskMgr = _FakeTaskMgr()
        ns = {'ConfigVariableDouble': ConfigVariableDouble, 'taskMgr': self.taskMgr,
              'base': types.SimpleNamespace(
                  localAvatar=types.SimpleNamespace(battleId=0, b_setAnimState=lambda *a: None),
                  cr=types.SimpleNamespace(doId2do={}))}
        cls = _extractMethods('toontown/battle/BattlePlace.py', 'BattlePlace',
                              ('WaitForBattleTimeout', '_getWaitForBattleTaskName', 'enterWaitForBattle',
                               'exitWaitForBattle', '_handleWaitForBattleTimeout'), ns)
        place = cls()
        place.notify = DirectNotifyGlobal.directNotify.newCategory('TestPlace')
        place.notify.setWarning(False)
        place.zoneId = 2101
        place.fsm = _FakeFsm(state)
        place.requested = []
        place.setState = place.requested.append
        return place

    def test_timeout_returns_to_walk(self):
        place = self._place('WaitForBattle')
        place.enterWaitForBattle()
        (delay, func), = self.taskMgr.tasks.values()
        self.assertGreater(delay, 0)
        func(types.SimpleNamespace(done=0))
        self.assertEqual(place.requested, ['walk'])

    def test_answered_request_cancels_timeout(self):
        place = self._place('WaitForBattle')
        place.enterWaitForBattle()
        place.exitWaitForBattle()
        self.assertEqual(self.taskMgr.tasks, {})

    def test_stale_timeout_does_nothing(self):
        place = self._place('WaitForBattle')
        place.enterWaitForBattle()
        (delay, func), = self.taskMgr.tasks.values()
        place.fsm.state = 'battle'
        func(types.SimpleNamespace(done=0))
        self.assertEqual(place.requested, [])


if __name__ == '__main__':
    unittest.main()
