import json
from pathlib import Path
import struct
import tempfile
import unittest
from zipfile import ZipFile
from build import LEVEL
from open_edition import build, OUT, META

class OpenEditionTest(unittest.TestCase):
    def test_clean_build_from_small_feature_set(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);n=2048
            report={"terrain":{"bounds":{"west":0,"east":1,"south":0,"north":1}},
                    "mapData":{"features":[{"id":"1","type":"road","tags":{"name":"Example Road","highway":"residential","contact:phone":"private"},"geometry":[{"lat":.49,"lng":.49},{"lat":.51,"lng":.51}]}]}}
            with ZipFile(root/"in.zip","w") as src:
                src.writestr(LEVEL+"mapng_source/export_report.json",json.dumps(report))
                src.writestr(LEVEL+"art/terrains/terrain.ter",struct.pack("<BI",9,n)+bytes(3*n*n)+bytes(4))
                src.writestr(LEVEL+"main/MissionGroup/level_objects/items.level.json",'{"class":"TerrainBlock","position":[0,0,-1.165],"maxHeight":234}\n')
                src.writestr(LEVEL+"art/forest/managedItemData.json","{}")
                src.writestr(LEVEL+"info.json",'{"roadRules":{"rightHandDrive":true}}')
                src.writestr(LEVEL+"private-photo.jpg","excluded")
            build(root/"in.zip",root/"out.zip")
            with ZipFile(root/"out.zip") as z:
                self.assertIsNone(z.testzip())
                self.assertIn(META+"MAPNG-LICENSE.txt",z.namelist())
                self.assertTrue(json.loads(z.read(OUT+"info.json"))["roadRules"]["rightHandDrive"])
                self.assertFalse(any("private-photo" in n or "export_report" in n for n in z.namelist()))
                record=json.loads(z.read(OUT+"data/mapped-features.json"))["features"][0]
                self.assertEqual(record["tags"],{"name":"Example Road","highway":"residential"})
