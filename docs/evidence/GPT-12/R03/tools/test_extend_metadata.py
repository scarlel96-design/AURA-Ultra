import unittest
import xml.etree.ElementTree as ET
from extend_metadata import GAPS,tag,extend_xml,xml_index,check_receipts
class ExtendTests(unittest.TestCase):
    def setUp(self):
        root=ET.Element(tag("verification-metadata"))
        config=ET.SubElement(root,tag("configuration"))
        ET.SubElement(config,tag("verify-metadata")).text="true"
        ET.SubElement(config,tag("verify-signatures")).text="false"
        components=ET.SubElement(root,tag("components"))
        c=ET.SubElement(components,tag("component"),group="g",name="a",version="1")
        a=ET.SubElement(c,tag("artifact"),name="a.jar")
        ET.SubElement(a,tag("sha256"),value="a"*64)
        self.original={("g:a:1","a.jar"):"a"*64}
        self.raw=ET.tostring(root)
    def test_exact_six(self):
        result=extend_xml(self.raw,self.original,GAPS)
        self.assertEqual(xml_index(ET.fromstring(result)),self.original|GAPS)
    def test_delta_reject(self):
        for d in ({},GAPS|{("g:b:1","b.jar"):"b"*64},GAPS|{next(iter(GAPS)):"c"*64}):
            with self.assertRaises(ValueError):extend_xml(self.raw,self.original,d)
    def test_original_reject(self):
        with self.assertRaises(ValueError):extend_xml(self.raw,{("g:a:1","a.jar"):"b"*64},GAPS)
        with self.assertRaises(ValueError):extend_xml(self.raw.replace(b">true<",b">false<"),self.original,GAPS)
    def test_receipt_reject(self):
        with self.assertRaises(ValueError):check_receipts([])
if __name__=="__main__":unittest.main()
