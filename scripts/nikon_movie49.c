/* Volatile Z6 II guest. Inputs: genuine menu commits, Nikon movie-button
 * dispatches, original wait results. No target firmware image.
 * Marked regions are filled only in scratch by nikon_movie49.py, from the
 * supplied MIT movie_nlog revision or our existing synthetic transports. */
#if !defined(NEF48_SYNTHETIC_GUEST) || !defined(Z6_SYNTHETIC_49)
#error isolated QEMU only
#endif
/*@transport*/
/*@menu*/
typedef U u32;
#define WORD(a) R(a)
enum { WIDTH=1920, HEIGHT=1080, PITCH=2880, PLANE=N, JOBS=4, BUFFERS=4, MAX_SLOTS=6,
       BASE=0xeaa20000u, LIMIT_BYTES=CAP, ALIGNMENT=4096, SPACE=2*CAP+4096, SOURCE_MS=100, NLC_FPS=25 };
static const struct shape { U gap,slots; } hd={0x33b900,6}, *layout=&hd;
/*@state*/
/*@types*/
/*@fields*/
static struct storage { U data; } packets[BUFFERS];
static U encoder_pending;
#define AUX ((volatile U *)0xd1010000u)
#define LOG ((volatile U *)0xd1020000u)
#define BUTTON VA(0xc1819614u,0xc18193b4u)
#define ORIG VA(0x1024736fu,0x10247233u)
#define BUTTON_FN R(BUTTON+0x7c)
static volatile U *out;
static U counter, wr, clip_id, last_seq, last_iip, prev_wait;
static U tick(void) { return NOW/48000; }
static int bound(void) {
    return LIVE==1 && JOB==1 && !PHASE && (MM(0x490)&131071)==PITCH &&
        (MM(0x494)&131071)==PITCH && (MM(0x4a0)&0x3fff7fff)==0x4380780 &&
        MM(0x4a8)==hd.gap && (MM(0x480)&1);
}
/*@slot*/
/*@signature*/
static U check_banks(void) {
    for(U i=0;i<8;i++){
        U y=MM(0x2208+64*i);
        if(slot(y)>=hd.slots) return i+1;
    }
    return 0;
}
static U valid_w8(U w){return w>=0x80000000 && w<0xf1000000 && !(w&127);}

static U indicator(void) {
    if(!LIVE) return 0;
    if(session==RUNNING && !stop_reason) return 2;
    return session || failed || !bound() ? 3 : 1;
}
static void mark(U kind) {
    if(LOG[0]>=256) return;
    volatile U *z=LOG+16+16*LOG[0];
    z[0]=kind;z[1]=NOW;z[2]=session;z[3]=stage;z[4]=stop_reason;z[5]=indicator();
    z[6]=MM(0x44);z[7]=AUX[2];z[8]=issued;z[9]=taken;z[10]=produced;z[11]=consumed;
    z[12]=clip_id;z[13]=seen_count;z[14]=clip.io_error;z[15]=stable;
    SYNC(); LOG[0]++;
}
static U button(U row,U data,U x,U y) {
    if(row!=BUTTON || !data || !LIVE || *(volatile B*)data || *((volatile B*)data+1)!=1)
        return ((U(*)(U,U,U,U))ORIG)(row,data,x,y);
    mark(10);
    if(bound()){
/*@control*/
    }
    mark(11);
    return 0;
}
static int plugin_switch(U desired){
    if(session || encoder_pending) return 0;
    if (desired && !LIVE) {
        LOG[1]=BUTTON_FN;
        if(BUTTON_FN!=ORIG) return 0;
        AUX[0]=0x514c4142;
        AUX[1]=VALUE_QUEUE;
        AUX[3]=0x49495039;
        stage=WARM;
        range_active=1;
        BUTTON_FN=(U)button;
        S[6]=1;
    } else if(!desired && LIVE) {
        if(BUTTON_FN!=(U)button) return 0;
        AUX[3]=0;
        BUTTON_FN=ORIG;
        S[6]=0;
        range_active=stage=0;
    }
    LOG[2]=BUTTON_FN;
    SYNC();
    return 1;
}

__attribute__((section(".callback"),noinline))
static void plane_copy(void *dst, const void *src) {
    /* 9720 groups, 8 transfers of 10 words. No clock or DMA emulation.
     * Register-preserving function; no SIMD state required. */
    _Static_assert(N%320==0, "whole copy groups only");
    U left=N;
    __asm__ volatile ("1:\n .rept 8\n"
                      "ldmia %[a]!,{r3-r12}\n"
                      "stmia %[b]!,{r3-r12}\n"
                      ".endr\n"
                      "subs %[n],#320\n"
                      "bne 1b\n"
                      :[a]"+r"(src),[b]"+r"(dst),[n]"+r"(left)::
                      "r3","r4","r5","r6","r7","r8","r9","r10","r11","r12","cc","memory");
}
__attribute__((section(".callback"),noinline))
static U copy_planes(const struct sample *s,U dst,U start){
    (void)start;
    out[5]=NOW;
    plane_copy((void*)dst,(void*)s->y); SYNC();out[6]=NOW;
    plane_copy((void*)(dst+N),(void*)s->uv); SYNC();out[7]=NOW;
    out[8]=MM(0x44);out[9]=MM(0x2048);
    if(out[8]!=out[1] || out[9]!=out[2]) return CHANGED;
    out[10]=signature(dst);out[11]=signature(dst+N);
    clean(dst,2*N);
    out[12]=NOW;
    return 0;
}
/*@copy*/
static U encode_plane(U plane,U dst,U *bytes,U *ms){
    volatile U *q=out+24+16*plane;
    encoder_pending=1;
    U n=job(INPUT+plane*N,dst,2*counter+plane+1,q,CARD);
    if(!n) return ENCODER;
    encoder_pending=0;
    *bytes=n;
    *ms=(q[6]-q[5])/48000;
    return 0;
}
static void cache_blocks(U address,U size,U clean_it){ if(clean_it) clean(address,size); }
static void pad(U a,U b){while(a<b) *(volatile B*)a++=0;}
/*@encode*/
static int close_part(struct part *part){
    if(part->fd<0)return 1;
    U status=CALL1(0x105c1749,0x105b7ab9,part->fd);
    part->fd=-1;
    LOG[3]=status;
    mark(21);
    return !status;
}
static int open_part(void){
    if(next_file>=99) return 0;
    char *name=(char*)(0xd1040000u+32*next_file);
    const char *path="A:\\Z6NL000.NLC";
    for(U i=0;i<sizeof("A:\\Z6NL000.NLC");i++) name[i]=path[i];
    name[8]='0'+next_file/10; name[9]='0'+next_file%10;
    ++next_file;
    int fd=((int(*)(char*,U,U))F(0x105c1717,0x105b7a87))(name,0x302,0x20);
    if(fd<0) return 0;
    current.fd=fd;current.first=clip.frames;current.bytes=0;
    mark(20);
    return 1;
}
static int append_block(struct part *part,const void *data,U span){
    U actual=0;
    out[13]=span;out[14]=NOW;out[15]=NOW;
    if(part->fd<0 && !open_part()) return 0;
    out[16]=NOW;
    U status=((U(*)(U,U,U,U*))F(0x105c181b,0x105b7b8b))(part->fd,(U)data,span,&actual);
    out[17]=NOW;out[18]=status;out[19]=actual;
    if(actual<=span) part->bytes+=actual;
    return !status && actual==span;
}
/*@write*/
static void begin_recording(void) {
    issued=taken=produced=consumed=seen_count=0;
    clip.frames=clip.io_error=0;
    ++clip_id;
    clip.capacity=CAPACITY;
    file_cap=SPLIT_LIMIT;
    for(U j=0;j<BUFFERS;j++) packets[j].data=PACKET+0x700000u*j;
    if(clip.capacity<2) {stop_stream(BACKLOG);publish(&session,FLUSH);mark(31);return;}
    publish(&last_activity,tick());
    publish(&session,RUNNING);
    publish(&stage,PACK);
    mark(12);
}
/*@packet*/
/*@capture*/
/* Video only: no audio payloads generated. */
static int finish_pcm(void){ return 1; }
static int service_pcm(int wait){ (void)wait;return 1; }
static void update_timer(void){ clip.elapsed_ms=clip.frames*40; }
static void restore_timer(void){}
static void release_buffers(void){ clip.capacity=0; }
/*@finish*/
static void observe(U seq,U y){
    U uv=y+hd.gap,index=slot(y),now=tick();
/*@pending*/
}

static void drain(void){
    stage=DRAIN;
    if(session==RUNNING) capture_step();
    card_step();
    if(session==OFF) {
        stage=READY; mark(22);
        stage=WARM; stable=0;
    }
}

static U frozen, freezing;

static void service_packet(void){
    if (load(&freezing)) return;
    if (session==FLUSH || (stop_reason && session!=OFF)) {
        publish(&frozen,0);
        drain();
        return;
    }
    if (!load(&frozen)) return;
    capture_step();
    card_step();
    out[20]=NOW;out[21]=MM(0x44);
    /* A user STOP racing the second plane does not undo a physical
     * write. Count it once if consumption really completed, then flush.
     * Always release the private request before returning to OFF. */
    if(consumed==produced && consumed==taken && consumed && !clip.io_error){
        counter++;LOG[7]=counter;
        mark(14);
    } else mark(33);
    publish(&frozen,0);
    if(stop_reason) drain();
}

/* Enter on the returned Z6 II wait. The selector only runs the
 * packet and file workers, never chooses a source or a job. */
__attribute__((section(".entry49")))
void frame(U service) {
    if(!LIVE) return;
    if(service==1){
        S[6]=1;
        service_packet();
        return;
    }
    if(service!=2 || (session!=OFF && stop_reason)) return;
    LOG[4]++;
    if(session==OPENING) card_step();
    if(session==FLUSH || (stop_reason && session!=OFF)) return;
    U n=AUX[2];
    if(!n || prev_wait==n || !bound()) return;
    const volatile U *r=(volatile U*)0xd1011000u+16*((n-1)%512);
    U iip=r[1], seq=r[3], y=r[8], w=r[9];
    prev_wait=n;
    U banks=check_banks();
    U bad=(r[0]!=n || r[6]!=1 || r[5]!=0x80800000 || (r[4]&r[5])!=0x00800000) ? NO_WAIT :
        (r[14]&0xffffff)!=0x10000 || (r[15]&255)!=5 ? CURVES :
        banks || slot(y)>=hd.slots ? BANKS :
        !valid_w8(w) || iip!=MM(0x44) || y!=MM(0x2048) ? CHANGED :
        last_iip && (iip!=last_iip+1 || seq!=last_seq+1) ? RESTART : 0;
    last_iip=iip;last_seq=seq;
    LOG[5]=bad; LOG[6]=banks;
    if(session==OFF){
        if(bad) stable=0;
        else if(stable<24) stable++;
        return;
    }
    if(bad) {stop_stream(bad);mark(30);return;}
    if(load(&frozen) || load(&freezing)){stop_stream(BACKLOG);mark(31);return;}
    if(stage==PACK) {stage=EXPOSE;mark(13);}
    submitted[slot(y)]=seq;
    observe(seq,y);
    if(stop_reason){ mark(32);return; }
    if(taken<issued) {
        if(counter>=100){stop_stream(BACKLOG);mark(31);return;}
        publish(&freezing,1);
        out=STATE+64*(counter+1);
        out[0]=counter+1;out[1]=iip;out[2]=y;out[3]=w;out[4]=NOW;
        out[22]=clip_id;out[23]=n;out[56]=seq;out[57]=jobs[taken%JOBS].request;
        out[58]=jobs[taken%JOBS].y;out[59]=jobs[taken%JOBS].tick;
        out[60]=(U)packet_at(produced);
        U error=copy_frame(&jobs[taken%JOBS]);
        if(error){ stop_stream(error);mark(33); }
        else publish(&frozen,1);
        publish(&freezing,0);
    }
}
