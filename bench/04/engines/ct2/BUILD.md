# Task 04 Part C candidate 4 — build log

**Whisper large-v3-turbo through CTranslate2 CUDA (faster-whisper), batch-only.**

Box: `gx10-1`, DGX Spark, GB10 (sm_121 / compute capability 12.1), arm64,
Ubuntu 24.04, driver 580.173.02, CUDA 13.0.3 toolkit at `/usr/local/cuda`
(`nvcc` release 13.0, V13.0.88), 20 cores.

Two vLLM servers (Tier A, Tier B) were up for the whole of this work and were
not touched. Two other build agents were competing for CPU, so every wall time
here is a loaded-box wall time, not a best case.

Rules followed: no sudo, never system Python, venv at `/home/ryan/venvs/ct2`
(uv, Python 3.12), source build under `/home/ryan/build/CTranslate2`.

Two-hour build box started **2026-09-05T05:54:43+00:00**.

---

## Step 0 — toolchain and cuDNN survey

```
$ ls /usr/lib/aarch64-linux-gnu | grep -i cudnn
(no output)
$ dpkg -l | grep -i cudnn
(no output)
$ find /usr -name 'cudnn*.h' 2>/dev/null
(no output)
$ find /usr -name 'libcudnn*' 2>/dev/null
(no output)
```

**No system cuDNN of any kind is installed on this box.** Installing the
`cudnn9-cuda-13` apt package would need sudo, which this task forbids, so the
system route stops here. The route that does not need sudo is the PyPI wheel:

```
$ curl -s https://pypi.org/pypi/nvidia-cudnn-cu13/json | python3 -c ...
nvidia-cudnn-cu13 latest: 9.25.1.1
   nvidia_cudnn_cu13-9.25.1.1-py3-none-manylinux_2_27_aarch64.whl 601067473
   nvidia_cudnn_cu13-9.25.1.1-py3-none-manylinux_2_27_x86_64.whl  503870572
   nvidia_cudnn_cu13-9.25.1.1-py3-none-win_amd64.whl              407762053
```

An aarch64 cuDNN 9.25.1.1 for CUDA 13 exists as a pip wheel, headers included,
so `-DWITH_CUDNN=ON` is reachable without sudo by pointing CMake at the wheel's
unpacked `include/` and `lib/`. Recorded here because the task brief expected
cuDNN for CUDA 13 aarch64 might be absent entirely; it is absent from the
system, present on PyPI.

Other toolchain:

```
$ cmake --version    -> cmake version 3.28.3   (/usr/bin/cmake)
$ g++ --version      -> g++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0
$ git                -> /usr/bin/git
$ which ffmpeg sox flac ninja
(none of ffmpeg, sox, flac, ninja are installed)
```

`ffmpeg`/`sox` absent matters only for corpus conversion, which is Part A and
another agent's; it did not block this build.

---

## Step 1 — do PyPI `ctranslate2` aarch64 wheels have CUDA?

**Answer: no. The aarch64 wheels are CPU-only. A source build is required for
CUDA on arm64.** Three independent confirmations.

### 1a. Wheel inventory

```
$ curl -s https://pypi.org/pypi/ctranslate2/json -o ct2.json
$ python3 -c "<list filenames for the last few versions>"
```

Latest `ctranslate2` on PyPI: **4.8.2**. Recent versions 4.7.0, 4.7.1, 4.7.2,
4.8.0, 4.8.1, 4.8.2 all ship the same platform matrix, cp39 through cp314(t):

| platform tag | 4.8.2 cp312 wheel | size |
|---|---|---|
| `manylinux_2_27_aarch64.manylinux_2_28_aarch64` | `ctranslate2-4.8.2-cp312-...aarch64.whl` | 16,894,628 B |
| `manylinux_2_27_x86_64.manylinux_2_28_x86_64` | `ctranslate2-4.8.2-cp312-...x86_64.whl` | 39,555,908 B |
| `macosx_11_0_arm64` | | 1,271,613 B |
| `win_amd64` | | 19,222,069 B |

There is exactly one Linux aarch64 wheel per Python version and no
CUDA-suffixed variant. The 2.3x size gap between the aarch64 and x86_64 Linux
wheels is the first hint.

### 1b. Bundled shared libraries

```
$ python3 -m zipfile -l ctranslate2-4.8.2-cp312-cp312-...aarch64.whl
ctranslate2/_ext.cpython-312-aarch64-linux-gnu.so      60,976,873
ctranslate2.libs/libctranslate2-eda45376.so.4.8.2       4,124,545
ctranslate2.libs/libgomp-a49a47f9.so.1.0.0                343,345

$ python3 -m zipfile -l ctranslate2-4.8.2-cp312-cp312-...x86_64.whl | grep libs
ctranslate2.libs/libctranslate2-fd146744.so.4.8.2      77,839,409
ctranslate2.libs/libgomp-e985bcbb.so.1.0.0                253,289
```

`libctranslate2` is **4.1 MB on aarch64 and 77.8 MB on x86_64**. The x86_64
figure is the statically linked CUDA device code; the aarch64 figure has none.

### 1c. Symbols and DT_NEEDED of the aarch64 library

```
$ objdump -p ext_aarch64/ctranslate2.libs/libctranslate2-eda45376.so.4.8.2 | grep NEEDED
  NEEDED               libpthread.so.0
  NEEDED               libgomp-a49a47f9.so.1.0.0
  NEEDED               libdl.so.2
  NEEDED               libstdc++.so.6
  NEEDED               libm.so.6
  NEEDED               libgcc_s.so.1
  NEEDED               libc.so.6

$ nm -D ...libctranslate2-eda45376.so.4.8.2 | grep -ci -e cublas -e cudnn -e cudaMalloc
0

$ strings ...libctranslate2-eda45376.so.4.8.2 | grep -i -e libcublas -e libcudnn
(no output)
```

No `libcudart`/`libcublas`/`libcudnn` in `NEEDED`, zero CUDA/cuBLAS/cuDNN
dynamic symbols, no CUDA library soname strings. **The published aarch64 wheel
cannot use the GPU at all.** This matches CTranslate2's documented position
that the aarch64 build is CPU-only and that CUDA on arm64 is a source build
with `-DWITH_CUDA=ON -DWITH_CUDNN=ON`.

### 1d. `faster-whisper` version pins

```
$ curl -s https://pypi.org/pypi/faster-whisper/json | python3 -c ...
faster-whisper latest: 1.2.1
requires_python: >=3.9
requires_dist:
    ctranslate2<5,>=4.0
    huggingface-hub>=0.21
    tokenizers<1,>=0.13
    onnxruntime<2,>=1.14
    av>=11
    tqdm
    transformers[torch]>=4.23; extra == "conversion"
releases: 1.0.0 1.0.1 1.0.2 1.0.3 1.1.0 1.1.1 1.2.0 1.2.1
```

`faster-whisper` 1.2.1 accepts any `ctranslate2` in `>=4.0,<5`, so a
self-built 4.8.x satisfies it and no pin has to be fought. Note
`onnxruntime` and `av` are hard dependencies (VAD and audio decode); both
need aarch64 wheels of their own, recorded below.

---

## Step 2 — venv, PyPI install, runtime confirmation

```
$ uv venv --python 3.12 /home/ryan/venvs/ct2
Using CPython 3.12.14
Creating virtual environment at: /home/ryan/venvs/ct2
real 0m0.008s

$ uv pip install --python /home/ryan/venvs/ct2/bin/python faster-whisper
Resolved 23 packages in 231ms
Installed 23 packages in 22ms
 + av==18.1.0                + numpy==2.5.2
 + ctranslate2==4.8.2        + onnxruntime==1.29.0
 + faster-whisper==1.2.1     + tokenizers==0.23.2
 + huggingface-hub==1.30.0   + hf-xet==1.6.0
 (+ anyio, certifi, click, filelock, flatbuffers, fsspec, h11, httpcore,
    httpx, idna, packaging, protobuf, pyyaml, tqdm, typing-extensions)
real 0m6.320s
```

`onnxruntime` 1.29.0 and `av` 18.1.0 both have aarch64 wheels, so
`faster-whisper`'s own dependency set installs clean on arm64. (The
`onnxruntime` here is `faster-whisper`'s Silero VAD dependency, CPU only, and
is not the Part C candidate 3 question.)

Runtime check of the **stock PyPI wheel**:

```
$ /home/ryan/venvs/ct2/bin/python -c "import ctranslate2; ..."
version 4.8.2
cuda_device_count 0
cuda compute types ERROR: ValueError This CTranslate2 package was not compiled with CUDA support
cpu compute types {'int8', 'float32', 'int8_float32'}
```

**`get_cuda_device_count()` is 0 and asking for CUDA compute types raises.**
Step 1's static analysis is confirmed at run time. Source build it is.

---

## Step 3 — source build

### 3a. Clone

```
$ git clone --recursive --depth 1 --branch v4.8.2 \
    https://github.com/OpenNMT/CTranslate2.git /home/ryan/build/CTranslate2
real 0m26.047s
```

Pinned tag **v4.8.2**, commit **`d44d2d069eb88c7b7804da864c10c201501cb4a9`**
(2026-08-31 17:43:06 +0200) — the same version as the PyPI wheel, so
`faster-whisper` 1.2.1's `ctranslate2<5,>=4.0` pin is satisfied and the
Python bindings match the library exactly.

Submodules as checked out:

```
8a494eb1e158ec2050e5f699a504fbc9b896a43b third_party/cpu_features (v0.4.1-122-g8a494eb)
bbe579a9e3beb6ea6626d9227ec32d0dae119a49 third_party/cutlass      (v3.4.1)
44380e5a44706ab7347f400698c703eb2a196202 third_party/cxxopts      (v3.3.1)
f8d7d77c06936315286eb55f8de22cd23c188571 third_party/googletest   (release-1.8.0-3335-gf8d7d77c)
363f252289fb7a1fba1703d99196524698cb884d third_party/ruy          (363f252)
76fb40d95455f249bd70824ecfcae7a8f0930fa3 third_party/spdlog       (v1.2.1-2055-g76fb40d9)
b5fe509fd11a925f90d6495176707cc1184eed9d third_party/thrust       (v2.7.0-rc0-6-gb5fe509fd1, NVIDIA/cccl)
```

### 3b. cuDNN without sudo

The system has no cuDNN (Step 0). The `nvidia-cudnn-cu13` aarch64 wheel does,
headers included, and installs into the venv with no privileges:

```
$ uv pip install --python /home/ryan/venvs/ct2/bin/python nvidia-cudnn-cu13
 + nvidia-cublas==13.6.1.10
 + nvidia-cuda-nvrtc==13.3.33
 + nvidia-cudnn-cu13==9.25.1.1

$ grep CUDNN_MAJOR/MINOR/PATCHLEVEL .../nvidia/cudnn/include/cudnn_version.h
#define CUDNN_MAJOR 9
#define CUDNN_MINOR 25
#define CUDNN_PATCHLEVEL 1
```

The wheel ships only versioned sonames (`libcudnn.so.9`, no `libcudnn.so`),
which CMake's `find_library(... NAMES cudnn)` will not match, so a staging
tree of symlinks was made:

```
$ mkdir -p /home/ryan/build/cudnn/{lib,include}
$ cp -a <venv>/nvidia/cudnn/include/* /home/ryan/build/cudnn/include/
$ for f in <venv>/nvidia/cudnn/lib/*.so.9; do
    b=$(basename $f)
    ln -sf $f /home/ryan/build/cudnn/lib/$b
    ln -sf $f /home/ryan/build/cudnn/lib/${b%.so.9}.so
  done
```

**cuDNN was therefore never a blocker and `-DWITH_CUDNN=OFF` was not needed.**
cuBLAS came from the CUDA 13.0 toolkit already on the box
(`/usr/local/cuda/lib64/libcublas.so.13.1.1.3`).

### 3c. The sm_121 problem — and the one-line patch it needed

This is the real finding of the build.

First configure, exactly as the brief specified:

```
$ cmake .. -DWITH_CUDA=ON -DWITH_CUDNN=ON -DCMAKE_CUDA_ARCHITECTURES=121 \
    -DWITH_MKL=OFF -DOPENMP_RUNTIME=COMP ...
-- Found CUDA: /usr/local/cuda (found suitable version "13.0", minimum required is "11.0")
-- Autodetected CUDA architecture(s):  8.6+PTX
-- NVCC compilation flags: -std=c++17;-Xcompiler=-fopenmp;-gencode;arch=compute_86,code=sm_86;-gencode;arch=compute_86,code=compute_86
-- Found cuDNN include directory: /home/ryan/build/cudnn/include
-- Found cuDNN libraries: /home/ryan/build/cudnn/lib/libcudnn.so
-- Configuring done (1.1s)
```

It configures, but **`-DCMAKE_CUDA_ARCHITECTURES` is silently ignored.**
CTranslate2 4.8.2 does not use CMake's first-class CUDA language support; it
uses the removed-in-CMake-4 `FindCUDA` module (`find_package(CUDA 11.0
REQUIRED)`, CMakeLists.txt:498, with a CMP0146 warning), whose arch knob is
`CUDA_ARCH_LIST`. Autodetection then fell back to **8.6**, which is not this
GPU: sm_86 SASS will not load on sm_121 and only the `compute_86` PTX would
have JITed. Building as configured would have measured a JIT-compiled binary.

Second configure, using the knob CTranslate2 actually reads:

```
$ cmake .. -DCUDA_ARCH_LIST=12.1 ...
CMake Error at /usr/share/cmake-3.28/Modules/FindCUDA/select_compute_arch.cmake:245 (message):
  Unknown CUDA Architecture Name 12.1 in CUDA_SELECT_NVCC_ARCH_FLAGS
CMake Error at /usr/share/cmake-3.28/Modules/FindCUDA/select_compute_arch.cmake:249 (message):
  arch_bin wasn't set for some reason
-- Configuring incomplete, errors occurred!
```

The cause is in `select_compute_arch.cmake` line 213:

```cmake
if(arch_name MATCHES "^([0-9]\\.[0-9](\\([0-9]\\.[0-9]\\))?)$")
```

a **single digit** before the dot. Any compute capability of 10.0 or higher is
unrepresentable, and the named-architecture table stops at `Ampere`. A newer
CMake was fetched from PyPI to check whether upstream had fixed it:

```
$ uv venv --python 3.12 /home/ryan/build/cmaketool
$ uv pip install --python /home/ryan/build/cmaketool/bin/python "cmake==3.31.*"
 + cmake==3.31.10
$ grep -n 'arch_name MATCHES "\^' .../cmake-3.31/Modules/FindCUDA/select_compute_arch.cmake
213:    if(arch_name MATCHES "^([0-9]\\.[0-9](\\([0-9]\\.[0-9]\\))?)$")
```

**Identical in 3.31.10.** The module is deprecated and frozen, and it is
removed outright in CMake 4, so no CMake version can express sm_121 through
CTranslate2 4.8.2's build system. Neither `121` nor the family forms `120a`
or `12.0f` were tried against `CUDA_ARCH_LIST`, because the failure is not
about the spelling: `12.1` already parses as "not a number I accept" and
every one of those is at least as long.

The fix is a **9-line, 1-behaviour patch to CTranslate2's own CMakeLists.txt**
adding an escape hatch that passes `nvcc -gencode` flags through verbatim,
bypassing the frozen CMake module. Recorded in full so the row is
reproducible; it changes no compile option, only how the arch flags reach
nvcc:

```diff
--- a/CMakeLists.txt
+++ b/CMakeLists.txt
@@ -538,8 +538,15 @@ if (WITH_CUDA)
     list(REMOVE_DUPLICATES CUDA_ARCH_LIST)
   endif()

-  cuda_select_nvcc_arch_flags(ARCH_FLAGS ${CUDA_ARCH_LIST})
-  list(APPEND CUDA_NVCC_FLAGS ${ARCH_FLAGS})
+  if(CT2_CUDA_ARCH_FLAGS)
+    # Escape hatch for compute capabilities >= 10.0, which CMake's deprecated
+    # FindCUDA/select_compute_arch.cmake cannot express (its arch regex accepts
+    # only a single-digit major version). Pass nvcc -gencode flags verbatim.
+    list(APPEND CUDA_NVCC_FLAGS ${CT2_CUDA_ARCH_FLAGS})
+  else()
+    cuda_select_nvcc_arch_flags(ARCH_FLAGS ${CUDA_ARCH_LIST})
+    list(APPEND CUDA_NVCC_FLAGS ${ARCH_FLAGS})
+  endif()
   set(CUDA_HOST_COMPILER ${CMAKE_CXX_COMPILER})
```

Saved at `bench/04/engines/ct2/cmake-sm121.patch`. Apply with
`git -C /home/ryan/build/CTranslate2 apply` on a clean v4.8.2 checkout.

### 3d. The configure that worked

```
$ cd /home/ryan/build/CTranslate2/build
$ cmake .. \
    -DWITH_CUDA=ON \
    -DWITH_CUDNN=ON \
    -DCT2_CUDA_ARCH_FLAGS="-gencode;arch=compute_121,code=sm_121;-gencode;arch=compute_121,code=compute_121" \
    -DWITH_MKL=OFF \
    -DOPENMP_RUNTIME=COMP \
    -DBUILD_CLI=OFF \
    -DCMAKE_BUILD_TYPE=Release \
    -DCUDNN_INCLUDE_DIR=/home/ryan/build/cudnn/include \
    -DCUDNN_LIBRARIES=/home/ryan/build/cudnn/lib/libcudnn.so \
    -DCMAKE_INSTALL_PREFIX=/home/ryan/build/ct2-install

-- Build type: Release
-- Compiling for multiple CPU ISA and enabling runtime dispatch
-- Found OpenMP: TRUE (found version "4.5")
-- Using OpenMP: /usr/lib/gcc/aarch64-linux-gnu/13/libgomp.so;/usr/lib/aarch64-linux-gnu/libpthread.a
-- Found CUDA: /usr/local/cuda (found suitable version "13.0", minimum required is "11.0")
-- NVCC host compiler: /usr/bin/c++
-- NVCC compilation flags: -std=c++17;-Xcompiler=-fopenmp;-gencode;arch=compute_121,code=sm_121;-gencode;arch=compute_121,code=compute_121
-- Found cuDNN include directory: /home/ryan/build/cudnn/include
-- Found cuDNN libraries: /home/ryan/build/cudnn/lib/libcudnn.so
-- Configuring done / Generating done
```

Native sm_121 SASS plus compute_121 PTX. `-DBUILD_CLI=OFF` because nothing in
task 04 uses the `ct2-translator` binary; it saves link time and changes no
library behaviour.

### 3e. Compile

```
$ make -j 12          # 12 of 20 cores, leaving headroom for the other
                      # two build agents and the two vLLM servers
started 2026-09-05T05:59:26+00:00
ended   2026-09-05T06:00:31+00:00
real  1m4.810s
user  4m49.205s
sys   0m43.858s
EXIT=0
```

**Build wall time: 1 minute 5 seconds**, on a box also running two vLLM
servers and two other build agents. It is that fast because only one CUDA
architecture is generated (the PyPI x86_64 wheel fans out over many) and
because `WITH_MKL=OFF` and `BUILD_CLI=OFF` remove the two heaviest optional
pieces.

25 `.cu` translation units compiled, including the one the cuDNN flag adds:

```
[  5%] Building NVCC (Device) object .../ctranslate2_generated_conv1d_cudnn_gpu.cu.o
[  7%] Building NVCC (Device) object .../ctranslate2_generated_flash_attention_gpu.cu.o
... 25 total
```

82 compiler warnings, all benign (unreferenced variables in the vendored AWQ
kernels, a `-Wmaybe-uninitialized` on `world_size` in `src/models/model.cc`).
Zero errors. **CUDA 13.0.3 + gcc 13.3 + CTranslate2 4.8.2 + CUTLASS 3.4.1
compiled for sm_121 with no source changes beyond the arch-flag patch.**

```
$ make install     (real 0m0.697s)
-> /home/ryan/build/ct2-install/{include,lib}
   lib/libctranslate2.so.4.8.2   16,855,216 B
```

The built library really is the CUDA one, unlike the wheel's:

```
$ objdump -p /home/ryan/build/ct2-install/lib/libctranslate2.so.4.8.2 | grep NEEDED
  NEEDED               libgomp.so.1
  NEEDED               libcudnn.so.9        <-- cuDNN linked
  NEEDED               libcublas.so.13      <-- cuBLAS linked
  NEEDED               libstdc++.so.6
  NEEDED               libm.so.6
  NEEDED               libgcc_s.so.1
  NEEDED               libc.so.6
  NEEDED               ld-linux-aarch64.so.1

$ nm -D ... | grep -ci -e cublas -e cudnn -e cudaMalloc
36            (the PyPI aarch64 wheel's library scores 0)
```

### 3f. Python bindings

```
$ uv pip install --python /home/ryan/venvs/ct2/bin/python pybind11 setuptools wheel
 + pybind11==3.1.0  + setuptools==84.0.0  + wheel==0.48.0

$ cd /home/ryan/build/CTranslate2/python
$ CTRANSLATE2_ROOT=/home/ryan/build/ct2-install \
    /home/ryan/venvs/ct2/bin/python setup.py bdist_wheel
real 0m14.271s   EXIT=0
-> dist/ctranslate2-4.8.2-cp312-cp312-linux_aarch64.whl   19,459,084 B

$ uv pip install --python /home/ryan/venvs/ct2/bin/python \
    --reinstall-package ctranslate2 \
    /home/ryan/build/CTranslate2/python/dist/ctranslate2-4.8.2-cp312-cp312-linux_aarch64.whl
 - ctranslate2==4.8.2                 (PyPI, CPU-only)
 + ctranslate2==4.8.2 (from file:///...linux_aarch64.whl)
```

The bindings link `libctranslate2.so.4` by soname and the library lives
outside the wheel, so a bare import fails:

```
$ python -c "import ctranslate2"
ImportError: libctranslate2.so.4: cannot open shared object file: No such file or directory
```

Two ways to fix it; both are recorded because the harness needs one of them.

1. **Environment**, which is what a shell invocation should use:
   ```
   LD_LIBRARY_PATH=/home/ryan/build/ct2-install/lib:\
   /home/ryan/venvs/ct2/lib/python3.12/site-packages/nvidia/cudnn/lib:\
   /usr/local/cuda/lib64
   ```
2. **Baked into the venv**, so that anything running this interpreter just
   works and `bench/04/stream_feed.py` needs no wrapper. Added
   `site-packages/ct2_runtime_path.py` (dlopens cuBLAS, then the cuDNN
   sub-libraries, then the cuDNN shim, then `libctranslate2.so.4`, all
   `RTLD_GLOBAL`) and a one-line `site-packages/zzz_ct2_runtime.pth`
   containing `import ct2_runtime_path`. A copy of both is kept at
   `bench/04/engines/ct2/venv-preload/`.

### 3g. The build works

```
$ env -u LD_LIBRARY_PATH /home/ryan/venvs/ct2/bin/python -c "..."
ctranslate2 4.8.2
faster_whisper 1.2.1
cuda_device_count 1
cuda types ['bfloat16', 'float16', 'float32', 'int8', 'int8_bfloat16', 'int8_float16', 'int8_float32']
```

`float16` and `int8_float16`, the two the brief asks to measure, are both
supported on this GPU.

One regression against the stock wheel worth recording: CPU compute types
went from `{'int8', 'float32', 'int8_float32'}` (PyPI wheel) to `{'float32'}`
(this build). `-DWITH_MKL=OFF` on arm64 drops the quantised CPU GEMM paths.
Irrelevant to a CUDA candidate, but it means **this venv must not be used to
measure a CPU-int8 baseline**; that would need a second build with the Ruy or
oneDNN backend enabled.

**Build box status: the source build succeeded. Elapsed from box start
(05:54:43) to a working CUDA import: about 8 minutes, against a 2-hour box.**

---

## Step 4 — the model

### 4a. The repo the brief named does not exist

```
$ curl -s -o /dev/null -w "%{http_code}\n" \
    https://huggingface.co/api/models/Systran/faster-whisper-large-v3-turbo
401
```

The Hub returns 401 for a repo that is absent as well as one that is gated, so
this was checked against neighbours to be sure it is not a general auth
problem:

```
openai/whisper-large-v3-turbo                           200
Systran/faster-whisper-large-v3                         200
Systran/faster-distil-whisper-large-v3                  200
deepdml/faster-whisper-large-v3-turbo-ct2               200
mobiuslabsgmbh/faster-whisper-large-v3-turbo            307
nvidia/nemotron-speech-streaming-en-0.6b                200
Systran/faster-whisper-large-v3-turbo                   401
```

**Systran never published a large-v3-turbo conversion.** The repo the
faster-whisper documentation actually names is the one in its own model
table, `faster_whisper/utils.py`:

```python
    "distil-large-v3.5": "distil-whisper/distil-large-v3.5-ct2",
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
```

That one 307-redirects: the repo has been transferred and now resolves to
`dropbox-dash/faster-whisper-large-v3-turbo`. The old id still works and is
what faster-whisper 1.2.1 requests, so it is what this task pins.

### 4b. What was fetched

```
id            dropbox-dash/faster-whisper-large-v3-turbo
              (requested as mobiuslabsgmbh/faster-whisper-large-v3-turbo)
sha           0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
lastModified  2025-11-05T12:55:33.000Z
licence       MIT
files         .gitattributes              1,519
              README.md                   1,445
              config.json                 2,263
              model.bin           1,617,884,929
              preprocessor_config.json      340
              tokenizer.json          2,710,337
              vocabulary.json         1,068,114
total         1,621,668,947 B = 1.622 GB
```

```
$ python -c "snapshot_download('mobiuslabsgmbh/faster-whisper-large-v3-turbo',
                               revision='0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf')"
Fetching 7 files: 100%|██████████| 7/7 [00:16<00:00,  2.33s/it]
real 0m16.764s
-> ~/.cache/huggingface/hub/models--mobiuslabsgmbh--faster-whisper-large-v3-turbo/
   snapshots/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
```

`model.bin` is 1.618 GB, i.e. the float16 CT2 conversion of the 809 M-parameter
large-v3-turbo (32 encoder layers, 4 decoder layers). MIT licence, so no
constraint on use here.

A note for whoever writes Part E: the alternative conversion
`deepdml/faster-whisper-large-v3-turbo-ct2` exists and returns 200. It was not
measured. Only the repo faster-whisper's own table names was used, so the row
is the one a default `WhisperModel("turbo")` would produce.

---

## Step 5 — first transcription

`bench/04/engines/ct2/run.py` is the probe; full output in
`bench/04/engines/ct2/logs/first-run.txt`, machine-readable in
`logs/first-run.json`.

```
$ /home/ryan/venvs/ct2/bin/python bench/04/engines/ct2/run.py \
    --json-out bench/04/engines/ct2/logs/first-run.json
```

The corpus had landed by this point (Part A finished at 06:04), so the probe
used a real manifest row rather than the stdlib tone WAV it falls back to:

```
audio    /home/ryan/corpora/librispeech/wav/1089-134686-0015.wav
         manifest row 1089-134686-0015, 16000 Hz, 5.815 s, 93040 samples
reference  BUT THE DUSK DEEPENING IN THE SCHOOLROOM COVERED OVER HIS THOUGHTS THE BELL RANG
```

### 5a. float16

```
load_s                1.689
host RSS              0.369 -> 0.630 GiB   (delta 0.262 GiB)
MemAvailable         37.693 -> 34.564 GiB  (delta -3.130 GiB)

  decode path 'pyav'   (WAV path -> faster-whisper -> av/ffmpeg libs)
    cold latency      0.691 s  (RTF 0.119, 2 segments)
    text              'but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.'
    warm latency      p50 0.225 s, min 0.224 s, max 0.232 s  (RTF p50 0.039)

  decode path 'stdlib' (wave module -> float32 numpy -> faster-whisper)
    cold latency      0.211 s  (RTF 0.036, 2 segments)
    text              'but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.'
    warm latency      p50 0.212 s, min 0.211 s, max 0.216 s  (RTF p50 0.036)
```

### 5b. int8_float16

```
load_s                1.339
host RSS              0.977 -> 2.262 GiB   (delta 1.285 GiB)
MemAvailable         36.201 -> 33.524 GiB  (delta -2.677 GiB)

  decode path 'pyav'
    cold latency      0.251 s  (RTF 0.043)
    text              'but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.'
    warm latency      p50 0.218 s, min 0.216 s, max 0.228 s  (RTF p50 0.037)

  decode path 'stdlib'
    cold latency      0.209 s  (RTF 0.036)
    text              'but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.'
    warm latency      p50 0.209 s, min 0.206 s, max 0.211 s  (RTF p50 0.036)
```

### 5c. What these numbers say

- **First transcription, cold, float16: 0.691 s for 5.815 s of audio.** That
  is the number the brief asks for; it includes CUDA context setup and cuDNN
  kernel selection on the first conv. It is paid once per process, not per
  utterance.
- **Warm: 0.21-0.23 s regardless of compute type or decode path.** RTF about
  0.036-0.039 on 5.8 s of audio, i.e. roughly 27x real time. For a batch-only
  rescore that is the whole story: the utterance is already over when the work
  starts, so this latency lands entirely after end of speech.
- **`int8_float16` buys nothing here** — 0.209 s against 0.212 s, inside the
  noise. Whisper turbo has only 4 decoder layers, so the decode is not
  GEMM-bound enough for int8 to matter at batch 1, and the int8 quantisation
  is done at load time on the host (hence the +1.285 GiB RSS during load
  against +0.262 GiB for float16). **float16 is the operating point to report**;
  int8_float16 is recorded as measured and equal.
- **The transcript is correct.** Against the reference, after the
  normalisation `bench/04/wer.py` applies (lower case, strip punctuation),
  it is word-for-word: 0 errors on this utterance.

### 5d. GPU memory cannot come from nvidia-smi on this box

```
$ nvidia-smi --query-gpu=memory.used,memory.total --format=csv
memory.used [MiB], memory.total [MiB]
[N/A], [N/A]
```

GB10 is unified memory and `nvidia-smi` reports `[N/A]` for both fields,
exit code 0. `run.py` handles this and records `None`. **The `free -h` /
MemAvailable delta is the only memory figure available for this candidate**,
which is what the brief's per-engine table asks for anyway:
**about 3.1 GiB of MemAvailable for float16**, against a 1.618 GB model file —
the rest is the CUDA context, the cuDNN handles and the encoder activations.

### 5e. Audio decode: both paths work

Part A's note flagged that there is no `ffmpeg`, `sox` or `flac` binary here
and that `torchaudio.load` cannot decode anything, so faster-whisper's default
path was uncertain.

**Both paths work.**

- `pyav`: handing `WhisperModel.transcribe()` the WAV **path** works. The
  `av` 18.1.0 aarch64 wheel bundles its own ffmpeg libraries and does not need
  a system binary.
- `stdlib`: decoding with the `wave` module into a float32 numpy array and
  handing over the **array** also works, and is 10-20 ms faster per call
  because PyAV's open/decode/resample is skipped.

**The adapter uses the stdlib/numpy path**, for two reasons rather than
speed: the harness delivers PCM16 bytes, not a file, so there is no file to
decode; and charging the engine for a file decode inside the measured final
latency would measure work the voice gateway will never do — it will already
have the samples in memory from the microphone.

---

## Step 6 — the adapter

`bench/04/adapters/ctranslate2_whisper.py`, written against the contract in
`bench/04/adapters/base.py`. `README-adapters.md` did not exist when the
adapter was written; `base.py` carries the same contract in its module
docstring and is what it was written against. The README appeared at 06:09,
was checked against the adapter, and required one addition: a `build(**opts)`
factory, which the README names as the function the harness calls (the
harness falls back to discovering the `Adapter` subclass, so it already
worked, but the factory is the documented shape). Everything else already
conformed — lazy engine import inside `load()`, model load in `load()` not
`open()`, a `feed()` that only appends to a bytearray, a non-blocking
`events()`, and raising rather than returning an empty final. The `ct2` and
`whisper` aliases were already in `adapters/__init__.py`.

It subclasses `BatchAdapter`, which is exactly the shape this candidate wants:
`feed()` buffers, `end_of_speech()` transcribes once, one `final` event comes
back, `streaming = False` and `emits_eou = False` so the harness prints "n/a"
for every partial and EOU metric.

**Whisper has no end-of-utterance signal of its own.** It is an offline
encoder-decoder over a fixed 30 s log-mel window with no incremental
hypothesis and no endpoint detector. For Part E's EOU question this candidate
is a straight "no", by construction rather than by configuration.

Defaults chosen and why: `beam_size=1` (greedy, what a voice gateway would
run; a larger beam is a different operating point, not a better measurement),
`vad_filter=False` (faster-whisper's Silero VAD runs on the CPU through
onnxruntime and would trim the audio before the encoder sees it — Part B's
harness defines end of speech, and every engine must see the same audio),
`condition_on_previous_text=False` and `without_timestamps=True` (the
utterances are independent and the harness wants text only),
`language="en"` (skips a language-detection encoder pass; the corpus is
English). All are overridable with `--adapter-opt`.

`load()` refuses to run on `device="cuda"` if
`ctranslate2.get_cuda_device_count()` is 0, rather than let CTranslate2 fall
back to the CPU and report a 20x-slower number as though it were the GPU
result — the exact trap the CPU-only PyPI wheel sets.

### Smoke test

```
$ /home/ryan/venvs/ct2/bin/python bench/04/stream_feed.py \
    --manifest bench/04/corpus/manifest.tsv --engine ct2 --limit 3 \
    --out bench/04/engines/ct2/logs/smoke-limit3

[2026-09-05T06:07:31+00:00] engine=ct2 adapter=adapters/ctranslate2_whisper.py streaming=False rows=3 subset=all gap=1.0s chunk=80ms
    1/3 1089-134686-0006       audio 10.55s feed 10.56s partials   0 final 0.652s eou -
    2/3 1089-134686-0012       audio 11.64s feed 11.64s partials   0 final 0.237s eou -
    3/3 1089-134686-0015       audio  5.82s feed  5.82s partials   0 final 0.203s eou -
engine            ct2 (adapters/ctranslate2_whisper.py)
utterances        3 (ok 3, error 0, timed out 0, finals 3, partial events 0)
audio             28.0 s fed, run wall 31.3 s
partial latency   n/a
final latency     p50 0.237s  p95 0.610s  (n=3, mean 0.364s, max 0.652s)
EOU latency       n/a
pacing            feed overrun p50 0.000s p95 0.000s max 0.000s; worst chunk late p95 0.001s max 0.001s
load_s            1.806
```

Adapter identity as recorded in `summary.json`:

```
"version": "ctranslate2 4.8.2 / faster-whisper 1.2.1 /
            mobiuslabsgmbh/faster-whisper-large-v3-turbo@0a363e9161cb / float16"
```

Hypotheses, against the manifest references:

```
1089-134686-0006  the dull light fell more faintly upon the page whereon another equation began to unfold itself slowly and to spread abroad its widening tail
1089-134686-0012  her eyes seemed to regard him with mild pity her holiness a strange light glowing faintly upon her frail flesh did not humiliate the sinner who approached her
1089-134686-0015  but the dusk, deepening in the schoolroom, covered over his thoughts. The bell rang.
```

All three are word-for-word correct after `wer.py` normalisation. The
harness's own pacing is clean (feed overrun p50/p95/max all 0.000 s, worst
chunk 1 ms late), so the final latencies are the engine's and not the
harness's.

Utterance 1's 0.652 s is the cold-start cost landing on the first row of the
run; utterances 2 and 3 are 0.237 s and 0.203 s. A full pass will move p50
down and leave a long max; whoever runs it should read the first row as
warm-up.

A second smoke test after adding `build()`, over the under-8 s subset and
with an explicit `--adapter-opt`, to check the factory and the option path:

```
$ /home/ryan/venvs/ct2/bin/python bench/04/stream_feed.py \
    --manifest bench/04/corpus/manifest.tsv --engine ct2 --limit 2 \
    --subset under_8s --adapter-opt compute_type=float16 \
    --out bench/04/engines/ct2/logs/smoke-build

    1/2 1089-134686-0015       audio  5.82s feed  5.82s partials   0 final 0.630s eou -
    2/2 1089-134686-0037       audio  5.21s feed  5.21s partials   0 final 0.199s eou -
utterances        2 (ok 2, error 0, timed out 0, finals 2, partial events 0)
final latency     p50 0.415s  p95 0.609s  (n=2, mean 0.415s, max 0.630s)
pacing            feed overrun p50 0.000s p95 0.001s max 0.001s; worst chunk late p95 0.001s max 0.001s
```

Warm final latency on a 5.21 s under-8 s utterance is **0.199 s**. That is
the operating point the Part E comparison will care about.

**No full manifest pass was run — that was out of scope for this build task.**
`stream_feed.py --manifest bench/04/corpus/manifest.tsv --engine ct2` with
`bench/04/gpu_sample.sh` alongside is the command for the Part C table row.

---

## Summary

| | |
|---|---|
| PyPI `ctranslate2` aarch64 wheel CUDA-enabled? | **No.** CPU-only, confirmed statically (4.1 MB lib, 0 CUDA symbols, no CUDA `DT_NEEDED`, vs 77.8 MB on x86_64) and at run time (`get_cuda_device_count() == 0`) |
| Source build needed? | **Yes**, as CTranslate2 documents for arm64 |
| Source | CTranslate2 **v4.8.2**, commit `d44d2d069eb88c7b7804da864c10c201501cb4a9` |
| Build result | **Pass** |
| Configure | `-DWITH_CUDA=ON -DWITH_CUDNN=ON -DWITH_MKL=OFF -DOPENMP_RUNTIME=COMP -DBUILD_CLI=OFF -DCT2_CUDA_ARCH_FLAGS="-gencode;arch=compute_121,code=sm_121;-gencode;arch=compute_121,code=compute_121"` |
| Source patch needed | **Yes**, 9 lines in `CMakeLists.txt` (`bench/04/engines/ct2/cmake-sm121.patch`). `-DCMAKE_CUDA_ARCHITECTURES=121` is silently ignored (CT2 uses the legacy `FindCUDA`); `-DCUDA_ARCH_LIST=12.1` is a hard error, because `select_compute_arch.cmake` accepts only a single-digit major version in CMake 3.28 **and** 3.31 |
| Build wall time | **1 m 04.8 s** with `make -j 12`, loaded box (2 vLLM servers, 2 other build agents) |
| Python bindings | 14.3 s, `ctranslate2-4.8.2-cp312-cp312-linux_aarch64.whl`, 19.5 MB |
| cuDNN | **Absent from the system** (would need sudo). Present on PyPI: `nvidia-cudnn-cu13` **9.25.1.1** aarch64, headers included, installed into the venv. `-DWITH_CUDNN=OFF` was **not** needed; the GPU conv1d path is built and used |
| cuBLAS | CUDA 13.0 toolkit, `libcublas.so.13.1.1.3` |
| Model | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` → `dropbox-dash/...`, revision `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`, 1.622 GB, MIT. (`Systran/faster-whisper-large-v3-turbo`, in the brief, **does not exist**) |
| Load time | **1.69 s** float16, 1.34 s int8_float16; 1.81 s through the harness |
| First transcription (cold) | **0.691 s** on 5.815 s of audio, float16 |
| Warm transcription | **0.21-0.23 s** (RTF ~0.037), float16 and int8_float16 indistinguishable |
| Host memory | **~3.1 GiB** MemAvailable delta, float16 |
| GPU memory | Not measurable: `nvidia-smi` reports `[N/A]` on GB10 unified memory |
| Audio decode | Both PyAV (path) and stdlib `wave`+numpy (array) work; the adapter uses the array path |
| EOU | **None.** Whisper has no endpoint signal |
| Adapter | `bench/04/adapters/ctranslate2_whisper.py`, batch-only, conforms to `README-adapters.md` including its `build()` factory; smoke-tested twice, 5/5 utterances correct |
| Full manifest pass | Not run (out of scope for this build task) |
| Anything needing sudo | **Nothing.** The one thing that would have (a system cuDNN) was routed around with the PyPI wheel |

Build box: started 2026-09-05T05:54:43+00:00, working CUDA import at about
06:02, first transcription 06:05, adapter smoke test 06:07:31. **Roughly 13
minutes of a 2-hour box.**

### Files this task added

```
bench/04/engines/ct2/BUILD.md                      this file
bench/04/engines/ct2/cmake-sm121.patch             the CMakeLists patch
bench/04/engines/ct2/run.py                        first-transcription probe
bench/04/engines/ct2/venv-preload/                 the venv .pth and its module
bench/04/engines/ct2/logs/first-run.txt|.json      probe output
bench/04/engines/ct2/logs/smoke-limit3/            harness smoke test
bench/04/engines/ct2/logs/smoke-build/             harness smoke test, build() + opts
bench/04/adapters/ctranslate2_whisper.py           the adapter
```

Outside the repo: `/home/ryan/venvs/ct2` (venv),
`/home/ryan/build/CTranslate2` (source, patched),
`/home/ryan/build/ct2-install` (library),
`/home/ryan/build/cudnn` (symlink staging),
`/home/ryan/build/cmaketool` (the CMake 3.31 check, disposable).

### Reproducing from nothing

```
uv venv --python 3.12 /home/ryan/venvs/ct2
uv pip install --python /home/ryan/venvs/ct2/bin/python \
    faster-whisper nvidia-cudnn-cu13 pybind11 setuptools wheel

mkdir -p /home/ryan/build/cudnn/{lib,include}
V=/home/ryan/venvs/ct2/lib/python3.12/site-packages/nvidia/cudnn
cp -a $V/include/* /home/ryan/build/cudnn/include/
for f in $V/lib/*.so.9; do b=$(basename $f)
  ln -sf $f /home/ryan/build/cudnn/lib/$b
  ln -sf $f /home/ryan/build/cudnn/lib/${b%.so.9}.so; done

git clone --recursive --depth 1 --branch v4.8.2 \
    https://github.com/OpenNMT/CTranslate2.git /home/ryan/build/CTranslate2
git -C /home/ryan/build/CTranslate2 apply \
    /home/ryan/Repos/Hexapod/bench/04/engines/ct2/cmake-sm121.patch

mkdir -p /home/ryan/build/CTranslate2/build && cd /home/ryan/build/CTranslate2/build
cmake .. -DWITH_CUDA=ON -DWITH_CUDNN=ON -DWITH_MKL=OFF -DOPENMP_RUNTIME=COMP \
  -DBUILD_CLI=OFF -DCMAKE_BUILD_TYPE=Release \
  -DCT2_CUDA_ARCH_FLAGS="-gencode;arch=compute_121,code=sm_121;-gencode;arch=compute_121,code=compute_121" \
  -DCUDNN_INCLUDE_DIR=/home/ryan/build/cudnn/include \
  -DCUDNN_LIBRARIES=/home/ryan/build/cudnn/lib/libcudnn.so \
  -DCMAKE_INSTALL_PREFIX=/home/ryan/build/ct2-install
make -j 12 && make install

cd /home/ryan/build/CTranslate2/python
CTRANSLATE2_ROOT=/home/ryan/build/ct2-install \
  /home/ryan/venvs/ct2/bin/python setup.py bdist_wheel
uv pip install --python /home/ryan/venvs/ct2/bin/python --reinstall-package ctranslate2 \
  dist/ctranslate2-4.8.2-cp312-cp312-linux_aarch64.whl

cp /home/ryan/Repos/Hexapod/bench/04/engines/ct2/venv-preload/ct2_runtime_path.py \
   /home/ryan/Repos/Hexapod/bench/04/engines/ct2/venv-preload/zzz_ct2_runtime.pth \
   /home/ryan/venvs/ct2/lib/python3.12/site-packages/

cd /home/ryan/Repos/Hexapod
/home/ryan/venvs/ct2/bin/python bench/04/engines/ct2/run.py
/home/ryan/venvs/ct2/bin/python bench/04/stream_feed.py \
    --manifest bench/04/corpus/manifest.tsv --engine ct2 --limit 3
```
