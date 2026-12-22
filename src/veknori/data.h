// Bounded process-lifetime storage for small batch programs.
static size_t vk_used;
static void vk_error(const char *msg){fprintf(stderr,"data: %s\n",msg);exit(8);}
static char *vk_space(size_t n){
 if(n>67108864-vk_used)vk_error("64 MiB text budget exceeded");
 vk_used+=n;
 char *p=calloc(n,1);if(!p)vk_error("allocation failed");return p;
}
static const char *vk_slice(const char *s,size_t n){
 char *p=vk_space(n+1);memcpy(p,s,n);return p;
}
static const char *vk_join(const char *a,const char *b){
 char *p=vk_space(strlen(a)+strlen(b)+1);strcpy(p,a);return strcat(p,b);
}
static const char *vk_trim(const char *s){
 while(isspace((unsigned char)*s))s++;
 size_t n=strlen(s);while(n&&isspace((unsigned char)s[n-1]))n--;
 return vk_slice(s,n);
}
static int64_t vk_int(const char *s){
 char *end;errno=0;long long x=strtoll(s,&end,10);
 if(errno||s==end||*end)vk_error("integer expected");return x;
}
static const char *vk_text(int64_t x){
 char *p=vk_space(24);snprintf(p,24,"%lld",(long long)x);return p;
}
static const char *vk_read(const char *path){
 FILE *f=fopen(path,"rb");if(!f||fseek(f,0,SEEK_END))vk_error("cannot open input");
 long n=ftell(f);if(n<0||n>16777216)vk_error("file size limit");
 rewind(f);char *p=vk_space(n+1);
 if(fread(p,1,n,f)!=(size_t)n||fclose(f)||memchr(p,0,n))vk_error("invalid text file");
 return p;
}
static void vk_create(const char *path,const char *s){
 FILE *f=fopen(path,"wbx");if(!f)vk_error("output already exists or cannot be created");
 if(fputs(s,f)<0||fclose(f))vk_error("write failed");
}
static const char *vk_quote(const char *s){
 cJSON *item=cJSON_CreateString(s);char *out=cJSON_PrintUnformatted(item);
 if(!out)vk_error("JSON encoding failed");
 const char *p=vk_slice(out,strlen(out));cJSON_free(out);cJSON_Delete(item);return p;
}
static const char *vk_json(const char *s,const char *k){
 cJSON *root=cJSON_ParseWithOpts(s,NULL,1);
 if(!root)vk_error("invalid JSON");
 cJSON *x=cJSON_GetObjectItemCaseSensitive(root,k);
 if(!x)vk_error("missing JSON key");
 char *out=cJSON_IsString(x)?NULL:cJSON_PrintUnformatted(x);
 const char *v=out?out:x->valuestring;if(!v)vk_error("invalid field");
 const char *p=vk_slice(v,strlen(v));if(out)cJSON_free(out);cJSON_Delete(root);return p;
}
// Parse once into a table. The handle is an index, never a raw pointer.
typedef struct {size_t rows,count;size_t *offset;const char **cells;} VkCSV;
static VkCSV vk_tables[32];static int vk_count;
static int64_t vk_csv(const char *s){
 if(vk_count>=31)vk_error("table limit");
 VkCSV *t=&vk_tables[++vk_count];
 size_t cap=0,rows=0;char *out=vk_space(strlen(s)+2);
 if(!strncmp(s,"\xef\xbb\xbf",3))s+=3;
 while(*s){
  if(t->rows+1>=rows){
   rows=rows?rows*2:64;t->offset=realloc(t->offset,rows*sizeof(size_t));
   if(!t->offset)vk_error("out of memory");
  }
  t->offset[t->rows++]=t->count;
  for(;;){
   if(t->count==cap){
    if(cap>=1048576)vk_error("cell limit");
    cap=cap?cap*2:64;t->cells=realloc(t->cells,cap*sizeof(char*));
    if(!t->cells)vk_error("out of memory");
   }
   t->cells[t->count++]=out;
   if(*s=='"'){
    s++;
    for(;;){
     if(!*s)vk_error("unclosed CSV quote");
     if(*s=='"'){s++;if(*s!='"')break;}
     *out++=*s++;
    }
   }else while(*s&&*s!=','&&*s!='\r'&&*s!='\n'){
    if(*s=='"')vk_error("unexpected CSV quote");
    *out++=*s++;
   }
   *out++=0;
   if(*s==','){s++;continue;}
   if(*s=='\r'){s++;if(*s=='\n')s++;}
   else if(*s=='\n')s++;else if(*s)vk_error("invalid CSV separator");
   break;
  }
  t->offset[t->rows]=t->count;
 }
 return vk_count;
}
static VkCSV *vk_table(int64_t h){
 if(h<1||h>vk_count)vk_error("invalid table");return &vk_tables[h];
}
static int64_t vk_rows(int64_t h){return vk_table(h)->rows;}
static int64_t vk_columns(int64_t h,int64_t r){
 VkCSV *t=vk_table(h);idx(r,t->rows);return t->offset[r+1]-t->offset[r];
}
static const char *vk_cell(int64_t h,int64_t r,int64_t c){
 int64_t n=vk_columns(h,r);VkCSV *t=vk_table(h);return t->cells[t->offset[r]+idx(c,n)];
}
