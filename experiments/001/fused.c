#include <stdio.h>
#include <stddef.h>
#include <string.h>
#include <time.h>
#define N (1u<<22)
static float x[N], tmp[N], out[N], ref[N];
__attribute__((noinline,noipa)) void split(void) {
  for(size_t i=0;i<N;i++) tmp[i]=x[i]*2.0f;
  for(size_t i=0;i<N;i++) ref[i]=tmp[i]+1.0f;
}
__attribute__((noinline,noipa)) void fused(void) {
  for(size_t i=0;i<N;i++) out[i]=x[i]*2.0f+1.0f;
}
double run(void (*fn)(void)) {
  struct timespec a,b;
  clock_gettime(CLOCK_MONOTONIC,&a);
  fn();
  clock_gettime(CLOCK_MONOTONIC,&b);
  return 1000*(b.tv_sec-a.tv_sec)+(b.tv_nsec-a.tv_nsec)/1e6;
}
int main(void) {
 for(size_t i=0;i<N;i++) x[i]=(float)(i%65521)/65521.0f;
 for(int j=0;j<5;j++) fused();
 for(int j=0;j<100;j++) fused();
 for(size_t i=0;i<N;i++) if(out[i]!=x[i]*2.0f+1.0f)return 1;
 return 0;
}