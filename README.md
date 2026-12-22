# きつねUSBToolBox

Linux（Ubuntu / きつねOS）用 USBポートマッピング補助ツールです。
引数なしでGUI、CLIでも使えます。Python標準ライブラリのみ。

## できること

- `/sys/bus/usb` と `lsusb` からUSBデバイス／コントローラ一覧を表示
- ポート種別（USB2 / USB3 / Type-C / 内蔵）を指定して `USBPorts.kext` を生成
- macOSの15ポート上限を超えたら警告（`--force` で強行可）
- SMBIOSモデル名を指定してパーソナリティを生成

## できないこと・注意

- ポートの自動発見（挿し替え検出）はしません。ポート名（HS01等）は
  自分のマザーボードに合わせて指定してください
- 生成したkextが実機で正しく効くかは未検証です

## 使い方

```bash
python3 kitsune_usbtoolbox.py            # GUI
python3 kitsune_usbtoolbox.py list
python3 kitsune_usbtoolbox.py generate --model MacPro6,1 \
  --ports HS01:2,HS02:3,SS01:3,HS03:internal --out ~/usbports-out
```

ポート種別: `2`=USB2, `3`=USB3, `c`=Type-C, `internal`=内蔵

## クレジット

オリジナル実装です。

- USBToolBox: https://github.com/USBToolBox/tool

## ライセンス

MIT（LICENSE参照）
