# Task 101: the two 0.28.0 environments, read 2026-09-25

## image: vllm/vllm-openai:v0.28.0
```
torch 2.13.0+cu130
cuda 13.0
py 3.12.3
--- pip ---
flashinfer-cubin                         0.6.16.post3
flashinfer-jit-cache                     0.6.16.post3+cu130
flashinfer-python                        0.6.16.post3
numpy                                    2.2.6
nvidia-cublas                            13.1.1.3
nvidia-cuda-cccl                         13.3.3.4.1
nvidia-cuda-crt                          13.3.73
nvidia-cuda-cupti                        13.0.85
nvidia-cuda-nvcc                         13.3.73
nvidia-cuda-nvdisasm                     13.3.73
nvidia-cuda-nvrtc                        13.0.88
nvidia-cuda-runtime                      13.0.96
nvidia-cudnn-cu13                        9.20.0.48
nvidia-cudnn-frontend                    1.27.0
nvidia-cufft                             12.0.0.61
nvidia-cufile                            1.15.1.6
nvidia-curand                            10.4.0.35
nvidia-cusolver                          12.0.4.66
nvidia-cusparse                          12.6.3.3
nvidia-cusparselt-cu13                   0.8.1
nvidia-cutlass-dsl                       4.6.2
nvidia-cutlass-dsl-libs-base             4.6.2
nvidia-cutlass-dsl-libs-core             4.6.2
nvidia-cutlass-dsl-libs-cu12             4.6.2
nvidia-cutlass-dsl-libs-cu13             4.6.2
nvidia-ml-py                             13.610.43
nvidia-nccl-cu13                         2.30.7
nvidia-nvjitlink                         13.3.33
nvidia-nvshmem-cu13                      3.4.5
nvidia-nvtx                              13.0.85
nvidia-nvvm                              13.3.73
torch                                    2.13.0+cu130
torch_c_dlpack_ext                       0.1.5
torchaudio                               2.11.0+cu130
torchcodec                               0.16.0+cu130
torchvision                              0.28.0+cu130
transformers                             5.15.1
triton                                   3.7.1
vllm                                     0.28.0
--- env ---
CUDA_VERSION=13.0.2
LD_LIBRARY_PATH=/usr/local/nvidia/lib64:/usr/local/cuda/lib64:/usr/local/nvidia/lib:/usr/local/nvidia/lib64:/usr/local/cuda/lib64
NVIDIA_DRIVER_CAPABILITIES=compute,utility
NVIDIA_REQUIRE_CUDA=cuda>=13.0 brand=unknown,driver>=535,driver<536 brand=grid,driver>=535,driver<536 brand=tesla,driver>=535,driver<536 brand=nvidia,driver>=535,driver<536 brand=quadro,driver>=535,driver<536 brand=quadrortx,driver>=535,driver<536 brand=nvidiartx,driver>=535,driver<536 brand=vapps,driver>=535,driver<536 brand=vpc,driver>=535,driver<536 brand=vcs,driver>=535,driver<536 brand=vws,driver>=535,driver<536 brand=cloudgaming,driver>=535,driver<536 brand=unknown,driver>=550,driver<551 brand=grid,driver>=550,driver<551 brand=tesla,driver>=550,driver<551 brand=nvidia,driver>=550,driver<551 brand=quadro,driver>=550,driver<551 brand=quadrortx,driver>=550,driver<551 brand=nvidiartx,driver>=550,driver<551 brand=vapps,driver>=550,driver<551 brand=vpc,driver>=550,driver<551 brand=vcs,driver>=550,driver<551 brand=vws,driver>=550,driver<551 brand=cloudgaming,driver>=550,driver<551 brand=unknown,driver>=565,driver<566 brand=grid,driver>=565,driver<566 brand=tesla,driver>=565,driver<566 brand=nvidia,driver>=565,driver<566 brand=quadro,driver>=565,driver<566 brand=quadrortx,driver>=565,driver<566 brand=nvidiartx,driver>=565,driver<566 brand=vapps,driver>=565,driver<566 brand=vpc,driver>=565,driver<566 brand=vcs,driver>=565,driver<566 brand=vws,driver>=565,driver<566 brand=cloudgaming,driver>=565,driver<566 brand=unknown,driver>=570,driver<571 brand=grid,driver>=570,driver<571 brand=tesla,driver>=570,driver<571 brand=nvidia,driver>=570,driver<571 brand=quadro,driver>=570,driver<571 brand=quadrortx,driver>=570,driver<571 brand=nvidiartx,driver>=570,driver<571 brand=vapps,driver>=570,driver<571 brand=vpc,driver>=570,driver<571 brand=vcs,driver>=570,driver<571 brand=vws,driver>=570,driver<571 brand=cloudgaming,driver>=570,driver<571 brand=unknown,driver>=575,driver<576 brand=grid,driver>=575,driver<576 brand=tesla,driver>=575,driver<576 brand=nvidia,driver>=575,driver<576 brand=quadro,driver>=575,driver<576 brand=quadrortx,driver>=575,driver<576 brand=nvidiartx,driver>=575,driver<576 brand=vapps,driver>=575,driver<576 brand=vpc,driver>=575,driver<576 brand=vcs,driver>=575,driver<576 brand=vws,driver>=575,driver<576 brand=cloudgaming,driver>=575,driver<576
NV_CUDA_CUDART_VERSION=13.0.96-1
PATH=/usr/local/nvidia/bin:/usr/local/cuda/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
PWD=/vllm-workspace
TORCH_CUDA_ARCH_LIST=8.0 8.7 8.9 9.0 10.0 11.0 12.0
VLLM_BUILD_COMMIT=2cf0a6915ce544dc493a0990f2ea38d81601128a
VLLM_BUILD_PIPELINE=019d130e-464e-4ff7-b84b-492992c0c06b
VLLM_BUILD_URL=https://buildkite.com/vllm/release-v2/builds/5584
VLLM_ENABLE_CUDA_COMPATIBILITY=0
VLLM_IMAGE_TAG=vllm/vllm-openai:v0.28.0
VLLM_USAGE_SOURCE=production-docker-image
```

## venv: /home/ryan/venvs/vllm
```
flashinfer-python                        0.6.16.post3
numpy                                    2.3.5
nvidia-cublas                            13.1.1.3
nvidia-cuda-cccl                         13.3.3.4.1
nvidia-cuda-crt                          13.3.73
nvidia-cuda-cupti                        13.0.85
nvidia-cuda-nvcc                         13.3.73
nvidia-cuda-nvdisasm                     13.3.73
nvidia-cuda-nvrtc                        13.0.88
nvidia-cuda-runtime                      13.0.96
nvidia-cudnn-cu13                        9.20.0.48
nvidia-cudnn-frontend                    1.28.0
nvidia-cufft                             12.0.0.61
nvidia-cufile                            1.15.1.6
nvidia-curand                            10.4.0.35
nvidia-cusolver                          12.0.4.66
nvidia-cusparse                          12.6.3.3
nvidia-cusparselt-cu13                   0.8.1
nvidia-cutlass-dsl                       4.6.2
nvidia-cutlass-dsl-libs-base             4.6.2
nvidia-cutlass-dsl-libs-core             4.6.2
nvidia-cutlass-dsl-libs-cu12             4.6.2
nvidia-cutlass-dsl-libs-cu13             4.6.2
nvidia-ml-py                             13.610.43
nvidia-nccl-cu13                         2.29.7
nvidia-nvjitlink                         13.3.33
nvidia-nvshmem-cu13                      3.4.5
nvidia-nvtx                              13.0.85
nvidia-nvvm                              13.3.73
torch                                    2.13.0
torchaudio                               2.11.0
torchcodec                               0.16.0
torchvision                              0.28.0
transformers                             5.16.1
triton                                   3.7.1
vllm                                     0.28.0
```
