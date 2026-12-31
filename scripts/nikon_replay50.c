/* Host-only re-execution of one sealed evaluator, never linked to QEMU.
 * Compile against the measured probe's iip_model.c; see check_nikon_source50.
 * Only W8 and the diagnostic tap have mutable local copies. */
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <setjmp.h>
#define STRIDE 3024
#define CY (STRIDE*1130)
#define AREA (CY+CY/2)
#define PLANE (1080*2880)
#define CHECK(x) do { if (!(x)) longjmp(failed, __LINE__); } while (0)
static jmp_buf failed;
static unsigned char *needed, *support;
static int writer, first;
static void use29(uint64_t a, int x, int y, int bpu)
{
    if (writer!=54) return;
    CHECK((bpu==1 || bpu==2) && a==0x4000000000ull+(1+bpu)*0x100000000ull);
    CHECK(x>=0 && x<1920/bpu && y>=0 && y<1088/bpu);
    memset(support+(bpu==2 ? 1920*1088 : 0)+1920*y+x*bpu,1,bpu);
}
static void footprint(int x, int y, int c)
{
    CHECK(x >= 0 && y >= 0 && x < (c ? 1007 : 2014) && y < (c ? 565 : 1130));
    if (c) memset(needed+CY+y*STRIDE+2*x,1,2);
    else needed[y*STRIDE+x]=1;
}
#include "observed50.c"

unsigned char direct47[2][1080][2880];
unsigned direct_generation, direct_target, direct_count;
static const unsigned char *cursor, *limit, *input;
static unsigned char *output;
static uint64_t base8, base2;
static int enabled, identical;
static unsigned row, diff[4], extra;
static uint64_t head(int field)
{
    uint64_t v;
    CHECK(limit-cursor >= 24);
    memcpy(&v,cursor+8*field,8);
    return v;
}
static const unsigned char *take(int k, uint64_t a, uint64_t n, int data)
{
    CHECK(head(0)==(unsigned)k && head(1)==a && head(2)==n);
    cursor+=24;
    const unsigned char *p=cursor;
    if (data) {
        CHECK(n <= (uint64_t)(limit-cursor));
        cursor+=n;
    }
    return p;
}
void access50(unsigned k, uint64_t a, const void *buf, size_t n)
{
    (void)buf;
    if (!enabled && writer==54 && head(0)=='W' && k=='H') {
        extra+=n;
        return;
    }
    take(k,a,n,0);
}
static void get(void *opaque, uint64_t a, void *b, size_t n)
{
    (void)opaque;
    const unsigned char *p=take('R',a,n,1);
    if (a < base8+AREA && a+n > base8) {
        CHECK(a>=base8 && a+n<=base8+AREA && writer==first);
        p=input+(a-base8);
    }
    memcpy(b,p,n);
}
static void put(void *opaque, uint64_t a, const void *src, size_t n)
{
    (void)opaque;
    if (writer==54) {
        unsigned yrows=1080, total=enabled ? 2160 : 1620;
        CHECK(row < total && n==(enabled ? 2880 : 1920));
        CHECK(a==base2+(row>=yrows ? 0x33b900 : 0)+(row%yrows)*2880);
        memcpy(output+row*2880,src,n);
        ++row;
        if (!enabled) return;
    }
    const unsigned char *p=take('W',a,n,1);
    if (identical) CHECK(!memcmp(p,src,n));
    for (size_t j=0;j<n;j++)
        diff[writer==49 ? 0 : writer-52]+=p[j]!=((const unsigned char *)src)[j];
}
int replay(const unsigned char *events, size_t len, const uint32_t *reg, const uint8_t *units,
           const uint32_t *slots, const uint8_t *y, const uint8_t *c, const uint8_t *pixels,
           const uint8_t *tap, unsigned gen, int use, int exact, uint8_t *dst, uint8_t *foot,
           unsigned *metrics, uint8_t *middle, uint8_t *filter)
{
    int error=setjmp(failed);
    if (error) return error;
    enabled=use; identical=exact; input=pixels; output=dst; needed=foot; support=filter;
    cursor=events; limit=events+len; base8=slots[8]; base2=slots[2];
    writer=0; row=extra=0;
    memset(diff,0,sizeof(diff)); memset(output,0,2*PLANE); memset(needed,0,AREA);
    memcpy(direct47,tap,sizeof(direct47));
    direct_generation=gen; direct_count=2160;
    IipEval *ev=iip_eval_new(reg,units,slots,(MipuMem){NULL,get,put});
    iip_eval_stream(ev,y,c,2014,1130);
    int ok[IIP_UNIT_OUTS]={0};
    IipOutPath paths[IIP_UNIT_OUTS];
    for (unsigned k=0;k<IIP_UNIT_OUTS;k++) {
        unsigned out=IIP_UNIT_OUT0+k;
        if (!units[out]) continue;
        take('T',out,0,0);
        ok[k]=!iip_out_trace(ev,out,&paths[k]);
    }
    CHECK(ok[49-IIP_UNIT_OUT0]==!(slots[3]&127));
    first=ok[49-IIP_UNIT_OUT0] ? 49 : 53;
    unsigned index=(first==53), expected[]={49,53,54,55};
    for (unsigned k=0;k<IIP_UNIT_OUTS;k++) {
        if (!ok[k]) continue;
        unsigned out=IIP_UNIT_OUT0+k;
        CHECK(index<4 && out==expected[index++]);
        writer=out;
        take('O',out,gen,0);
        direct_target=enabled ? gen : 0;
        IipOutPath p=paths[k];
        if (out==first) CHECK(!ev->done[0x14] && !ev->done[0x2d]);
        if (out==54) CHECK(ev->done[0x14]==(first==49) && ev->done[0x2d]==1);
        CHECK(!iip_out_run(ev,out,&p));
        CHECK(p.win==(out==49 ? 3 : out==53 ? 1 : out==54 ? 2 : 4));
        if (out==first) {
            CHECK(p.src_win==8 && !p.stream && ev->img[8].y==base8 && ev->img[8].c==base8+CY);
        }
        if (out==54) {
            unsigned nodes[]={0x2d,0x14};
            for (int j=0;j<2;j++) {
                IipImage im=ev->img[nodes[j]];
                CHECK(im.y>=EV_HOST && im.c>=EV_HOST);
                metrics[5+4*j]=im.w; metrics[6+4*j]=im.h;
                metrics[7+4*j]=(im.y-EV_HOST)/EV_SLOT; metrics[8+4*j]=(im.c-EV_HOST)/EV_SLOT;
            }
            CHECK(strstr(p.path, first==49 ? "14*" : "14<3d<2d*") && row==(enabled ? 2160 : 1620));
            IipImage im=ev->img[0x29];
            int slot=first==49 ? 6 : 4;
            CHECK(im.w==1920 && im.h==1080 && !im.full_c && im.y==EV_HOST+slot*EV_SLOT &&
                  im.c==EV_HOST+(slot+1)*EV_SLOT && ev->nbuf==slot+2);
            for (int j=0;j<2;j++) {
                size_t size=j ? 1036800 : 2073600;
                CHECK(ev->buf[slot+j].len==size);
                memcpy(middle+j*2073600,ev->buf[slot+j].p,size);
            }
            if (!enabled)
                for (unsigned r=0;r<2160;r++)
                    take('W',base2+(r>=1080 ? 0x33b900 : 0)+(r%1080)*2880,2880,1);
        }
    }
    CHECK(index==4 && cursor==limit);
    iip_eval_free(ev);
    memcpy(metrics,diff,sizeof(diff)); metrics[4]=extra;
    return 0;
}
