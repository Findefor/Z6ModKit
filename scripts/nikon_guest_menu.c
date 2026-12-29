/* Offline guest only. A RAM-only option; not an update or a flash layout. */
typedef unsigned U;
typedef unsigned char B;
typedef struct { U event, fn, predicate, destination; } Entry;

#if LANE == 170
#define VA(a,b) (a)
#elif LANE == 162
#define VA(a,b) (b)
#else
#error "verified lanes only"
#endif
#define LIVE (*(volatile B *)0xd100f000u)
#define PHASE (*(volatile B *)VA(0xc1868a82u,0xc1868602u))
#define JOB (*(volatile U *)VA(0xc23780ccu,0xc237544cu))
#define TRACE ((volatile U *)0xd100f004u)
#define PTR(x) ((U *)(x))
#define FN(a,b,ret,...) ((ret (*)(__VA_ARGS__))VA(a,b))
#define SLOT 294u
#define STAY VA(0x435,0x42c)
#define BACK (STAY+1)
#define barrier() __asm__ volatile ("dmb sy" ::: "memory")

static U rows[30][7], maps[30], callbacks[5], header[6], caption[24], options[2];
static Entry parent[55], child[2][14];

static U *page(U id) {
    return FN(0x10620ccf,0x1062118f,U *,U,U)(2,id);
}

static void copy(U *dst,const U *src,U count) {
    while (count--) *dst++ = *src++;
}

/* Append-only witness in guest RAM, sampled at the *same* pauses as the panel. */
static void event(U kind,U arg,U before) {
    U n = TRACE[0];
    if (n >= 48) return;
    volatile U *r = TRACE+1+7*n;
    r[0]=kind; r[1]=arg; r[2]=before; r[3]=LIVE; r[4]=PHASE; r[5]=JOB; r[6]=rows[0][5];
    barrier();
    TRACE[0]=n+1;
}

static void refresh(void) {
    U value=LIVE==1 ? 0xd2 : 0xd1;
    rows[0][5]=value;
    U list=page(0xfd)[9];
    if (!list || !FN(0x106378a3,0x1063bdcb,U,U,U,U)(list,0,0)) return;
    U widget=FN(0x106378c1,0x1063bde9,U,U,U,U)(list,0,0);
    if (!widget) return;
    void (*set)(U,U)=FN(0x10639421,0x1063d949,void,U,U);
    set(widget,0);
    set(widget,value);
}

static U commit(U desired,U key) {
    U old=LIVE;
    if (key!=0x27e || PHASE || JOB || old>1) {
        event(6,key,old);
        return 1;
    }
    LIVE=(B)desired;
    barrier();
    if (LIVE!=desired || PHASE || JOB) {
        LIVE=(B)old;
        barrier();
        refresh();
        event(7,key,old);
        return 1;
    }
    refresh();
    event(4,key,old);
    return 0;
}

static U on(U a,U b) { (void)a; return commit(1,b); }
static U off(U a,U b) { (void)a; return commit(0,b); }
static U cancel(U a,U b) { (void)a; event(5,b,LIVE); return 0; }

static U open_option(U a,U b) {
    (void)a;
    if (JOB || PHASE) { event(6,b,LIVE); return 1; }
    event(2,b,LIVE);
    FN(0x1063dd8b,0x106422a9,void,U,U)(2,0);
    return 0;
}

static void select_committed(U *p) {
    U row=PTR(header[3])[LIVE==1 ? 6 : 13];
    event(3,row,LIVE);
    if (FN(0x1063f18f,0x106436a7,U,void)()!=1)
        FN(0x1063bb9b,0x106400bf,void,U *,U)(p,row);
    FN(0x1063de25,0x10642341,void,U *,U,U)(p,row,1);
}

static U available(void) { return !JOB && !PHASE; }

static U prepare(void) {
    U *slot=page(0), *movie=page(0xfd), *source=page(0x135), *bar=page(1);
    if (!slot || !movie || !source || !bar || bar[0]!=0x10002 ||
        movie[0]!=0xfd0002 || source[0]!=0x1350002) return 11;
    for (U j=0;j<11;j++) if (slot[j]) return 12;
    U *root=PTR(movie[10]);
    if (movie[10]!=VA(0xc18526cc,0xc1852270) || root[5]!=0x8001d ||
        source[10]!=VA(0xc1852c0c,0xc18527b0) || movie[9]) return 13;
    copy(header,PTR(source[10]),6);
    if (header[5]!=0x20002 || PTR(header[3])[0]!=0x6c7 || PTR(header[3])[7]!=0x6c8) return 14;
    copy(callbacks,PTR(source[4]),5);
    callbacks[0]=(U)select_committed;
    callbacks[3]=(U)available;
    for (U i=0;i<2;i++) {
        Entry *src=(Entry *)PTR(header[4])[i];
        if (src[13].event!=0x31b) return 15;
        for (U j=0;j<14;j++) {
            Entry *dst=&child[i][j];
            *dst=src[j];
            if (dst->event==0x27e) {
                dst->fn=(U)(i ? off : on);
            } else if (dst->event==0x258) {
                dst->fn=0; dst->destination=STAY;
            } else if (dst->event==0x257 || dst->event==0x272) {
                dst->fn=(U)cancel;
            }
        }
        options[i]=(U)child[i];
    }
    header[2]=(U)caption;
    header[4]=(U)options;
    /* Prepend without repurposing any original row ID, map or property. */
    copy(rows[1],PTR(root[3]),29*7);
    copy(maps+1,PTR(root[4]),29);
    copy(rows[0],rows[15],7);
    if (rows[0][0]!=0x6c6) return 16;
    Entry *events=(Entry *)maps[15];
    if (events[54].event!=0x31b) return 17;
    for (U j=0;j<55;j++) {
        Entry *dst=parent+j;
        *dst=events[j];
        if (dst->destination==0x135) {
            dst->fn=(U)open_option;
            dst->destination=STAY;
        }
        if (dst->event==0x149) dst->fn=events[12].fn;
    }
    rows[0][0]=SLOT; rows[0][4]=0x1201; rows[0][5]=0xd1; rows[0][6]=0x7800;
    maps[0]=(U)parent;
    FN(0x10639c5b,0x1063e183,void,const char *,U,U)("Internal N-Log",SLOT,0);
    slot[1]=(U)bar;
    slot[4]=(U)callbacks;
    slot[10]=(U)header;
    barrier();
    slot[0]=2;
    root[3]=(U)rows; root[4]=(U)maps;
    barrier();
    root[5]=0x8001e;
    return 0;
}

__attribute__((section(".text.entry")))
void menu45_init(void) {
    if (TRACE[0] || LIVE) return;
    U result=prepare();
    event(1,result,LIVE);
}
