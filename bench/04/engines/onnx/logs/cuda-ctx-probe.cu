#include <cstdio>
#include <cuda_runtime.h>
int main(){
  int n=0; cudaError_t e=cudaGetDeviceCount(&n);
  printf("cudaGetDeviceCount -> %d (%s), n=%d\n", (int)e, cudaGetErrorString(e), n);
  e = cudaSetDevice(0);
  printf("cudaSetDevice(0) -> %d (%s)\n", (int)e, cudaGetErrorString(e));
  e = cudaFree(0);
  printf("cudaFree(0) -> %d (%s)\n", (int)e, cudaGetErrorString(e));
  size_t f=0,t=0; e=cudaMemGetInfo(&f,&t);
  printf("cudaMemGetInfo -> %d (%s) free=%.2f GiB total=%.2f GiB\n",(int)e,cudaGetErrorString(e),f/1073741824.0,t/1073741824.0);
  cudaDeviceProp p; if(cudaGetDeviceProperties(&p,0)==cudaSuccess) printf("dev0: %s sm_%d%d\n",p.name,p.major,p.minor);
  void*d=nullptr; e=cudaMalloc(&d, 256u*1024u*1024u);
  printf("cudaMalloc 256MB -> %d (%s)\n",(int)e,cudaGetErrorString(e));
  return 0;
}
