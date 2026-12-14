"""Client-local suit planner fallback for Cogs whose DistributedSuitPlanner never arrives.

Extracts the real fallback code from toontown/suit/DistributedSuit.py (the full
module needs a running client) and checks it builds a planner from street DNA
that generates the same suit paths as a planner set up the AI's way.
"""
import ast
import builtins
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from panda3d.core import getModelPath
getModelPath().appendDirectory('resources')

import otp.otpbase.PythonUtil  # noqa: F401
from panda3d.toontown import loadDNAFileAI
from direct.directnotify import DirectNotifyGlobal


class _Loader:
    def loadDNAFileAI(self, dnaStore, dnaFile):
        return loadDNAFileAI(dnaStore, dnaFile)


builtins.loader = _Loader()
builtins.__dev__ = False
from direct.showbase.BulletinBoardGlobal import bulletinBoard
builtins.bboard = bulletinBoard

from toontown.suit import SuitPlannerBase
from toontown.hood import ZoneUtil

WANTED = ('_LocalSuitPlanner', 'getLocalSuitPlanner', '_localSuitPlanners')
with open(os.path.join(ROOT, 'toontown', 'suit', 'DistributedSuit.py')) as source:
    tree = ast.parse(source.read())
tree.body = [node for node in tree.body
             if (isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in WANTED)
             or (isinstance(node, ast.Assign) and any(getattr(t, 'id', None) in WANTED for t in node.targets))]
fallback = {'SuitPlannerBase': SuitPlannerBase, 'DirectNotifyGlobal': DirectNotifyGlobal,
            'DistributedSuitBase': types.SimpleNamespace(DistributedSuitBase=types.SimpleNamespace(
                notify=DirectNotifyGlobal.directNotify.newCategory('TestSuit')))}
exec(compile(tree, 'DistributedSuit.py', 'exec'), fallback)
getLocalSuitPlanner = fallback['getLocalSuitPlanner']


class _AIStylePlanner(SuitPlannerBase.SuitPlannerBase):
    def __init__(self, zoneId):
        SuitPlannerBase.SuitPlannerBase.__init__(self)
        self.zoneId = zoneId
        self.setupDNA()


class LocalSuitPlannerTests(unittest.TestCase):
    def test_extracted_all_parts(self):
        for name in WANTED:
            self.assertIn(name, fallback)

    def test_street_branch_zone(self):
        self.assertEqual(ZoneUtil.getBranchZone(2117), 2100)
        local = getLocalSuitPlanner(2100)
        self.assertIsNotNone(local)
        self.assertGreater(len(local.pointIndexes), 10)
        self.assertIs(local, getLocalSuitPlanner(2100))

    def test_paths_match_reference_planner(self):
        local = getLocalSuitPlanner(2100)
        ref = _AIStylePlanner(2100)
        compared = 0
        points = [p.getIndex() for p in local.streetPointList]
        for s in points[:8]:
            for e in points[-8:]:
                a = local.genPath(local.pointIndexes[s], local.pointIndexes[e], 0, 25)
                b = ref.genPath(ref.pointIndexes[s], ref.pointIndexes[e], 0, 25)
                self.assertEqual(a is None, b is None)
                if a is None:
                    continue
                self.assertEqual([a.getPointIndex(i) for i in range(a.getNumPoints())],
                                 [b.getPointIndex(i) for i in range(b.getNumPoints())])
                compared += 1
        self.assertGreater(compared, 0)

    def test_missing_dna_is_cached_as_none(self):
        self.assertIsNone(getLocalSuitPlanner(98700))
        self.assertIn(98700, fallback['_localSuitPlanners'])


if __name__ == '__main__':
    unittest.main()
