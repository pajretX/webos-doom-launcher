# Engine Sources, Patches & Build Scripts

This directory contains the exact upstream commit references, patches, and build scripts used to compile the native binaries bundled in **webOS Doom** (`io.github.pajretx.doomlauncher`).

## 1. Crispy Doom (GPLv2)
- **Upstream:** https://github.com/fabiangreffrath/crispy-doom.git
- **Base commit:** `fdeabe4c23a833534b70aa84a22f1685aae7125d`
- **Patch:** `../patches/crispy-doom-webos.patch`
- **Wrapper:** `wrappers/crispy-main`
- **Build script:** `build-crispy-mixer.sh` (cross-compiled with webOS ARM Buildroot SDK + `SDL2_mixer` 2.6.3)
- **License text:** `../licenses/COPYING.GPLv2`

```bash
git clone https://github.com/fabiangreffrath/crispy-doom.git
cd crispy-doom
git checkout fdeabe4c23a833534b70aa84a22f1685aae7125d
git apply ../patches/crispy-doom-webos.patch
# Configure & build using webOS ARM Buildroot toolchain (see build-crispy-mixer.sh)
```

## 2. LZDoom (GPLv3)
- **Upstream:** https://github.com/drfrag666/gzdoom.git (LZDoom branch)
- **Base commit:** `d34e0106a476d02c72db23c1dd4e4b6edbe8db2e`
- **Patch:** `../patches/lzdoom-webos.patch`
- **Wrapper:** `wrappers/lzdoom-main`
- **Toolchain file:** `toolchain-webos.cmake`
- **License text:** `../licenses/COPYING.GPLv3`

```bash
git clone https://github.com/drfrag666/gzdoom.git lzdoom
cd lzdoom
git checkout d34e0106a476d02c72db23c1dd4e4b6edbe8db2e
git apply ../patches/lzdoom-webos.patch
cmake -B build -DCMAKE_TOOLCHAIN_FILE=../toolchain-webos.cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build -j$(nproc)
```

## 3. pad-reader (MIT)
- **Source:** `pad-reader/pad-reader.c`
- **Build command:**
```bash
arm-webos-linux-gnueabi-gcc -O2 -Wall -o pad-reader pad-reader/pad-reader.c
```

## 4. Packaging
The IPK package is built with official `ares-package` (see `build-all-in-one-ipk.sh`).
