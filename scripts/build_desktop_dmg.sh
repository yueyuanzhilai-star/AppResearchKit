#!/bin/zsh
set -euo pipefail
export TMPDIR=/tmp

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

APP_NAME="App 拆解库"
DMG_NAME="App拆解库.dmg"
DIST_DIR="$ROOT/dist"
APP_BUNDLE="$DIST_DIR/${APP_NAME}.app"
STAGE_DIR="$DIST_DIR/dmg_stage"
VERSION="2.2.0"

echo "=================================================="
echo "  打包 macOS 桌面应用：${APP_NAME}.app -> ${DMG_NAME}"
echo "=================================================="

rm -rf "$APP_BUNDLE" "$STAGE_DIR" "$DIST_DIR/$DMG_NAME"
mkdir -p "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources/app" "$STAGE_DIR"

# 1. 确保原生 media_helper 最新
if [[ ! -x bin/media_helper || research/media_helper.swift -nt bin/media_helper ]]; then
  mkdir -p bin
  echo "[1/5] 编译 bin/media_helper..."
  swiftc -O -parse-as-library research/media_helper.swift -o bin/media_helper
else
  echo "[1/5] 复用最新 bin/media_helper"
fi

# 2. 编译原生 macOS 桌面壳
echo "[2/5] 编译原生 macOS 桌面壳 (AppResearchDesktop)..."
swiftc -O -framework Cocoa -framework WebKit \
  "$ROOT/desktop/AppResearchDesktop.swift" \
  -o "$APP_BUNDLE/Contents/MacOS/AppResearchDesktop"

# 3. 生成 macOS 应用图标 (.icns)
echo "[3/5] 生成应用图标 AppIcon.icns..."
PY_BIN="$ROOT/.venv/bin/python"
if [[ ! -x "$PY_BIN" ]]; then
  PY_BIN="python3"
fi

"$PY_BIN" - "$APP_BUNDLE/Contents/Resources/AppIcon.icns" << 'EOF'
import sys
from PIL import Image, ImageDraw

out_icns = sys.argv[1]
size = 1024
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# 圆角矩形背景（柔和蓝紫渐变）
pad = 64
rad = 220
mask = Image.new("L", (size, size), 0)
md = ImageDraw.Draw(mask)
md.rounded_rectangle([pad, pad, size - pad, size - pad], radius=rad, fill=255)

grad = Image.new("RGBA", (size, size))
gd = ImageDraw.Draw(grad)
for y in range(size):
    t = y / float(size - 1)
    r = int(28 + (67 - 28) * t)
    g = int(100 + (56 - 100) * t)
    b = int(242 + (202 - 242) * t)
    gd.line([(0, y), (size, y)], fill=(r, g, b, 255))

img.paste(grad, (0, 0), mask)
draw = ImageDraw.Draw(img)

# 微妙玻璃高光边框
draw.rounded_rectangle([pad + 4, pad + 4, size - pad - 4, size - pad - 4], radius=rad - 4, outline=(255, 255, 255, 70), width=8)

# 中央手机拆解图标（极简线框 + 勾选）
px0, py0, px1, py1 = 330, 210, 694, 814
draw.rounded_rectangle([px0, py0, px1, py1], radius=76, fill=(255, 255, 255, 34), outline=(255, 255, 255, 245), width=26)
# 顶部听筒条
draw.rounded_rectangle([442, 278, 582, 304], radius=13, fill=(255, 255, 255, 235))
# 拆解勾选折线
draw.line([(428, 515), (492, 582), (610, 444)], fill=(255, 255, 255, 250), width=36, joint="curve")
# 底部指示条
draw.rounded_rectangle([430, 742, 594, 762], radius=10, fill=(255, 255, 255, 195))

img.save(out_icns, format="ICNS", sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)])
EOF

# 4. 写入 Info.plist 并打包共享前后端代码（不含 data/）
echo "[4/5] 写入 Info.plist 与同步应用资源..."
cat > "$APP_BUNDLE/Contents/Info.plist" << PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleDisplayName</key>
  <string>${APP_NAME}</string>
  <key>CFBundleExecutable</key>
  <string>AppResearchDesktop</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIdentifier</key>
  <string>io.github.appresearch.desktop</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>${APP_NAME}</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>${VERSION}</string>
  <key>CFBundleVersion</key>
  <string>${VERSION}</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSScreenCaptureUsageDescription</key>
  <string>App 拆解库需要录屏权限以采集 Mac 窗口画面用于竞品拆解。</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>App 拆解库需要控制目标应用窗口以进行自动化流程采集。</string>
  <key>NSAppTransportSecurity</key>
  <dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
    <key>NSAllowsArbitraryLoads</key>
    <true/>
  </dict>
</dict>
</plist>
PLIST

cp "$ROOT/appr.py" "$ROOT/requirements.txt" "$APP_BUNDLE/Contents/Resources/app/"
rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude '.DS_Store' "$ROOT/research" "$APP_BUNDLE/Contents/Resources/app/"
rsync -a --exclude '.DS_Store' "$ROOT/web" "$APP_BUNDLE/Contents/Resources/app/"
mkdir -p "$APP_BUNDLE/Contents/Resources/app/bin"
cp "$ROOT/bin/media_helper" "$APP_BUNDLE/Contents/Resources/app/bin/media_helper"
chmod +x "$APP_BUNDLE/Contents/Resources/app/bin/media_helper"

# Ad-hoc 签名
codesign --force --deep --sign - "$APP_BUNDLE" >/dev/null 2>&1 || true

# 5. 生成 DMG 安装包（受限沙箱若拦截 hdiutil 虚拟磁盘服务，则提示在系统终端运行）
echo "[5/5] 生成 DMG 安装包 ($DIST_DIR/$DMG_NAME)..."
cp -R "$APP_BUNDLE" "$STAGE_DIR/"
ln -s /Applications "$STAGE_DIR/Applications"
if hdiutil create -volname "$APP_NAME" -srcfolder "$STAGE_DIR" -ov -format UDZO "$DIST_DIR/$DMG_NAME" >/dev/null 2>&1; then
  rm -rf "$STAGE_DIR"
  echo "✅ 打包完成："
  echo "   App: $APP_BUNDLE"
  echo "   DMG: $DIST_DIR/$DMG_NAME ($(du -h "$DIST_DIR/$DMG_NAME" | awk '{print $1}'))"
else
  rm -rf "$STAGE_DIR" "$DIST_DIR/$DMG_NAME"
  echo "⚠️  当前环境受沙箱限制无法调用 hdiutil 挂载虚拟磁盘，但桌面应用本体已编译完成："
  echo "   App: $APP_BUNDLE"
  echo "   请在系统终端运行 ./scripts/build_desktop_dmg.sh 或双击「打包桌面端DMG.command」生成 .dmg。"
fi
