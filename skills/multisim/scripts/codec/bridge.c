#include <stdlib.h>
#include <string.h>
#include "blast.h"
#include "pklib.h"
typedef struct { char *in,*out; unsigned left,room; int bad; } stream;
static unsigned take(char *buf,unsigned *n,void *ctx){
    stream *s=ctx;unsigned k=*n<s->left?*n:s->left;
    memcpy(buf,s->in,k); s->in+=k; s->left-=k; return k;
}
static void put(char *buf,unsigned *n,void *ctx){
    stream *s=ctx;
    if (*n>s->room) {s->bad=1;return;}
    memcpy(s->out,buf,*n);s->room-=*n;s->out+=*n;
}
static unsigned empty(void *ctx,unsigned char **buf){return 0;}
static int push(void *ctx,unsigned char *buf,unsigned n){put((char*)buf,&n,ctx);return ((stream*)ctx)->bad;}
__declspec(dllexport) int convert(int encode,char *in,unsigned n,char *out,unsigned cap){
    stream s={in,out,n,cap,0};
    if(encode){
        unsigned mode=1,d=4096;
        char *w=calloc(1,CMP_BUFFER_SIZE); if(!w)return -1;
        int rc=implode(take,put,w,&s,&mode,&d); free(w);
        if(rc||s.bad||s.left)return -2;
    }else if(blast(empty,NULL,push,&s,&n,(unsigned char**)&in)||n)return -3;
    return cap-s.room;
}
