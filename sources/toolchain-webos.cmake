set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR arm)

set(SDK_ROOT "/home/antigravity/kodi-dev/arm-webos-linux-gnueabi_sdk-buildroot")
set(SYSROOT "${SDK_ROOT}/arm-webos-linux-gnueabi/sysroot")

set(CMAKE_SYSROOT ${SYSROOT})
set(CMAKE_C_COMPILER "${SDK_ROOT}/bin/arm-webos-linux-gnueabi-gcc")
set(CMAKE_CXX_COMPILER "${SDK_ROOT}/bin/arm-webos-linux-gnueabi-g++")
set(CMAKE_STRIP "${SDK_ROOT}/bin/arm-webos-linux-gnueabi-strip")

set(CMAKE_FIND_ROOT_PATH ${SYSROOT} ${SDK_ROOT})
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)

# webOS architecture flags
set(ARCH_FLAGS "-march=armv7-a -mfloat-abi=softfp -mfpu=neon -D_FILE_OFFSET_BITS=64 -D_LARGEFILE64_SOURCE")
set(CMAKE_C_FLAGS "${ARCH_FLAGS}" CACHE STRING "" FORCE)
set(CMAKE_CXX_FLAGS "${ARCH_FLAGS}" CACHE STRING "" FORCE)

set(OPENGL_INCLUDE_DIR "${SYSROOT}/usr/include")
set(OPENGL_opengl_LIBRARY "${SYSROOT}/usr/lib/libGLESv2.so")
set(OPENGL_gl_LIBRARY "${SYSROOT}/usr/lib/libGLESv2.so")
