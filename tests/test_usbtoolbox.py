import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import kitsune_usbtoolbox as app


class TestParsePorts(unittest.TestCase):
    def test_parse(self):
        ports = app.parse_ports("HS01:2,HS02:3,SS01:3,HS03:internal,HS04:c")
        self.assertEqual(ports[0], ("HS01", 0))
        self.assertEqual(ports[1], ("HS02", 3))
        self.assertEqual(ports[3], ("HS03", 255))
        self.assertEqual(ports[4], ("HS04", 9))

    def test_bad_spec(self):
        with self.assertRaises(ValueError):
            app.parse_ports("HS01")
        with self.assertRaises(ValueError):
            app.parse_ports("XX:2")
        with self.assertRaises(ValueError):
            app.parse_ports("HS01:2,HS01:3")


class TestGenerate(unittest.TestCase):
    def test_generate_kext(self):
        with tempfile.TemporaryDirectory() as td:
            ports = app.parse_ports("HS01:2,SS01:3")
            kext = app.generate_usbports("MacPro6,1", ports, td)
            info = plistlib.load(open(kext / "Contents/Info.plist", "rb"))
            pers = info["IOKitPersonalities"]["MacPro6,1-XHC"]
            self.assertEqual(pers["model"], "MacPro6,1")
            merge = pers["IOProviderMergeProperties"]
            self.assertIn("HS01", merge["ports"])
            self.assertEqual(merge["ports"]["SS01"]["UsbConnector"], 3)

    def test_port_limit(self):
        spec = ",".join(f"HS{i:02d}:2" for i in range(1, 17))
        ports = app.parse_ports(spec)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                app.generate_usbports("MacPro6,1", ports, td)
            kext = app.generate_usbports("MacPro6,1", ports, td, force=True)
            self.assertTrue(kext.is_dir())


class TestList(unittest.TestCase):
    def test_list_sys_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            dev = Path(td) / "usb1"
            dev.mkdir()
            (dev / "idVendor").write_text("1d6b")
            (dev / "idProduct").write_text("0002")
            (dev / "product").write_text("xHCI Host Controller")
            devices = app.list_usb(sys_root=td)
            self.assertEqual(len(devices), 1)
            self.assertTrue(devices[0]["is_root_hub"])

    def test_list_lsusb_fallback(self):
        out = "Bus 001 Device 002: ID 046d:c52b Logitech Receiver\n"
        devices = app.list_usb(sys_root="/nonexistent", lsusb_output=out)
        self.assertEqual(devices[0]["idVendor"], "046d")


if __name__ == "__main__":
    unittest.main()
