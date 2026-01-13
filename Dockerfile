FROM ubuntu:18.04 AS markus_builder
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && \
    apt-get install -y git ca-certificates autogen autoconf libtool build-essential
RUN git clone --depth 1 https://github.com/SamAinsworth/MarkUs-sp2020 $HOME/markus
WORKDIR /root/markus/bdwgc-markus
RUN ./autogen.sh
RUN ./configure --prefix=$HOME/markus-allocator --enable-redirect-malloc --enable-threads=posix --disable-gc-assertions --enable-thread-local-alloc --enable-parallel-mark --disable-munmap --enable-cplusplus --enable-large-config --disable-gc-debug
RUN make install
    
FROM fedora:40
WORKDIR /root
ADD https://raw.githubusercontent.com/attractivechaos/klib/refs/heads/master/khash.h /usr/include/khash.h
RUN --mount=type=cache,target=/var/cache/libdnf5 dnf update -y
RUN --mount=type=cache,target=/var/cache/libdnf5 dnf group install -y development-tools
RUN --mount=type=cache,target=/var/cache/libdnf5 dnf install -y \
        git \
        gmp \
        gmp-devel \
        apr \
        apr-util \
        apr-devel \
        libtool \
        hyperfine \
        pcre-devel \
        pcre \
        pcre2-devel \
        clang \
        libhwasan \
        libhwasan-static \
        ninja-build \
        cmake \
        ccache \
        python3-setuptools \
        valgrind \
        heaptrack \
        hostname \
        m4 \
        autoconf \
        autogen \
        libasan \
        libasan-static \
        gcc-aarch64-linux-gnu \
        glibc-devel
RUN git clone --branch CheckedC-Clang-12.0.2 --depth 1  https://github.com/checkedc/checkedc-clang.git $HOME/check-c/src
RUN git clone --branch v1.0 --depth 1  https://github.com/microsoft/checkedc $HOME/check-c/src/llvm/projects/checkedc-wrapper/checkedc
RUN git clone --depth 1 https://github.com/red-avalanche/ffmalloc-16k $HOME/ffmalloc-16k
RUN curl https://sh.rustup.rs -sSf | sh -s -- -y && \
    . "$HOME/.cargo/env" && \
    rustup default 1.88.0
ADD https://go.dev/dl/go1.24.1.linux-arm64.tar.gz /root/go.tar.gz
RUN tar -C /usr/local -xzf /root/go.tar.gz
ENV PATH="$PATH:~/.cargo/bin:/usr/local/go/bin"
WORKDIR /root/check-c/src
COPY checked-c.patch checked-c.patch
RUN git apply $HOME/check-c/src/checked-c.patch
WORKDIR /root/check-c/build
RUN --mount=type=cache,target=/root/.ccache \
    cmake \
        -G Ninja \
        -DLLVM_ENABLE_PROJECTS=clang \
        -DCMAKE_INSTALL_PREFIX=$HOME/check-c/install \
        -DCMAKE_BUILD_TYPE=Release \
        -DLLVM_ENABLE_ASSERTIONS=ON \
        -DLLVM_CCACHE_BUILD=ON \
        -DLLVM_TARGETS_TO_BUILD=host \
        $HOME/check-c/src/llvm
RUN --mount=type=cache,target=/root/.ccache ninja
WORKDIR /root/check-c/build-rt
RUN --mount=type=cache,target=/root/.ccache \
    cmake \
	-G Ninja \
        -DLLVM_CONFIG_PATH=$HOME/check-c/build/bin/llvm-config \
        ../src/compiler-rt/ && \
    ln -s /root/check-c/build-rt/lib /root/check-c/build/lib/clang/12.0.0/lib
RUN --mount=type=cache,target=/root/.ccache ninja
WORKDIR /root/ffmalloc-16k
RUN make && \
    mkdir /usr/local/lib/ffmalloc && \
    cp libffmalloc*.so /usr/local/lib/ffmalloc
COPY --from=markus_builder /root/markus-allocator /usr/local/lib/markus-allocator
WORKDIR /root
