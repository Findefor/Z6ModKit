/* Volatile synthetic preview ABI only. Not a camera loader.
 * Diagnostic queue element is a VALUE, not a second reference to
 * the recyclable descriptor. No pixel pointer, count or free changes. */
#if !defined(Z6_SYNTHETIC_49) || (LANE != 170 && LANE != 162)
#error "QEMU fixture only"
#endif
typedef unsigned U;
#define V(a) (*(volatile U *)(a))
#if LANE == 170
#define F(a,b) (a)
#else
#define F(a,b) (b)
#endif
#define STATE ((volatile U *)0xd1010000u)
#define JOB F(0xc235f334u,0xc235c6f4u)
#define TAIL F(0x1034bf6fu,0x1034b04bu)
#define WAIT F(0x1035d3bfu,0x1035c467u)
#define MOVE F(0x1035d1e9u,0x1035c291u)
#define BARRIER() __asm__ volatile ("dmb sy" ::: "memory")

struct message { U seq, key, words[26]; };
struct fifo { U sent, got, fault, empty; struct message pending[4]; };
#define Q ((volatile struct fifo *)0xd1010100u)
static int active(void) {
    return STATE[0]==0x514c4142 && V(0xd100f000u)==1 && V(0xd100f814u);
}

__attribute__((section(".text.offer")))
U offer(U handle, U item) {
    if (active() && STATE[1]) {
        unsigned i=handle==F(0xc235e370u,0xc235b730u) ? 0 :
                   handle==F(0xc235ead0u,0xc235be90u) ? 1 : 2;
        if(i<2) {
            volatile struct fifo *q=Q+i;
            U n=q->sent;
            if (!item || n-q->got>=4 || V(handle+8)!=n-q->got) q->fault++;
            else {
                volatile struct message *m=q->pending+n%4;
                m->seq=n+1;
                m->key=item;
                for (U j=0;j<26;j++) m->words[j]=V(item+4*j);
                BARRIER();
                q->sent=n+1;
            }
        }
    }
    return ((U(*)(U,U))TAIL)(handle,item);
}

__attribute__((section(".text.receive")))
U receive(U dst,U item,U bytes) {
    if (active() && STATE[1] && bytes==104) {
        for(U i=0;i<2;i++) {
            U delta=dst-(JOB+(i?0x18:0x3f8));
            if(delta>=4*104 || delta%104) continue;
            volatile struct fifo *q=Q+i;
            U n=q->got;
            if(n==q->sent) { q->empty++; break; } /* native direct fill */
            volatile struct message *m=q->pending+n%4;
            if(m->seq!=n+1 || m->key!=item || q->fault) { q->fault++; break; }
            for(U j=0;j<26;j++) V(dst+4*j)=m->words[j];
            BARRIER();
            q->got=n+1;
            return dst;
        }
    }
    return ((U(*)(U,U,U))MOVE)(dst,item,bytes);
}

/* Read the Z6 II stream worker's own return. No completion or clock is
 * supplied by the host. Distinguish frame number, selected IIP and work. */
__attribute__((used,noinline))
static U complete(U event,U expected,U status,U timeout,U f,U work) {
    U result=((U(*)(U,U,U,U))WAIT)(event,expected,status,timeout);
    if(active() && f && work && V(work+12)==f && ((V(f+12)>>8)&255)==21) {
        U index=STATE[2], observed=V(status);
        volatile U *r=(volatile U*)0xd1011000u+16*(index%512);
        r[0]=index+1; r[1]=V(0x20100044); r[2]=f; r[3]=V(f+8);
        r[4]=observed; r[5]=expected; r[6]=result; r[7]=V(0x04266008);
        r[8]=V(0x20102048); r[9]=V(0x20102060); r[10]=work;
        r[11]=V(f+0xa0); r[12]=V(f+0x94); r[13]=V(f+0x144);
        r[14]=V(r[13]+0x46c); r[15]=V(r[13]+0xac);
        BARRIER();
        STATE[2]=index+1;
        BARRIER();
        /* Observe and freeze the previous slot while the next returned
         * wait is still current. Never run NEF/files in this worker. */
        if (STATE[3]==0x49495039) ((void(*)(U))0xd1004001u)(2);
    }
    return result;
}

__attribute__((section(".text.wait"),naked))
void wait49(void) {
    __asm__ volatile("push {r4,lr}\n push {r4,r6}\n str r6,[sp]\n str r4,[sp,#4]\n"
                     "bl complete\n add sp,#8\n pop {r4,pc}\n");
}

/* Adapt the upstream unconnected SIDE cadence decision, not its ABI.
 * The live Z6 II caller passes the work in r4. BODY and unrelated
 * previews still execute the untouched table decision. */
__attribute__((used,noinline))
static void side_list(U source,U target,U count,U pool,U f) {
    U table=F(0xc2ba8338u,0xc2ba818cu)+8*(7*5+5);
    if(active() && source==5 && target==6 && count==6 &&
       pool==F(0xc235e300u,0xc235b6c0u) && f && ((V(f+12)>>8)&255)==21) {
        U cfg=V(f+0x144);
        if(cfg && (V(cfg+0xac)&255)==5 && (V(cfg+0xd4)&255)==6 &&
           V(cfg+0x46c)==0x10000 && V(cfg+0xf0)==0x4380780 &&
           V(table)==1 && V(table+4)==1 && V(table+8)==24 && V(table+12)==0x7fffff){
            STATE[4]++;
            STATE[5]=f;
            STATE[6]=cfg;
            STATE[7]=pool;
            target=source;
        }
    }
    ((void(*)(U,U,U,U))F(0x10266479u,0x1026633du))(source,target,count,pool);
}
__attribute__((section(".text.side"),naked))
void cadence49(void) {
    __asm__ volatile("push {r4,lr}\n bl side_list\n pop {r4,pc}\n");
}
