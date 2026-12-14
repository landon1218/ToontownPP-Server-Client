import os
import tempfile
from direct.task.Task import Task
import json
from otp.ai.AIBaseGlobal import *
from . import DistributedBuildingAI, HQBuildingAI, GagshopBuildingAI, PetshopBuildingAI
from toontown.building.KartShopBuildingAI import KartShopBuildingAI
from toontown.building import DistributedAnimBuildingAI
from direct.directnotify import DirectNotifyGlobal
from toontown.hood import ZoneUtil
import time, random

class DistributedBuildingMgrAI:
    notify = DirectNotifyGlobal.directNotify.newCategory('DistributedBuildingMgrAI')

    # save() dumps the whole branch whenever any one building finishes a
    # transition, so a building that happens to be mid-transition at that
    # moment is written out in a "becoming"/"clearOut" state.  Restoring those
    # as Toon buildings quietly handed back every takeover that was in flight.
    # These groupings are the ones DistributedBuildingAI.isSuitBuilding() and
    # isCogdo() already use, so a building that counted as Cog-occupied before
    # a restart still counts as Cog-occupied after one.
    SUIT_STATES = ('suit', 'becomingSuit', 'clearOutToonInterior')
    COGDO_STATES = ('cogdo', 'becomingCogdo', 'becomingCogdoFromCogdo',
                    'clearOutToonInteriorForCogdo')

    def __init__(self, air, branchID, dnaStore, trophyMgr):
        self.branchID = branchID
        self.canonicalBranchID = ZoneUtil.getCanonicalZoneId(branchID)
        self.air = air
        self.__buildings = {}
        self.dnaStore = dnaStore
        self.trophyMgr = trophyMgr
        self.shard = str(air.districtId)
        self.backupExtension = '.bu'
        self.findAllLandmarkBuildings()
        self.doLaterTask = None
        return

    def cleanup(self):
        taskMgr.remove(str(self.branchID) + '_delayed_save-timer')
        # Flush before tearing anything down: building.cleanup() drives each
        # FSM to its final state, so anything saved after this loop would
        # record 'off' for every block.  This runs on district shutdown and
        # every time a lazy district puts an empty hood to sleep.
        self.save()
        for building in list(self.__buildings.values()):
            building.cleanup()

        self.__buildings = {}

    def isValidBlockNumber(self, blockNumber):
        return blockNumber in self.__buildings

    def delayedSaveTask(self, task):
        self.save()
        self.doLaterTask = None
        return Task.done

    def isSuitBlock(self, blockNumber):
        return self.__buildings[blockNumber].isSuitBlock()

    def getSuitBlocks(self):
        blocks = []
        for i in list(self.__buildings.values()):
            if i.isSuitBlock():
                blocks.append(i.getBlock()[0])

        return blocks

    def isCogdoBlock(self, blockNumber):
        return self.__buildings[blockNumber].isCogdo()

    def getCogdoBlocks(self):
        blocks = []
        for i in list(self.__buildings.values()):
            if i.isCogdo():
                blocks.append(i.getBlock()[0])

        return blocks

    def getEstablishedSuitBlocks(self):
        blocks = []
        for i in list(self.__buildings.values()):
            if i.isEstablishedSuitBlock():
                blocks.append(i.getBlock()[0])

        return blocks

    def getToonBlocks(self):
        blocks = []
        for i in list(self.__buildings.values()):
            if isinstance(i, HQBuildingAI.HQBuildingAI):
                continue
            if not i.isSuitBlock():
                blocks.append(i.getBlock()[0])

        return blocks

    def getBuildings(self):
        return list(self.__buildings.values())

    def getFrontDoorPoint(self, blockNumber):
        return self.__buildings[blockNumber].getFrontDoorPoint()

    def getBuildingTrack(self, blockNumber):
        return self.__buildings[blockNumber].track

    def getBuilding(self, blockNumber):
        return self.__buildings[blockNumber]

    def setFrontDoorPoint(self, blockNumber, point):
        return self.__buildings[blockNumber].setFrontDoorPoint(point)

    def getDNABlockLists(self):
        blocks = []
        hqBlocks = []
        gagshopBlocks = []
        petshopBlocks = []
        kartshopBlocks = []
        animBldgBlocks = []
        for i in range(self.dnaStore.getNumBlockNumbers()):
            blockNumber = self.dnaStore.getBlockNumberAt(i)
            buildingType = self.dnaStore.getBlockBuildingType(blockNumber)
            if buildingType == 'hq':
                hqBlocks.append(blockNumber)
            elif buildingType == 'gagshop':
                gagshopBlocks.append(blockNumber)
            elif buildingType == 'petshop':
                petshopBlocks.append(blockNumber)
            elif buildingType == 'kartshop':
                kartshopBlocks.append(blockNumber)
            elif buildingType == 'animbldg':
                animBldgBlocks.append(blockNumber)
            else:
                blocks.append(blockNumber)

        return (
         blocks, hqBlocks, gagshopBlocks, petshopBlocks, kartshopBlocks, animBldgBlocks)

    def findAllLandmarkBuildings(self):
        buildings = self.load()
        blocks, hqBlocks, gagshopBlocks, petshopBlocks, kartshopBlocks, animBldgBlocks = self.getDNABlockLists()
        for block in blocks:
            self.newBuilding(block, buildings.get(block, None))

        for block in animBldgBlocks:
            self.newAnimBuilding(block, buildings.get(block, None))

        for block in hqBlocks:
            self.newHQBuilding(block)

        for block in gagshopBlocks:
            self.newGagshopBuilding(block)

        if simbase.wantPets:
            for block in petshopBlocks:
                self.newPetshopBuilding(block)

        if simbase.wantKarts:
            for block in kartshopBlocks:
                self.newKartShopBuilding(block)

        return

    def restoredState(self, savedState):
        """Return the state a saved block should come back in.

        Transitional states resolve to whichever side of the takeover they had
        already committed to; anything unrecognised falls back to 'toon'.
        """
        savedState = str(savedState or '')
        if savedState in self.SUIT_STATES:
            return 'suit'
        if savedState in self.COGDO_STATES:
            return 'cogdo'
        return 'toon'

    def restoreBuilding(self, building, blockData):
        """Apply one saved block record to a freshly generated building."""
        building.track = blockData.get('track', 'c')
        building.difficulty = int(blockData.get('difficulty', 1))
        building.numFloors = max(1, min(5, int(blockData.get('numFloors', 1))))
        if not ZoneUtil.isWelcomeValley(building.zoneId):
            building.updateSavedBy(blockData.get('savedBy'))
        else:
            self.notify.warning('we had a cog building in welcome valley %d' % building.zoneId)
        building.becameSuitTime = blockData.get('becameSuitTime', time.time())

        if simbase.config.GetBool('reset-buildings-on-startup', 0):
            building.setState('toon')
            return
        state = self.restoredState(blockData.get('state'))
        if state == 'cogdo':
            # self.air is simbase.air; go through the reference we were handed.
            if not self.air.wantCogdominiums:
                building.setState('toon')
                return
            building.numFloors = DistributedBuildingAI.DistributedBuildingAI.FieldOfficeNumFloors
        building.setState(state)

    def newBuilding(self, blockNumber, blockData=None):
        building = DistributedBuildingAI.DistributedBuildingAI(self.air, blockNumber, self.branchID, self.trophyMgr)
        building.generateWithRequired(self.branchID)
        if blockData:
            self.restoreBuilding(building, blockData)
        else:
            building.setState('toon')
        self.__buildings[blockNumber] = building
        return building

    def newAnimBuilding(self, blockNumber, blockData=None):
        building = DistributedAnimBuildingAI.DistributedAnimBuildingAI(self.air, blockNumber, self.branchID, self.trophyMgr)
        building.generateWithRequired(self.branchID)
        if blockData:
            # Animated buildings are ordinary buildings with an animated door,
            # so they take Cog and Cogdo takeovers like any other block and
            # have to be restored the same way.  This path used to drop the
            # numFloors clamp and turn any saved Cogdo back into a Toon shop.
            self.restoreBuilding(building, blockData)
        else:
            building.setState('toon')
        self.__buildings[blockNumber] = building
        return building

    def newHQBuilding(self, blockNumber):
        dnaStore = self.air.dnaStoreMap[self.canonicalBranchID]
        exteriorZoneId = dnaStore.getZoneFromBlockNumber(blockNumber)
        exteriorZoneId = ZoneUtil.getTrueZoneId(exteriorZoneId, self.branchID)
        interiorZoneId = self.branchID - self.branchID % 100 + 500 + blockNumber
        building = HQBuildingAI.HQBuildingAI(self.air, exteriorZoneId, interiorZoneId, blockNumber)
        self.__buildings[blockNumber] = building
        return building

    def newGagshopBuilding(self, blockNumber):
        dnaStore = self.air.dnaStoreMap[self.canonicalBranchID]
        exteriorZoneId = dnaStore.getZoneFromBlockNumber(blockNumber)
        exteriorZoneId = ZoneUtil.getTrueZoneId(exteriorZoneId, self.branchID)
        interiorZoneId = self.branchID - self.branchID % 100 + 500 + blockNumber
        building = GagshopBuildingAI.GagshopBuildingAI(self.air, exteriorZoneId, interiorZoneId, blockNumber)
        self.__buildings[blockNumber] = building
        return building

    def newPetshopBuilding(self, blockNumber):
        dnaStore = self.air.dnaStoreMap[self.canonicalBranchID]
        exteriorZoneId = dnaStore.getZoneFromBlockNumber(blockNumber)
        exteriorZoneId = ZoneUtil.getTrueZoneId(exteriorZoneId, self.branchID)
        interiorZoneId = self.branchID - self.branchID % 100 + 500 + blockNumber
        building = PetshopBuildingAI.PetshopBuildingAI(self.air, exteriorZoneId, interiorZoneId, blockNumber)
        self.__buildings[blockNumber] = building
        return building

    def newKartShopBuilding(self, blockNumber):
        dnaStore = self.air.dnaStoreMap[self.canonicalBranchID]
        exteriorZoneId = dnaStore.getZoneFromBlockNumber(blockNumber)
        exteriorZoneId = ZoneUtil.getTrueZoneId(exteriorZoneId, self.branchID)
        interiorZoneId = self.branchID - self.branchID % 100 + 500 + blockNumber
        building = KartShopBuildingAI(self.air, exteriorZoneId, interiorZoneId, blockNumber)
        self.__buildings[blockNumber] = building
        return building

    def getFileName(self):
        f = '%s%s_%d_buildings.json' % (self.air.dataFolder, self.shard, self.branchID)
        return f

    def _buildingSnapshot(self):
        buildings = {}
        for i in list(self.__buildings.values()):
            if isinstance(i, HQBuildingAI.HQBuildingAI):
                continue
            buildingData = i.getBuildingData()
            buildings[buildingData['block']] = buildingData
        return buildings

    def saveTo(self, file):
        json.dump(self._buildingSnapshot(), file, indent=2)

    def _atomicWrite(self, fileName, contents):
        # Complete the temporary file before replacing a live snapshot.
        folder = os.path.dirname(os.path.abspath(fileName))
        fd, temporary = tempfile.mkstemp(prefix='.buildings-', suffix='.tmp', dir=folder)
        try:
            with os.fdopen(fd, 'w') as file:
                file.write(contents)
                file.flush()
                os.fsync(file.fileno())
            replace = getattr(os, 'replace', None)
            if replace is not None:
                replace(temporary, fileName)
            else:
                # Python 2 lacks os.replace; retain its Windows fallback.
                # The completed backup remains available if interrupted.
                if os.name == 'nt' and os.path.exists(fileName):
                    os.remove(fileName)
                os.rename(temporary, fileName)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)

    def save(self):
        try:
            fileName = self.getFileName()
            backup = fileName + self.backupExtension
            contents = json.dumps(self._buildingSnapshot(), indent=2)

            # Do not replace a usable backup with a corrupt live file.
            if os.path.exists(fileName):
                try:
                    with open(fileName, 'r') as file:
                        previous = file.read()
                    if not isinstance(json.loads(previous), dict):
                        raise ValueError('building state is not a JSON object')
                except (EnvironmentError, ValueError) as error:
                    self.notify.warning('Not backing up invalid building state %s: %s' %
                                        (fileName, error))
                else:
                    self._atomicWrite(backup, previous)
            self._atomicWrite(fileName, contents)
        except EnvironmentError as error:
            self.notify.warning('Could not save building state %s: %s' %
                                (self.getFileName(), error))

    def loadFrom(self, file):
        blocks = {}
        buildingData = json.load(file)
        if not isinstance(buildingData, dict):
            raise ValueError('building state is not a JSON object')
        for block in buildingData:
            blocks[int(block)] = buildingData[block]

        return blocks

    def load(self):
        fileName = self.getFileName()
        invalid = []
        for candidate in (fileName, fileName + self.backupExtension):
            if not os.path.exists(candidate):
                continue
            try:
                with open(candidate, 'r') as file:
                    blocks = self.loadFrom(file)
            except (EnvironmentError, ValueError, TypeError) as error:
                invalid.append('%s: %s' % (candidate, error))
                continue
            if candidate != fileName:
                self.notify.warning('Recovered building state from %s; left %s untouched' %
                                    (candidate, fileName))
            return blocks
        if invalid:
            raise ValueError('No valid building state for %s (%s)' %
                             (fileName, '; '.join(invalid)))
        return {}
