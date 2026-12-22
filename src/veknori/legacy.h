#include <pthread.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/file.h>
#include <sys/time.h>
#include <signal.h>
#include <strings.h>
#include <netinet/tcp.h>
#define N 262144
typedef struct entry {struct entry *next; int64_t deadline; char key[65],value[257];} Entry;
static Entry *table[N];
static FILE *journal;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static _Thread_local char response[512], copies[16][257];
static _Thread_local int used;
static int64_t now_ms(void){
 struct timeval t; gettimeofday(&t,NULL);return (int64_t)t.tv_sec*1000+t.tv_usec/1000;
}
static Entry **slot(const char *k){
 uint32_t h=5381;
 for(const unsigned char *p=(const unsigned char*)k;*p;p++)h=h*33+*p;
 Entry **s=&table[h%N];
 while(*s && strcmp((*s)->key,k))s=&(*s)->next;
 return s;
}
static bool has_key(const char *k){return *slot(k)!=NULL;}
static int64_t get_deadline(const char *k){Entry *e=*slot(k);return e?e->deadline:0;}
static const char *get_value(const char *k){
 Entry *e=*slot(k); if(!e)return "";
 if(used>=16)exit(11);
 return strcpy(copies[used++],e->value);
}
static bool token_ok(const char *s,size_t max){
 if(!*s||strlen(s)>max)return false;
 while(*s){if(*s<33||*s>126)return false;s++;}return true;
}
static void record(const char *k,const char *v,int64_t d){
 if(journal && (fprintf(journal,"%lld %s %s\n",(long long)d,k,v)<0))_exit(8);
}
static void put_value(const char *k,const char *v,int64_t d){
 if(!token_ok(k,64)||!token_ok(v,256)||d<0)exit(9);
 Entry **s=slot(k);
 if(!*s){*s=calloc(1,sizeof(Entry));if(!*s)exit(6);strcpy((*s)->key,k);}
 record(k,v,d);strcpy((*s)->value,v);(*s)->deadline=d;
}
static void erase_key(const char *k){
 Entry **s=slot(k),*e=*s;
 if(e){record(k,"-",-1);*s=e->next;free(e);}
}
static void restore(void){
 const char *name=getenv("VEKNORI_LOG");if(!name)name=getenv("AION_LOG");if(!name)name="data.aof";
 FILE *f=fopen(name,"a+");
 if(!f||flock(fileno(f),LOCK_EX|LOCK_NB))exit(7);
 rewind(f);char line[400],k[65],v[257],extra;long long d;
 off_t good=0;
 while(fgets(line,sizeof line,f)){
   if(!strchr(line,'\n')){
     if(!feof(f)||ftruncate(fileno(f),good))exit(8);
     break;
   }
   if(sscanf(line,"%lld %64s %256s %c",&d,k,v,&extra)!=3||d< -1)exit(8);
   if(d==-1||(d>0 && d<=now_ms()))erase_key(k);else put_value(k,v,d);
   good=ftello(f);
 }
 if(ferror(f)||fseek(f,0,SEEK_END))exit(8);
 journal=f;
}
static void *maintain(void *unused){
 size_t i=0;
 for(;;){
   usleep(100000);
   static int ticks=0;if(++ticks%10==0 && fsync(fileno(journal)))_exit(8);
   pthread_mutex_lock(&lock);int64_t t=now_ms();
   for(int n=0;n<4096;n++,i=(i+1)%N){
     Entry **s=table+i;
     while(*s){Entry *e=*s;if(e->deadline && e->deadline<=t){*s=e->next;free(e);}else s=&e->next;}
   }
   pthread_mutex_unlock(&lock);
 }
 return NULL;
}
static void reply_text(const char *s){snprintf(response,sizeof response,"%s\r\n",s);}
static void reply_int(int64_t n){snprintf(response,sizeof response,":%lld\r\n",(long long)n);}
static void reply_bulk(const char *s){snprintf(response,sizeof response,"$%zu\r\n%s\r\n",strlen(s),s);}
static void reply_nil(void){reply_text("$-1");}
static int64_t (*dispatch)(const char*,const char*,const char*,int64_t);
// Hold the map lock only while consuming resident bytes. Never block on
// socket I/O under this lock. Publish the journal before sending replies.
typedef struct {
 int fd,at,end,n;bool held;
 unsigned char input[16384];char output[32768];
} Stream;
static bool drain(Stream *s){
 if(s->held){
   if(fflush(journal))_exit(8);
   pthread_mutex_unlock(&lock);s->held=false;
 }
 for(int i=0;i<s->n;){
   ssize_t sent=write(s->fd,s->output+i,s->n-i);
   if(sent<=0){s->n=0;return false;}
   i+=sent;
 }
 s->n=0;return true;
}
static int next_byte(Stream *s){
 if(s->at==s->end){
   if(!drain(s))return -1;
   s->at=0;s->end=read(s->fd,s->input,sizeof s->input);
   if(s->end<=0)return -1;
 }
 return s->input[s->at++];
}
static int number(Stream *s,char prefix){
 if(next_byte(s)!=prefix)return -1;
 int n=0,c=next_byte(s),digits=0;
 while(c>='0'&&c<='9'){
   n=n*10+c-'0';if(n>256||++digits>3)return -1;
   c=next_byte(s);
 }
 return digits&&c=='\r'&&next_byte(s)=='\n'?n:-1;
}
static int clients;
static void *client(void *arg){
 int fd=(int)(intptr_t)arg;Stream stream={.fd=fd},*f=&stream;
 for(;;){
   char a[5][257]={{0}};int n=number(f,'*');if(n<1||n>5)break;
   for(int i=0;i<n;i++){
     int len=number(f,'$');
     if(len<1||(i==1&&len>64))goto done;
     for(int b=0;b<len;b++){
       int c=next_byte(f);if(c<33||c>126)goto done;a[i][b]=c;
     }
     if(next_byte(f)!='\r'||next_byte(f)!='\n')goto done;
   }
   for(char *p=a[0];*p;p++)*p=toupper(*p);
   int64_t duration=0;bool valid=false;
   if(!strcmp(a[0],"PING"))valid=n==1;
   else if(!strcmp(a[0],"SET"))valid=n==3||(n==5&&!strcasecmp(a[3],"PX"));
   else if(!strcmp(a[0],"PEXPIRE"))valid=n==3;
   else valid=n==2;
   if(valid&&(n==5||n==3&&!strcmp(a[0],"PEXPIRE"))){
     char *end;duration=strtoll(a[n-1],&end,10);
     valid=!*end&&duration>=0&&duration<=315360000000LL&&(n!=5||duration>0);
   }
   used=0;reply_text("-ERR invalid arguments");
   if(valid){
     if(!f->held){pthread_mutex_lock(&lock);f->held=true;}
     dispatch(a[0],a[1],a[2],duration);
   }
   size_t len=strlen(response);
   if(f->n+len>sizeof f->output&&!drain(f))goto done;
   memcpy(f->output+f->n,response,len);f->n+=len;
 }
done:
 drain(f);close(fd);
 pthread_mutex_lock(&lock);clients--;pthread_mutex_unlock(&lock);return NULL;
}
static int64_t run_tcp(int64_t (*cb)(const char*,const char*,const char*,int64_t)){
 signal(SIGPIPE,SIG_IGN);dispatch=cb;restore();
 int server=socket(AF_INET,SOCK_STREAM,0);
 struct sockaddr_in addr={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
 socklen_t len=sizeof addr;
 if(bind(server,(void*)&addr,len)||listen(server,128)||getsockname(server,(void*)&addr,&len))exit(10);
 pthread_t tid;if(pthread_create(&tid,NULL,maintain,NULL))exit(10);pthread_detach(tid);
 printf("%d\n",ntohs(addr.sin_port));fflush(stdout);
 for(;;){
   int fd=accept(server,NULL,NULL);if(fd<0)continue;
   int one=1;setsockopt(fd,IPPROTO_TCP,TCP_NODELAY,&one,sizeof one);
   struct timeval timeout={30,0};setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout);
   setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof timeout);
   pthread_mutex_lock(&lock);
   if(clients>=64||pthread_create(&tid,NULL,client,(void*)(intptr_t)fd))close(fd);
   else {clients++;pthread_detach(tid);}
   pthread_mutex_unlock(&lock);
 }
}
