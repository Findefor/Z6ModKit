#if !defined(NEF48_SYNTHETIC_GUEST) || (LANE != 170 && LANE != 162)
#error "Only for the isolated nef48 synthetic machine"
#endif
/* Volatile offline fixture, entry only on the synthetic machine. */
typedef unsigned U;
#define R(a) (*(volatile U*)(a))
#define MM(k) R(0x20100000u+(k))
#define S ((volatile U *)0xd100f800u)
#if LANE==170
#define F(a,b) (a)
#else
#define F(a,b) (b)
#endif
#define SYNC() __asm__ volatile ("dmb sy" ::: "memory")
static void copy(void *dst,const void *src,U n) {
    __asm__ volatile("1: ldmia %[a]!,{r3-r6,r8-r11}\n"
                     "stmia %[b]!,{r3-r6,r8-r11}\n"
                     "subs %[n],#32\nbne 1b\n"
                     :[a]"+r"(src),[b]"+r"(dst),[n]"+r"(n)::"r3","r4","r5","r6","r8","r9","r10","r11","cc","memory");
}

/* FHD25 offline fixture. No allocator, filesystem or interrupt replacement.
 * The only private areas are in the laboratory's synthetic RAM. */
enum { N=2880*1080, CAP=3u<<20, INPUT=0xd1800000, PACKET=0xd2000000,
       LOCK=0xc1809650, OK=0x42192c02, FAIL=0x42192c12,
       PAIR=1, COPY_ONLY=2, CODE_ONLY=3, CARD=4, BAD_UV=5, LOST=6, LIMIT=7 };
#define NOW R(0x04266008)
#define STATE ((volatile U *)0xd1007000)
#define DESC ((volatile U *)0xd100e000)
#define REQUEST ((volatile U *)0xd100e100)
#define CALL1(a,b,x) ((U(*)(U))F(a,b))(x)
#define BARRIER() __asm__ volatile ("dmb sy" ::: "memory")

static U signature(U addr) {
    U h=2166136261u;
    for(U i=0;;i+=31){
        U b=addr+2880*(i<1080?i:1079);
        U v=((R(b)*16777619u^R(b+1440))*16777619u)^R(b+2876);
        if(i>=1080) return h^v;
        h=(h^v)*16777619u;
    }
}

static void result(U code,U cookie) {
    if(STATE[12]==LOST && !(cookie&1)) { STATE[13]=code; return; }
    if(code!=OK && code!=FAIL) return;
    if(STATE[8]!=cookie || STATE[9]) { STATE[11]++; return; }
    STATE[10]=NOW;
    BARRIER();
    STATE[9]=code;
}

static void clean(U p, U n) {
    ((void(*)(U,U))F(0x1034bdad,0x1034ae89))(p,n);
}

static U job(U src,U dst,U cookie,volatile U *q,U mode) {
    volatile U *d=DESC,*r=REQUEST;
    U limit = mode==LIMIT && !(cookie&1) ? 4096 : CAP;
    for(U i=0;i<27;i++) d[i]=0;
    for(U i=0;i<7;i++) r[i]=0;
    d[0]=0x20001;d[1]=1920;d[2]=1080;d[4]=17;d[5]=512;
    d[6]=F(0x119c64ac,0x119adb64);
    d[7]=F(0x119c659c,0x119adc54);
    if(mode==BAD_UV && !(cookie&1)) {
        for(U i=0;i<15;i++) R(0xd100e200+4*i)=0;
        d[7]=0xd100e200;
    }
    d[8]=limit;d[16]=src;d[17]=2880;d[18]=dst;d[19]=2880;d[20]=0x05040017;
    r[3]=(U)result;r[4]=0x42192c42;r[5]=(U)d;r[6]=cookie;
    U before[8];
    for(U i=0;i<8;i++){
        before[i]=R(dst-32+4*i);
        R(dst+4*i)=cookie^0xdeadca11;
        R(dst+limit+4*i)=cookie^0x7890abcf;
    }
    q[0]=cookie;q[1]=src;q[2]=dst;q[3]=NOW;q[4]=R(F(0xc1d52d54,0xc1d502d4));
    if((int)q[4]<=0) return 0;
    STATE[12]=mode;STATE[8]=cookie;STATE[9]=STATE[10]=0;
    BARRIER();
    if(!((int(*)(U,U))F(0x1035d1d7,0x1035c27f))(LOCK,0)) return 0;
    q[5]=NOW;
    CALL1(0x103b7bc1,0x103b6e65,(U)r);
    CALL1(0x1035d1bb,0x1035c263,LOCK);
    while(!STATE[9] && NOW-q[5]<4800000u) CALL1(0x103dec95,0x103dddbd,1);
    BARRIER();
    q[6]=STATE[10];q[7]=STATE[9];q[8]=NOW;
    for(U i=0;i<5;i++) q[9+i]=d[22+i];
    U changed=0,broken=0;
    for(U i=0;i<8;i++){
        changed |= R(dst+4*i) != (cookie^0xdeadca11);
        broken |= R(dst-32+4*i)!=before[i] || R(dst+limit+4*i)!=(cookie^0x7890abcf);
    }
    q[14]=changed;q[15]=broken;
    /* A stale result count can survive an error. Neither a count nor the
       interrupt alone authorizes publication. Equality at the limit is
       ambiguous and is quarantined, never silently accepted. */
    if(q[7]!=OK || STATE[11] || !changed || broken || q[9] || q[10] ||
       q[12]<518400 || q[12]>=limit) return 0;
    return q[12];
}

static void finish(U cause) {
    S[6]=0;
    STATE[3]=cause;
    if(STATE[4]){
        STATE[5]=CALL1(0x105c1749,0x105b7ab9,STATE[6]);
        STATE[7]=NOW;
    }
    SYNC();
}

static void pad(U a,U b) {
    while(a<b) *(volatile unsigned char *)a++=0;
}

/* Mode and requested segment length are signalled by the test bench,
 * never by a movie REC command. No retry across a missing turn. */
__attribute__((section(".text.entry")))
void frame(U command) {
    U mode=command>>8, limit=command&255;
    if(!limit || limit>100 || !mode || mode>LIMIT || R(0xd100f000)!=1 || STATE[3]) return;
    S[6]=command;
    U tick=MM(0x44), k=STATE[1];
    if(k && tick==STATE[2]) return;
    volatile U *r=STATE+64*(k+1);
    STATE[0]=command;
    r[0]=k+1;r[1]=tick;r[2]=MM(0x2048);r[3]=MM(0x2060);r[4]=NOW;
    if(k && tick!=STATE[2]+1) {finish(2);return;}
    STATE[2]=tick;
    U a=r[2],w8=r[3],delta=MM(0x4a8);
    if(mode!=PAIR) {
        if(w8<0x80000000 || w8>=0xf1000000 || (w8&127)) {finish(3);return;}
        if(a<0xeaa20000 || a>=0xed0eac00 || (a-0xeaa20000)%0x677200) {finish(4);return;}
        if(delta!=0x33b900 || (MM(0x490)&131071)!=2880 || (MM(0x494)&131071)!=2880 ||
           (MM(0x4a0)&0x3fff7fff)!=0x4380780 || !(MM(0x480)&1)) {finish(5);return;}
        r[5]=NOW;
        copy((void*)INPUT,(void*)a,N); SYNC(); r[6]=NOW;
        copy((void*)(INPUT+N),(void*)(a+delta),N); SYNC(); r[7]=NOW;
        r[8]=MM(0x44);r[9]=MM(0x2048);
        if(r[8]!=tick || r[9]!=a) {finish(6);return;}
    }
    r[10]=signature(INPUT);r[11]=signature(INPUT+N);
    clean(INPUT,2*N);
    r[12]=NOW;
    if(mode!=COPY_ONLY) {
        U y=job(INPUT,PACKET+64,2*k+1,r+24,mode);
        if(!y){finish(7);return;}
        U off=(64+y+63)&~63u;
        U uv=job(INPUT+N,PACKET+off,2*k+2,r+40,mode);
        if(!uv){finish(8);return;}
        U span=(off+uv+4095)&~4095u;
        volatile U *p=(volatile U*)PACKET;
        p[0]=0x38434c4e;p[1]=span;p[2]=k+1;p[3]=r[4]/48000;
        p[4]=1920;p[5]=1080;p[6]=25;p[7]=1;
        p[8]=y;p[9]=uv;p[10]=off;p[11]=(r[30]-r[29])/48000;
        p[12]=(r[46]-r[45])/48000;p[13]=(NOW-r[4])/48000;
        p[14]=r[10];p[15]=r[11];
        pad(PACKET+64+y,PACKET+off);pad(PACKET+off+uv,PACKET+span);
        r[13]=span;r[14]=NOW;
        clean(PACKET,span);
        if(mode==CARD) {
            r[15]=NOW;
            if(!k) {
                char *name=(char*)0xd100fc00;
                const char *path="A:\\PREVIEW.NLC";
                for(U j=0;j<sizeof("A:\\PREVIEW.NLC");j++) name[j]=path[j];
                int fd=((int(*)(char*,U,U))F(0x105c1717,0x105b7a87))(name,0x302,0x20);
                if(fd<0) {finish(9);return;}
                STATE[4]=1;STATE[6]=fd;
            }
            U n=0;
            r[16]=NOW;
            int rc=((int(*)(U,U,U,U*))F(0x105c181b,0x105b7b8b))(STATE[6],PACKET,span,&n);
            r[17]=NOW;r[18]=rc;r[19]=n;
            if(rc || n!=span) {finish(10);return;}
        }
    }
    r[20]=NOW;r[21]=MM(0x44);STATE[1]=++k;
    if(mode==PAIR) {
        /* Only the archived service control. Quarantine the good packet
           before the three destructive UV faults. No file in this arm. */
        copy((void*)0xd2800000,(void*)PACKET,r[13]);
        for(U j=1;j<=3;j++) {
            U fault=j==1?BAD_UV:j==2?LIMIT:LOST;
            volatile U *z=STATE+64*(j+1);
            z[0]=fault;
            U y=job(INPUT,PACKET+64,2*j+1,z+24,fault);
            if(!y){finish(11);return;}
            U uv=job(INPUT+N,PACKET+((64+y+63)&~63u),2*j+2,z+40,fault);
            z[1]=uv;
            if(uv){finish(12);return;}
        }
    }
    if(k==limit) finish(1);
}
