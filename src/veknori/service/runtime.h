/* Loopback-only lab runtime. Load before starting the fixed worker pool. */
#include <pthread.h>
#include <unistd.h>
#include <signal.h>
#include <arpa/inet.h>
#include <sys/time.h>
static int64_t catalog[4096];
static int used=0;
static int load_prices(const char *path){
 FILE *f=fopen(path,"r");
 if(!f)return -1;
 used=0;char line[128];
 while(fgets(line,sizeof line,f)){
  char *end;errno=0;long long x=strtoll(line,&end,10);
  if(end==line||errno||x<0||x>1000000000||used==4096){fclose(f);return -1;}
  while(isspace((unsigned char)*end))end++;
  if(*end||(!strchr(line,'\n')&&!feof(f))){fclose(f);return -1;}
  catalog[used++]=x;
 }
 int ok=!ferror(f)&&used>0;fclose(f);return ok?used:-1;
}
static int64_t lookup(int64_t i){return i>=0&&i<used?catalog[i]:-1;}
typedef int64_t (*handler)(int64_t,int64_t);
typedef struct {int fd;handler fn;int left;pthread_mutex_t lock;} job;
static int64_t request(char *line,handler fn){
 char *p=line,*e;errno=0;
 long long a=strtoll(p,&e,10);
 if(e==p||errno||*e!=' ')return -1;
 p=e+1;long long b=strtoll(p,&e,10);
 if(e==p||errno||*e)return -1;
 return fn(a,b);
}
static void *worker(void *arg){
 job *j=arg;
 for(;;){
  pthread_mutex_lock(&j->lock);
  if(!j->left){pthread_mutex_unlock(&j->lock);break;}
  j->left--;pthread_mutex_unlock(&j->lock);
  int c;
  do{c=accept(j->fd,NULL,NULL);}while(c<0&&errno==EINTR);
  if(c<0)return (void*)1;
  struct timeval tm={2,0};
  setsockopt(c,SOL_SOCKET,SO_RCVTIMEO,&tm,sizeof tm);
  char buf[96];int n=0;int64_t value=-1;
  while(n<95){
   ssize_t r=recv(c,buf+n,95-n,0);if(r<=0)break;
   n+=(int)r;
   char *nl=memchr(buf,'\n',n);
   if(nl){*nl=0;if(!memchr(buf,0,nl-buf))value=request(buf,j->fn);break;}
  }
  char reply[64];int len=snprintf(reply,sizeof reply,"%lld\n",(long long)value);
  for(int k=0;k<len;){ssize_t sent=send(c,reply+k,len-k,0);if(sent<=0)break;k+=(int)sent;}
  close(c);
 }
 return NULL;
}
static int64_t serve(int64_t threads,int64_t count,handler fn){
 if(!used||threads<1||threads>16||count<1||count>1000000)return -1;
 signal(SIGPIPE,SIG_IGN);
 int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)return -1;
 struct sockaddr_in addr={0};addr.sin_family=AF_INET;addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
 socklen_t l=sizeof addr;
 if(bind(fd,(struct sockaddr*)&addr,l)||listen(fd,128)||getsockname(fd,(struct sockaddr*)&addr,&l)){close(fd);return -1;}
 job j={fd,fn,(int)count,PTHREAD_MUTEX_INITIALIZER};pthread_t pool[16];
 for(int i=0;i<threads;i++)if(pthread_create(&pool[i],NULL,worker,&j))exit(8);
 printf("%d\n",ntohs(addr.sin_port));fflush(stdout);
 int failed=0;
 for(int i=0;i<threads;i++){void *status=NULL;if(pthread_join(pool[i],&status)||status)failed=1;}
 pthread_mutex_destroy(&j.lock);close(fd);return failed?-1:count;
}
