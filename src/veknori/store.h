#include <pthread.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/file.h>
#include <sys/time.h>
#include <signal.h>
#include <strings.h>
#include <netinet/tcp.h>
#define N 262144
static int64_t fn_lookup(const char*);
static int64_t fn_insert(const char*,const char*,int64_t);
static int64_t fn_remove(const char*);
static int64_t fn_sweep(int64_t,int64_t);
static int64_t fn_timeOf(int64_t);
static const char *fn_valueOf(int64_t);
static FILE *journal;
static pthread_mutex_t shards[8];
static unsigned shard(const char *k){
 unsigned h=0;for(;*k;k++)h=h*31+(unsigned char)*k;return h%8;
}
static void select_key(const char *k){bank=shard(k);}
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static _Thread_local char response[768], copies[16][257];
static _Thread_local int used;
static int64_t now_ms(void){
 struct timeval t; gettimeofday(&t,NULL);return (int64_t)t.tv_sec*1000+t.tv_usec/1000;
}
static bool has_key(const char *k){return fn_lookup(k)!=0;}
static int64_t get_deadline(const char *k){return fn_timeOf(fn_lookup(k));}
static const char *get_value(const char *k){
 if(used>=16)exit(11);
 return strcpy(copies[used++],fn_valueOf(fn_lookup(k)));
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
 record(k,v,d);fn_insert(k,v,d);
}
static void erase_key(const char *k){
 if(fn_remove(k))record(k,"-",-1);
}
static void restore(void){
 const char *name=getenv("VEKNORI_LOG");if(!name)name=getenv("AION_LOG");if(!name)name="data.aof";
 FILE *f=fopen(name,"a+");
 if(!f||flock(fileno(f),LOCK_EX|LOCK_NB))exit(7);
 rewind(f);char line[4096],k[65],v[257],other[65],w[257],extra;long long d;
 off_t good=0;
 while(fgets(line,sizeof line,f)){
   if(!strchr(line,'\n')){
     if(!feof(f)||ftruncate(fileno(f),good))exit(8);
     break;
   }
   if(line[0]=='X'){
     char *save=NULL;strtok_r(line," \n",&save);
     char *op;int count=0;
     while((op=strtok_r(NULL," \n",&save))){
       char *key=strtok_r(NULL," \n",&save),*value=strtok_r(NULL," \n",&save);
       if(++count>8||!key||!value||!token_ok(key,64)||!token_ok(value,256))exit(8);
       select_key(key);
       if(!strcmp(op,"S"))fn_insert(key,value,0);
       else if(!strcmp(op,"D"))fn_remove(key);else exit(8);
     }
     good=ftello(f);continue;
   }
   if(line[0]=='T'){
     if(sscanf(line,"T %64s %256s %64s %256s %c",k,v,other,w,&extra)!=4)exit(8);
     select_key(k);put_value(k,v,0);select_key(other);put_value(other,w,0);
     good=ftello(f);continue;
   }
   if(sscanf(line,"%lld %64s %256s %c",&d,k,v,&extra)!=3||d< -1)exit(8);
   select_key(k);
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
   for(bank=0;bank<8;bank++){
     pthread_mutex_lock(&shards[bank]);int64_t t=now_ms();
     for(int n=0;n<4096;n++)fn_sweep(i+n,t);
     pthread_mutex_unlock(&shards[bank]);
   }
   i=(i+4096)%N;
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
 int fd,at,end,n;bool dirty;
 unsigned char input[16384];char output[32768];
} Stream;
static bool drain(Stream *s){
 if(s->dirty){
   if(fflush(journal))_exit(8);
   s->dirty=false;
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
static void append_value(char *out,const char *key,int64_t now){
 select_key(key);int64_t id=fn_lookup(key),d=fn_timeOf(id);
 if(!id||(d&&d<=now))strcpy(out,"$-1\r\n");
 else {const char *v=fn_valueOf(id);sprintf(out,"$%zu\r\n%s\r\n",strlen(v),v);}
}
static int clients;
typedef struct {bool active,failed;int n;struct {char key[65],value[257];bool del;} items[8];} Tx;
static bool transaction(Tx *q,char a[][257],int n){
 if(n==1&&!strcmp(a[0],"MULTI")){
   if(q->active){q->failed=true;reply_text("-ERR nested transaction");}
   else {*q=(Tx){.active=true};reply_text("+OK");}
   return true;
 }
 if(!q->active)return false;
 if(n==1&&!strcmp(a[0],"DISCARD")){q->active=false;reply_text("+OK");return true;}
 if(n==1&&!strcmp(a[0],"EXEC")){
   q->active=false;
   if(q->failed){reply_text("-EXECABORT invalid transaction");return true;}
   char row[4096]="X";
   for(int i=0;i<q->n;i++)
     sprintf(row+strlen(row)," %c %s %s",q->items[i].del?'D':'S',q->items[i].key,q->items[i].value);
   for(int i=0;i<8;i++)pthread_mutex_lock(&shards[i]);
   if(fprintf(journal,"%s\n",row)<0)_exit(8);
   sprintf(response,"*%d\r\n",q->n);
   int64_t now=now_ms();
   for(int i=0;i<q->n;i++){
     const char *key=q->items[i].key;select_key(key);
     if(q->items[i].del){
       int64_t id=fn_lookup(key),d=fn_timeOf(id);fn_remove(key);
       strcat(response,id&&(!d||d>now)?":1\r\n":":0\r\n");
     }else {fn_insert(key,q->items[i].value,0);strcat(response,"+OK\r\n");}
   }
   for(int i=7;i>=0;i--)pthread_mutex_unlock(&shards[i]);
   return true;
 }
 bool del=n==2&&!strcmp(a[0],"DEL");
 if(q->n==8||(!del&&!(n==3&&!strcmp(a[0],"SET")))){
   q->failed=true;reply_text("-ERR transaction requires up to eight SET or DEL");return true;
 }
 strcpy(q->items[q->n].key,a[1]);strcpy(q->items[q->n].value,del?"-":a[2]);
 q->items[q->n++].del=del;reply_text("+QUEUED");return true;
}
static void *client(void *arg){
 Tx tx={0};int fd=(int)(intptr_t)arg;Stream stream={.fd=fd},*f=&stream;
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
   bool pair=!strcmp(a[0],"MSET")||!strcmp(a[0],"MGET");
   if(pair)valid=(!strcmp(a[0],"MSET")?n==5&&strlen(a[3])<=64:n==3&&strlen(a[2])<=64);
   else if(!strcmp(a[0],"PING"))valid=n==1;
   else if(!strcmp(a[0],"SET"))valid=n==3||(n==5&&!strcasecmp(a[3],"PX"));
   else if(!strcmp(a[0],"PEXPIRE"))valid=n==3;
   else valid=n==2;
   if(valid&&!pair&&(n==5||n==3&&!strcmp(a[0],"PEXPIRE"))){
     char *end;duration=strtoll(a[n-1],&end,10);
     valid=!*end&&duration>=0&&duration<=315360000000LL&&(n!=5||duration>0);
   }
   used=0;reply_text("-ERR invalid arguments");
   if(transaction(&tx,a,n))f->dirty=true;
   else if(valid){
     unsigned x=shard(a[1]),y=pair?shard(a[n==5?3:2]):x;
     unsigned lo=x<y?x:y,hi=x<y?y:x;
     pthread_mutex_lock(&shards[lo]);
     if(lo!=hi)pthread_mutex_lock(&shards[hi]);
     bank=x;
     if(pair&&n==5){
       if(fprintf(journal,"T %s %s %s %s\n",a[1],a[2],a[3],a[4])<0)_exit(8);
       fn_insert(a[1],a[2],0);bank=y;fn_insert(a[3],a[4],0);
       reply_text("+OK");
     }else if(pair){
       int64_t now=now_ms();strcpy(response,"*2\r\n");
       append_value(response+4,a[1],now);append_value(response+strlen(response),a[2],now);
     }else dispatch(a[0],a[1],a[2],duration);
     if(lo!=hi)pthread_mutex_unlock(&shards[hi]);
     pthread_mutex_unlock(&shards[lo]);
     f->dirty=true;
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
 signal(SIGPIPE,SIG_IGN);dispatch=cb;for(int i=0;i<8;i++)if(pthread_mutex_init(shards+i,NULL))exit(10);restore();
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
