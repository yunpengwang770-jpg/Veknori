#include <pthread.h>
typedef struct {int64_t start,end,sum;int64_t (*function)(int64_t);} Slice;
static void *run_slice(void *arg){
 Slice *s=arg;
 for(int64_t i=s->start;i<s->end;i++)s->sum+=s->function(i);
 return NULL;
}
static int64_t reduce_sum(int64_t count,int64_t workers,int64_t (*fn)(int64_t)){
 if(workers<1||workers>64||count<0)exit(4);
 Slice s[64];pthread_t t[64];int64_t sum=0;
 for(int i=0;i<workers;i++){
   s[i]=(Slice){(__int128)count*i/workers,(__int128)count*(i+1)/workers,0,fn};
   if(pthread_create(t+i,NULL,run_slice,s+i))exit(4);
 }
 for(int i=0;i<workers;i++){if(pthread_join(t[i],NULL))exit(4);sum+=s[i].sum;}
 return sum;
}
