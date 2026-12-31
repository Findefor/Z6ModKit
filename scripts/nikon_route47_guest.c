#if !defined(ROUTE47_SYNTHETIC_GUEST) || (LANE != 170 && LANE != 162)
#error "Only for the isolated route47 synthetic machine"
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
__attribute__((section(".text.entry")))
void frame(U k) {
    if ((k!=25 && k!=100) || R(0xd100f000u)!=1) return;
    U limit=k;
    S[6]=limit;
    U w8=MM(0x2060);
    U tick=MM(0x44);
    if(tick==S[8]) return;
    S[8]=tick;
    if(!S[9]) S[9]=tick;
    if(w8<0x80000000 || w8>=0xf1000000 || (w8&127)){
        S[10]++;return;
    }
    k=1+S[7];
    if(k>limit) {S[6]=0;return;}
    volatile U *r=(volatile U*)0xd1007000u + 32*k;
    r[19]=w8;
    U a=MM(0x2048), delta=MM(0x4a8);
    r[0]=1;r[1]=MM(0x44);r[2]=a;r[3]=delta;r[4]=MM(0x490);r[5]=MM(0x494);
    r[6]=MM(0x4a0);r[7]=MM(0x480);r[8]=MM(0x204c);
    U n=2880*1080;
    U *buf=(U*)0xd1800000;
    /* Refuse aliases, not just misalignment. Do not repair an address.
     * Gate the observed six-slot interval, not a physical memory map. */
#ifdef ROUTE47_ALIGNMENT_CONTROL
    U side = a>=0x80000000 && a<0xf1000000 && !(a&127);
#else
    U side = a>=0xeaa20000 && a<0xed0eac00 && (a-0xeaa20000)%0x677200==0;
#endif
    if(side && delta==0x33b900 &&
       (r[4]&131071)==2880 && (r[5]&131071)==2880 &&
       (r[6]&0x3fff7fff)==0x4380780 && (r[7]&1)){
        copy(buf,(void*)a,n);
        copy(buf+n/4,(void*)(a+delta),n);
        SYNC();r[9]=MM(0x44);r[10]=MM(0x2048);r[11]=n;
    }else{
        S[11]++;return;
    }
    char *name=(char*)0xd100fc00;
    const char *path="A:\\FRAME001.BIN";
    for(U j=0;j<16;j++) name[j]=path[j];
    name[8]='0'+k/100;name[9]='0'+(k/10)%10;name[10]='0'+k%10;
    SYNC();r[0]=2;
    ((void(*)(void*,U))F(0x1034bdad,0x1034ae89))(buf,n*2);
    r[0]=3;
    int fd=((int(*)(char*,U,U))F(0x105c1717,0x105b7a87))(name,0x302,0x20);
    r[12]=fd;r[0]=4;
    if(fd<0){S[6]=0;return;}
    for(U i=0;i<2;i++){
        U actual=0;
        int ret=((int(*)(int,U*,U,U*))F(0x105c181b,0x105b7b8b))(fd,buf+i*(n/4),n,&actual);
        r[13+i*2]=ret;r[14+i*2]=actual;
        r[0]=5+i;
        if(ret<0||actual!=n) break;
    }
    r[17]=((int(*)(int))F(0x105c1749,0x105b7ab9))(fd);
    r[18]=MM(0x44);r[0]=7;S[7]=k;if(k==limit || r[14]!=n || r[16]!=n || r[17])S[6]=0;SYNC();
}
