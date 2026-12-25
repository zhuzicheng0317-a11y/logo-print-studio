import base64, io, unittest
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from flat_assessment import assess_flat

def encode(im):
    b=io.BytesIO(); im.save(b,format="PNG")
    return {"image":"data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()}

class FlatAssessment(unittest.TestCase):
    def test_flat_fixture(self):
        for p in Path("tests/fixtures").glob("*.png"):
            with self.subTest(p=p):
                r=assess_flat(encode(Image.open(p)))
                self.assertEqual(r["classification"],"flat",r)
                self.assertFalse(r["uses_paid_api"])

    def test_black_white_and_three_colours(self):
        im=Image.new("RGB",(400,350),"white")
        d=ImageDraw.Draw(im);d.rounded_rectangle((60,50,340,300),20,fill="black")
        d.ellipse((110,100,290,240),fill="white")
        self.assertEqual(assess_flat(encode(im))["classification"],"flat")
        d.ellipse((150,120,250,220),fill="red")
        d.rectangle((90,70,110,110),fill="blue")
        self.assertEqual(assess_flat(encode(im))["classification"],"flat")

    def test_gradients_and_texture(self):
        y,x=np.indices((320,320)); mask=(x-160)**2+(y-160)**2<110**2
        a=np.full((320,320,3),255,np.uint8)
        for arr in [(20+x*.65,40+y*.3,90+x*.27),
                    (110+100*np.sin(x/18),110+100*np.sin(x/18),110+100*np.sin(x/18))]:
            for i,v in enumerate(arr): a[:,:,i][mask]=np.clip(v[mask],0,255).astype(np.uint8)
            self.assertNotEqual(assess_flat(encode(Image.fromarray(a)))["classification"],"flat")
        rng=np.random.default_rng(23);a[mask]=rng.integers(0,256,(int(mask.sum()),3),dtype=np.uint8)
        self.assertNotEqual(assess_flat(encode(Image.fromarray(a)))["classification"],"flat")

    def test_blank_and_low_resolution(self):
        for im in [Image.new("RGB",(200,200),"white"), Image.new("RGB",(12,12),"black")]:
            self.assertEqual(assess_flat(encode(im))["classification"],"uncertain")
    def test_reject_client_verdict(self):
        with self.assertRaises(ValueError):
            assess_flat({"image":"fake","classification":"flat"})
