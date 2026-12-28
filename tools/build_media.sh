#!/usr/bin/env bash
set -eo pipefail
target=$1
arch=$2
base="$PWD"
jobs=${JOBS:-5}
prefix="$base/prefix"
mkdir -p "$prefix/lib/pkgconfig"
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
export CFLAGS="-O2 -fPIC -std=gnu11"
export CC=cc CXX=c++ AR=ar RANLIB=ranlib
host=()
ff=()
x264=()
cflags=()
ldflags=()
cxxlibs="-lstdc++ -lm"
case "$target" in
linux)
  unset PKG_CONFIG_LIBDIR
  export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
  ff+=(--enable-libxcb --enable-libxcb-shm --enable-libxcb-xfixes --enable-libxcb-shape --disable-ffplay)
  ;;
windows)
  triple=x86_64-w64-mingw32
  cxxlibs="-l:libc++.a -l:libunwind.a"
  host=(--host="$triple")
  export CC=$triple-gcc CXX=$triple-g++ AR=$triple-ar RANLIB=$triple-ranlib
  export CFLAGS="-O2 -std=gnu11 -Wno-error=implicit-function-declaration"
  ff+=(--enable-cross-compile --target-os=mingw32 --arch=x86_64 --cross-prefix=$triple- --pkg-config=pkg-config --enable-sdl2)
  cp -R SDL2-*/$triple/include "$prefix/"
  cp SDL2-*/$triple/lib/libSDL2*.a "$prefix/lib/"
  sed "s|^prefix=.*|prefix=$prefix|" SDL2-*/$triple/lib/pkgconfig/sdl2.pc > "$prefix/lib/pkgconfig/sdl2.pc"
  (cd zlib-1.3.1 && ./configure --static --prefix="$prefix" && make -j"$jobs" && make install)
  ;;
macos)
  cpu=x86_64
  if [[ $arch == arm64 ]]; then cpu=arm64; fi
  host=(--host="${cpu/arm64/aarch64}-apple-darwin")
  cflags=(-arch "$cpu" -mmacosx-version-min=14.0)
  ldflags=("${cflags[@]}" -Wl,-headerpad_max_install_names)
  export CFLAGS="$CFLAGS ${cflags[*]} -Wno-error=implicit-function-declaration -Wno-error=incompatible-function-pointer-types"
  export LDFLAGS="${ldflags[*]}"
  ff+=(--cc=clang --target-os=darwin --arch="${cpu/arm64/aarch64}" --disable-ffplay --enable-avfoundation --enable-appkit)
  if [[ $cpu != "$(uname -m)" ]]; then ff+=(--enable-cross-compile); fi
  cxxlibs=-lc++
  ;;
esac
if [[ $arch == x64 ]] && ! command -v nasm >/dev/null; then
  x264+=(--disable-asm)
  ff+=(--disable-x86asm)
fi
(cd x264-*/ && ./configure --prefix="$prefix" "${host[@]}" --disable-cli --enable-static --enable-pic "${x264[@]}" --disable-opencl && make -j"$jobs" && make install)
(cd lame-3.100 && ./configure --prefix="$prefix" "${host[@]}" --disable-shared --enable-static --disable-frontend --disable-decoder --disable-gtktest --with-pic && make -j"$jobs" && make install)
(cd freetype-2.13.3 && ./configure --prefix="$prefix" "${host[@]}" --disable-shared --enable-static --with-pic --without-zlib --without-bzip2 --without-png --without-harfbuzz --without-brotli && make -j"$jobs" && make install)
unset CFLAGS
"$CXX" -O1 -fPIC -std=c++17 "${cflags[@]}" -DHAVE_FREETYPE -I"$prefix/include/freetype2" -c harfbuzz-*/src/harfbuzz.cc -o hb.o
"$AR" rcs "$prefix/lib/libharfbuzz.a" hb.o
printf 'Name: harfbuzz\nDescription: HarfBuzz\nVersion: 10.2.0\nCflags: -I%s/src\nLibs: -L%s/lib -lharfbuzz -lfreetype %s\n' "$base"/harfbuzz-* "$prefix" "$cxxlibs" > "$prefix/lib/pkgconfig/harfbuzz.pc"
cd ffmpeg-6.1.7
./configure --prefix="$base/output" --disable-doc --disable-debug --disable-autodetect --disable-network --disable-static --enable-shared --enable-gpl --enable-libx264 --enable-libfreetype --enable-libharfbuzz --enable-libmp3lame --enable-zlib --extra-cflags="-I$prefix/include ${cflags[*]}" --extra-ldflags="-L$prefix/lib ${ldflags[*]}" "${ff[@]}"
make -j"$jobs"
make install

