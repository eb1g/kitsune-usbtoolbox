#!/usr/bin/env python3
"""きつねUSBToolBox v0.1 — Linux用 USBポートマッピング補助ツール。

オリジナル実装。/sys/bus/usb と lsusb からポート情報を読み、
USBPorts.kext (Info.plist) を生成する。
"""
import argparse
import json
import plistlib
import re
import subprocess
import sys
from pathlib import Path

VERSION = "0.1.0"
PORT_LIMIT = 15
# UsbConnector値: 0=USB2, 3=USB3 Type-A, 9=Type-C(向きあり), 10=Type-C(向きなし), 255=内蔵
CONNECTOR_TYPES = {
    "2": 0, "usb2": 0,
    "3": 3, "usb3": 3,
    "c": 9, "type-c": 9, "typec": 9,
    "c-flip": 10,
    "internal": 255, "in": 255,
}
CONNECTOR_LABEL = {0: "USB2", 3: "USB3", 9: "Type-C", 10: "Type-C(反転可)", 255: "内蔵"}


def list_usb(sys_root="/sys/bus/usb/devices", lsusb_output=None):
    """USBデバイス/コントローラ一覧を返す。"""
    devices = []
    root = Path(sys_root)
    if root.is_dir():
        for entry in sorted(root.iterdir()):
            name = entry.name
            if ":" in name:  # interface は除外
                continue
            def read(attr):
                try:
                    return (entry / attr).read_text().strip()
                except OSError:
                    return ""
            devices.append({
                "name": name,
                "idVendor": read("idVendor"),
                "idProduct": read("idProduct"),
                "product": read("product"),
                "manufacturer": read("manufacturer"),
                "speed": read("speed"),
                "maxchild": read("maxchild"),
                "is_root_hub": name.startswith("usb"),
            })
    if not devices:
        if lsusb_output is None:
            try:
                lsusb_output = subprocess.run(["lsusb"], capture_output=True,
                                              text=True, timeout=10).stdout
            except (OSError, subprocess.SubprocessError):
                lsusb_output = ""
        for line in lsusb_output.splitlines():
            m = re.match(r"Bus (\d+) Device (\d+): ID ([0-9a-f:]+) ?(.*)", line)
            if m:
                devices.append({"name": f"bus{m.group(1)}-dev{m.group(2)}",
                                "idVendor": m.group(3).split(":")[0],
                                "idProduct": m.group(3).split(":")[-1],
                                "product": m.group(4).strip(),
                                "manufacturer": "", "speed": "",
                                "maxchild": "", "is_root_hub": False})
    return devices


def parse_ports(spec):
    """'HS01:2,HS02:3,SS01:3,HS03:internal' -> [(name, connector_int), ...]"""
    ports = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"ポート指定が不正です: {part}（例 HS01:2）")
        name, kind = part.split(":", 1)
        name = name.strip().upper()
        kind = kind.strip().lower()
        if not re.fullmatch(r"[A-Z]{2}\d{2}", name):
            raise ValueError(f"ポート名が不正です: {name}（例 HS01 / SS01）")
        if kind not in CONNECTOR_TYPES:
            raise ValueError(f"未知のポート種別: {kind}（2/3/c/internal）")
        ports.append((name, CONNECTOR_TYPES[kind]))
    if not ports:
        raise ValueError("ポートが1つも指定されていません")
    names = [p[0] for p in ports]
    if len(set(names)) != len(names):
        raise ValueError("ポート名が重複しています")
    return ports


def port_number(name):
    """HS01->1, SS01->16 のような慣習的なポート番号(bytes)。"""
    num = int(name[2:])
    if name.startswith("SS"):
        num += 15
    return num.to_bytes(4, "little")


def generate_usbports(model, ports, out_dir, force=False):
    """USBPorts.kext を生成する。15ポート上限を超えたら警告/エラー。"""
    if len(ports) > PORT_LIMIT and not force:
        raise ValueError(
            f"ポート数が{len(ports)}個で上限{PORT_LIMIT}個を超えています。"
            "macOSでは15個までしか有効になりません。--force で強行できます")
    ports_dict = {}
    for name, connector in ports:
        ports_dict[name] = {
            "UsbConnector": connector,
            "name": name,
            "port": port_number(name),
        }
    max_port = max(int.from_bytes(p["port"], "little") for p in ports_dict.values())
    info = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleIdentifier": "com.kitsune.USBPorts",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "USBPorts",
        "CFBundlePackageType": "KEXT",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "IOKitPersonalities": {
            f"{model}-XHC": {
                "CFBundleIdentifier": "com.apple.driver.AppleUSBMergeNub",
                "IOClass": "AppleUSBMergeNub",
                "IONameMatch": "XHC",
                "IOProviderClass": "AppleUSBXHCIPCI",
                "model": model,
                "IOProviderMergeProperties": {
                    "port-count": max_port.to_bytes(4, "little"),
                    "ports": ports_dict,
                },
            },
        },
        "OSBundleRequired": "Root",
    }
    kext = Path(out_dir) / "USBPorts.kext"
    contents = kext / "Contents"
    contents.mkdir(parents=True, exist_ok=True)
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(info, f, sort_keys=False)
    return kext


def run_gui():
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title("きつねUSBToolBox")
    root.geometry("720x560")
    box = tk.Text(root, height=16)
    box.pack(fill="both", expand=True, padx=8, pady=8)

    def log(msg):
        box.insert("end", str(msg) + "\n")
        box.see("end")

    tk.Label(root, text="SMBIOSモデル（例 MacPro6,1）").pack()
    model_var = tk.StringVar(value="MacPro6,1")
    tk.Entry(root, textvariable=model_var, font=("", 14)).pack(fill="x", padx=8)
    tk.Label(root, text="ポート指定（例 HS01:2,HS02:3,SS01:3,HS03:internal）").pack()
    ports_var = tk.StringVar(value="HS01:2,HS02:2,SS01:3,SS02:3")
    tk.Entry(root, textvariable=ports_var, font=("", 14)).pack(fill="x", padx=8)

    def on_list():
        for d in list_usb():
            log(f"{d['name']} {d['idVendor']}:{d['idProduct']} {d['product']}")

    def on_generate():
        try:
            ports = parse_ports(ports_var.get())
            if len(ports) > PORT_LIMIT:
                messagebox.showwarning("警告", f"{len(ports)}ポートは上限15を超えています")
            out = Path.home() / "kitsune-usbports-out"
            kext = generate_usbports(model_var.get(), ports, out, force=True)
            log(f"生成しました: {kext}")
            messagebox.showinfo("完成", str(kext))
        except Exception as e:
            messagebox.showerror("エラー", str(e))

    tk.Button(root, text="USB一覧を表示", font=("", 14), command=on_list).pack(
        fill="x", padx=8, pady=4)
    tk.Button(root, text="USBPorts.kextを生成", font=("", 16),
              command=on_generate).pack(fill="x", padx=8, pady=4)
    root.mainloop()


def main(argv=None):
    p = argparse.ArgumentParser(description="きつねUSBToolBox — USBマッピング補助")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("list", help="USBデバイス一覧")
    g = sub.add_parser("generate", help="USBPorts.kextを生成")
    g.add_argument("--model", required=True)
    g.add_argument("--ports", required=True,
                   help="例 HS01:2,HS02:3,SS01:3,HS03:internal")
    g.add_argument("--out", required=True)
    g.add_argument("--force", action="store_true", help="15ポート上限を超えても作る")
    args = p.parse_args(argv)
    if args.cmd == "list":
        print(json.dumps(list_usb(), ensure_ascii=False, indent=2))
    elif args.cmd == "generate":
        ports = parse_ports(args.ports)
        kext = generate_usbports(args.model, ports, args.out, force=args.force)
        print(f"生成しました: {kext}（{len(ports)}ポート）")
    else:
        run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
