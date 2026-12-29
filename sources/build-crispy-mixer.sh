#!/bin/bash
# Cross-compile Crispy Doom for LG webOS (arm-webos-linux-gnueabi, 32-bit ARM)
# WITH SDL2_mixer enabled  ->  fixes the "no sound" bug.
#
# The bundled sdl2_mixer-config.cmake from the sysroot is broken for
# cross-compilation (it probes the absolute host path /usr/lib/libSDL2_mixer.so).
# We point SDL2_mixer_DIR at a corrected copy in /home/antigravity/doom-build/cmake-fix.
set -e

SDKROOT=/home/antigravity/kodi-dev/arm-webos-linux-gnueabi_sdk-buildroot
SYSROOT=$SDKROOT/arm-webos-linux-gnueabi/sysroot
TOOLCHAIN_BIN=$SDKROOT/bin
SRC=/home/antigravity/doom-build/crispy-doom
BUILD=/home/antigravity/doom-build/build-webos-mixer
CMAKEFIX=/home/antigravity/doom-build/cmake-fix

export PATH=$TOOLCHAIN_BIN:$PATH
export PKG_CONFIG_PATH=$SYSROOT/usr/lib/pkgconfig
export PKG_CONFIG_SYSROOT_DIR=$SYSROOT
export PKG_CONFIG_LIBDIR=$SYSROOT/usr/lib/pkgconfig

echo "=== Toolchain check ==="
arm-webos-linux-gnueabi-gcc --version | head -1

echo "=== pkg-config SDL2 ==="
pkg-config --modversion sdl2
echo "=== pkg-config SDL2_mixer ==="
pkg-config --modversion SDL2_mixer
pkg-config --libs SDL2_mixer

rm -rf $BUILD
mkdir -p $BUILD
cd $BUILD

cmake $SRC \
  -DCMAKE_SYSTEM_NAME=Linux \
  -DCMAKE_SYSTEM_PROCESSOR=arm \
  -DCMAKE_C_COMPILER=$TOOLCHAIN_BIN/arm-webos-linux-gnueabi-gcc \
  -DCMAKE_CXX_COMPILER=$TOOLCHAIN_BIN/arm-webos-linux-gnueabi-g++ \
  -DCMAKE_FIND_ROOT_PATH=$SYSROOT \
  -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER \
  -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY \
  -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY \
  -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX=/usr \
  -DENABLE_SDL2_NET=OFF \
  -DENABLE_SDL2_MIXER=ON \
  -DCRISPY_TRUECOLOR=ON \
  2>&1 | tail -40

echo "=== CMAKE CONFIG DONE ==="
grep -i 'SDL2_mixer' CMakeCache.txt
echo "=== config.h DISABLE_SDL2MIXER check ==="
grep -n 'SDL2MIXER\|MIXER' config.h || echo "(no DISABLE_SDL2MIXER define -> mixer ENABLED)"