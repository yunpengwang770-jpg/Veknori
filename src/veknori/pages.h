// Stable addresses, 1024 slots per page, 2^24 indices per pool.
static _Thread_local unsigned bank;
#define PAGES(name,width) \
static void *page_##name(int64_t i){ \
 static unsigned char *pages[8][16384]; \
 if((uint64_t)i>=16777216){fputs("pool index out of bounds\n",stderr);exit(6);} \
 unsigned char **p=pages[bank]+(i>>10); \
 if(!*p){*p=calloc(1024,width);if(!*p)exit(6);} \
 return *p+(i&1023)*width; \
}
static void page_copy(void *dst,const char *src,size_t limit){
 size_t n=strlen(src);if(n>limit){fputs("pool string too long\n",stderr);exit(6);}
 memmove(dst,src,n+1);
}
