#!/bin/bash
# 只重做 DMG（App 已建好、簽章、公證過）：bash tools/mac_dmg.sh（要在終端機視窗執行，才能簽章）
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
VER=$($PY -c "import pc; print(pc.APP_VERSION)")
NAME="資料助秘長期照顧服務員技術士考試動漫CAI"
APPID="ZMSSkillCAI"
FINAL="dist-mac/$NAME.app"
IDENT=$(security find-identity -v -p codesigning | grep -o '"Developer ID Application: [^"]*"' | head -1 | tr -d '"' || true)
NOTARY="${NOTARY_PROFILE:-zms-notary}"
notarize() {
  xcrun notarytool submit "$1" --keychain-profile "$NOTARY" --wait --timeout 90m | tee build-mac/notary.txt
  grep -q "status: Accepted" build-mac/notary.txt || { echo "公證失敗"; exit 1; }
}
CAN_NOTARIZE=""
if [ -n "$IDENT" ] && xcrun notarytool history --keychain-profile "$NOTARY" >/dev/null 2>&1; then CAN_NOTARIZE=1; fi
echo "== DMG"
STAGE=build-mac/dmg; rm -rf "$STAGE"; mkdir -p "$STAGE"
ditto "$FINAL" "$STAGE/$NAME.app"
ln -s /Applications "$STAGE/應用程式"
SIZE_MB=$(( $(du -sm "$STAGE" | cut -f1) + 80 ))
DMG="dist-mac/$APPID-$VER-mac.dmg"
rm -f "$DMG"
for i in 1 2 3; do
  # 大檔（影片 500 MB）直接 UDZO 常出現「資源忙碌中」：先建可寫入映像再轉壓縮
  rm -f build-mac/rw.dmg
  hdiutil create -volname "$NAME $VER" -srcfolder "$STAGE" -ov -format UDRW -size ${SIZE_MB}m build-mac/rw.dmg &&
    hdiutil convert build-mac/rw.dmg -format UDZO -ov -o "$DMG" && rm -f build-mac/rw.dmg && break
  echo "hdiutil 重試 $i"; sleep 5
done
if [ -n "$IDENT" ]; then codesign --force --timestamp -s "$IDENT" "$DMG"; fi
if [ -n "$CAN_NOTARIZE" ]; then
  echo "== 公證 DMG"
  notarize "$DMG"
  xcrun stapler staple "$DMG"
  spctl -a -vv -t install "$DMG" 2>&1 | head -3
  spctl -a -vv "$FINAL" 2>&1 | head -3
fi
shasum -a 256 "$DMG"
du -h "$DMG"
echo "BUILD_DONE"
