import io
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from PIL import Image,ImageDraw
from build import LEVEL,SIGNS,lines
from plates import artwork,model
from uk_signs import convert,DIAGRAMS,ART

class SignTest(unittest.TestCase):
    def test_street_plate_geometry(self):
        img=artwork("The Hawthorns")
        tree=ET.fromstring(model("test_street",img.width/img.height))
        self.assertEqual(tree.find(".//{*}up_axis").text,"Z_UP")
        self.assertEqual(len(tree.findall(".//{*}triangles")),2)

    def test_conversion_package(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            face=Image.new("RGB",(40,40),"white")
            ImageDraw.Draw(face).polygon([(20,2),(38,35),(2,35)],fill="red")
            buf=io.BytesIO()
            face.save(buf,"JPEG")
            with ZipFile(root/"fixture-jpg.zip","w") as images:
                for diagram in set(DIAGRAMS.values()):
                    if not diagram.startswith("chevron"):images.writestr(diagram+".jpg",buf.getvalue())
            with ZipFile(root/"in.zip","w") as src:
                src.writestr(LEVEL+"info.json","{}")
                src.writestr(SIGNS,"\n".join(json.dumps({"shapeName":"/test/italy_traf_sign_"+kind+".dae"}) for kind in ["stop","give_way","priorityroad","speed_60"]))
            out=root/"out.zip"
            convert(root/"in.zip",out,root)
            with ZipFile(out) as z:
                self.assertIsNone(z.testzip())
                signs=lines(z.read(SIGNS))
                self.assertEqual(len(signs),2)
                for row in signs:
                    self.assertIn(row["shapeName"][1:],z.namelist())
                    ET.fromstring(z.read(row["shapeName"][1:]))
                with Image.open(io.BytesIO(z.read(ART+"bsg_traffic_602.png"))) as pic:
                    self.assertEqual(pic.getchannel("A").getextrema(),(0,255))

