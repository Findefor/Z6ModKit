FROM ubuntu:24.04@sha256:71ce974fca8456629225ce15108a7d8907a5a24da3afc1d45936d043dbf0d8eb
# Build from stdin. Never send the checkout or a master as build context.
RUN apt-get -o Acquire::Retries=2 update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    binutils-arm-none-eabi=2.42-1ubuntu1+23 \
    build-essential=12.10ubuntu1 \
    ca-certificates=20261130ubuntu0.24.04.1 \
    dosfstools=4.2-1.1build1 \
    ffmpeg=7:6.1.1-3ubuntu5 \
    gdb-multiarch=15.1-1ubuntu1~24.04.1 \
    libfdt-dev=1.7.0-2build1 \
    libglib2.0-dev=2.80.0-6ubuntu3.10 \
    libjpeg-turbo8-dev=2.1.5-2ubuntu2 \
    libpixman-1-dev=0.42.2-1build1 \
    meson=1.3.2-1ubuntu1 \
    mtools=4.0.43-1build1 \
    ninja-build=1.11.1-2 \
    patch=2.7.6-7ubuntu0.24.04.2 \
    pkg-config=1.8.1-2build1 \
    python3=3.12.3-0ubuntu2.1 \
    python3-numpy=1:1.26.4+ds-6ubuntu1 \
    python3-venv=3.12.3-0ubuntu2.1 \
    xz-utils=5.6.1+really5.4.5-1ubuntu0.4 \
    zlib1g-dev=1:1.3.dfsg-3.1ubuntu2.3
