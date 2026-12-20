#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdint.h>
#include <signal.h>
#include <stdatomic.h>
#include <sys/resource.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void fail(const char *s) { perror(s); exit(1); }
static double now_ms(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) fail("clock_gettime");
    return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}
static double cpu_ms(void) {
    struct rusage own, children;
    if (getrusage(RUSAGE_SELF,&own) || getrusage(RUSAGE_CHILDREN,&children)) fail("getrusage");
    return (own.ru_utime.tv_sec + own.ru_stime.tv_sec + children.ru_utime.tv_sec + children.ru_stime.tv_sec)*1000.0
         + (own.ru_utime.tv_usec + own.ru_stime.tv_usec + children.ru_utime.tv_usec + children.ru_stime.tv_usec)/1000.0;
}
static void wait_sem(sem_t *s) { while(sem_wait(s)) { if(errno!=EINTR) fail("sem_wait"); } }
static void post_sem(sem_t *s) { if(sem_post(s)) fail("sem_post"); }
static void sleep_ms(long ms) {
    struct timespec delay={ms/1000,(ms%1000)*1000000};
    while(nanosleep(&delay,&delay)) { if(errno!=EINTR) fail("nanosleep"); }
}
static void report(unsigned long work, unsigned long calls, double wall, double cpu) {
    printf("{\"work\":%lu,\"calls\":%lu,\"elapsed_ms\":%.6f,\"cpu_ms\":%.6f,\"verified\":true}\n",work,calls,wall,cpu);
}
static void write_all(int fd, const void *data, size_t len, unsigned long *calls) {
    const char *p = data;
    while (len) {
        ssize_t n = write(fd, p, len);
        if (calls) ++*calls;
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) fail("write");
        p += n; len -= (size_t)n;
    }
}
static size_t read_all(int fd, void *data, size_t len) {
    size_t got = 0;
    while (got < len) {
        ssize_t n = read(fd, (char *)data + got, len - got);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) fail("read");
        if (!n) break;
        got += (size_t)n;
    }
    return got;
}
static void close_fd(int fd) { if (close(fd)) fail("close"); }
static void wait_child(pid_t pid) {
    int status; pid_t r;
    do { r = waitpid(pid, &status, 0); } while (r < 0 && errno == EINTR);
    if (r < 0) fail("waitpid");
    if (!WIFEXITED(status) || WEXITSTATUS(status)) { fprintf(stderr, "Child failed\n"); exit(1); }
}
static int temp_fd(void) {
    char name[] = "/tmp/cybershield-io-XXXXXX";
    int fd = mkstemp(name);
    if (fd < 0) fail("mkstemp");
    if (unlink(name)) fail("unlink");
    return fd;
}
static void process_demo(void) {
    printf("Parent PID: %ld\n", (long)getpid()); fflush(stdout);
    pid_t pid = fork();
    if (pid < 0) fail("fork");
    if (!pid) {
        char *const args[] = {"echo", "Child replaced by /bin/echo through execve", NULL};
        char *const env[] = {NULL};
        execve("/bin/echo", args, env); perror("execve"); _exit(127);
    }
    printf("Child PID: %ld\n", (long)pid);
    wait_child(pid);
    puts("Parent reaped child successfully.");
}
static void file_demo(void) {
    int fd = temp_fd();
    const char msg[] = "CyberShield: file descriptor I/O";
    char data[sizeof(msg)] = {0};
    write_all(fd, msg, sizeof(msg), NULL);
    if (lseek(fd, 0, SEEK_SET) < 0) fail("lseek");
    if (read_all(fd, data, sizeof(data)) != sizeof(data)) fail("short read");
    close_fd(fd); printf("Read back: %s\n", data);
}
static void memory_demo(void) {
    int fd = temp_fd();
    const size_t n = 4096;
    if (ftruncate(fd, (off_t)n)) fail("ftruncate");
    char *p = mmap(NULL, n, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) fail("mmap");
    strcpy(p, "CyberShield mapped 4096 bytes");
    if (msync(p, n, MS_SYNC)) fail("msync");
    printf("Mapped region: %p\n%s\n", (void*)p, p);
    if (munmap(p, n)) fail("munmap");
    close_fd(fd);
}
static void pipe_demo(void) {
    int fds[2];
    if (pipe(fds)) fail("pipe");
    pid_t pid = fork(); if (pid < 0) fail("fork");
    const char msg[] = "Message sent via anonymous pipe";
    if (!pid) {
        close_fd(fds[1]); char data[sizeof(msg)] = {0};
        if (read_all(fds[0], data, sizeof(data)) != sizeof(data)) _exit(1);
        printf("Child received: %s\n", data); fflush(stdout);
        close_fd(fds[0]); _exit(0);
    }
    close_fd(fds[0]); write_all(fds[1], msg, sizeof(msg), NULL);
    close_fd(fds[1]); wait_child(pid);
}
static sem_t ready, done;
static void *worker(void *arg) {
    (void)arg;
    while (sem_wait(&ready)) { if (errno != EINTR) fail("sem_wait"); }
    puts("Worker acquired semaphore and entered controlled section.");
    if (sem_post(&done)) fail("sem_post");
    return NULL;
}
static void sync_demo(void) {
    pthread_t tid;
    if (sem_init(&ready, 0, 0) || sem_init(&done, 0, 0)) fail("sem_init");
    int err = pthread_create(&tid, NULL, worker, NULL);
    if (err) { errno = err; fail("pthread_create"); }
    struct timespec pause = {0, 50000000}; nanosleep(&pause,NULL);
    puts("Main releases waiting worker.");
    if (sem_post(&ready)) fail("sem_post");
    while (sem_wait(&done)) { if (errno != EINTR) fail("sem_wait"); }
    err = pthread_join(tid, NULL);
    if(err) { errno=err; fail("pthread_join"); }
    sem_destroy(&ready); sem_destroy(&done);
}
static void io_bench(size_t chunk, int ipc) {
    enum { TOTAL = 65536 };
    unsigned char buf[4096]; memset(buf, 0x5A, sizeof(buf));
    int fd, fds[2]; pid_t child = -1;
    if (ipc) {
        if (pipe(fds)) fail("pipe");
        child = fork(); if (child < 0) fail("fork");
        if (!child) {
            close_fd(fds[1]); size_t n = 0;
            while (n < TOTAL) {
                size_t wanted = TOTAL - n < sizeof(buf) ? TOTAL - n : sizeof(buf);
                size_t got = read_all(fds[0],buf,wanted);
                if (!got) _exit(2);
                for (size_t i=0;i<got;i++) if(buf[i]!=0x5A) _exit(3);
                n += got;
            }
            close_fd(fds[0]); _exit(0);
        }
        close_fd(fds[0]); fd = fds[1];
    } else fd = temp_fd();
    unsigned long calls = 0;
    double cpustart=cpu_ms(), start = now_ms();
    for (size_t off = 0; off < TOTAL; off += chunk)
        write_all(fd, buf, chunk, &calls);
    if (ipc) { close_fd(fd); wait_child(child); }
    double elapsed = now_ms() - start;
    double used_cpu=cpu_ms()-cpustart;
    if (!ipc) {
        struct stat st;
        if (fstat(fd,&st) || st.st_size != TOTAL) fail("size verification");
        if (lseek(fd,0,SEEK_SET)<0) fail("lseek");
        for (size_t off=0;off<TOTAL;off+=sizeof(buf)) {
            if (read_all(fd,buf,sizeof(buf)) != sizeof(buf)) fail("readback");
            for(size_t i=0;i<sizeof(buf);i++) if(buf[i]!=0x5A) { fputs("Data mismatch\n",stderr); exit(1); }
        }
        close_fd(fd);
    }
    printf("{\"bytes\":%d,\"chunk\":%zu,\"calls\":%lu,\"elapsed_ms\":%.6f,\"cpu_ms\":%.6f,\"verified\":true}\n", TOTAL,chunk,calls,elapsed,used_cpu);
}

/* Compare cached file scan using 4 KiB reads with a single map/unmap. */
static void mmap_bench(int mapped) {
    enum { TOTAL=1048576, CHUNK=4096 };
    unsigned char buf[CHUNK]; memset(buf,0x5A,sizeof(buf));
    int fd=temp_fd();
    for(size_t off=0;off<TOTAL;off+=CHUNK) write_all(fd,buf,sizeof(buf),NULL);
    if(lseek(fd,0,SEEK_SET)<0) fail("lseek");
    uint64_t sum=0; unsigned long calls=0;
    double cp=cpu_ms(),t=now_ms();
    if(mapped) {
        const unsigned char *p=mmap(NULL,TOTAL,PROT_READ,MAP_PRIVATE,fd,0); ++calls;
        if(p==MAP_FAILED) fail("mmap");
        for(size_t j=0;j<TOTAL;j++) sum+=p[j];
        if(munmap((void *)p,TOTAL)) fail("munmap");
        ++calls;
    } else {
        size_t off=0;
        while(off<TOTAL) {
            ssize_t n=read(fd,buf,sizeof(buf)); ++calls;
            if(n<0 && errno==EINTR) continue;
            if(n<=0) fail("read");
            for(ssize_t j=0;j<n;j++) sum+=buf[j];
            off+=(size_t)n;
        }
    }
    double wall=now_ms()-t,cpu=cpu_ms()-cp;
    close_fd(fd);
    if(sum!=(uint64_t)TOTAL*0x5A) {fprintf(stderr,"Checksum mismatch\n");exit(1);}
    report(TOTAL,calls,wall,cpu);
}
/* Equal wait duration. Busy waiter uses atomics, not a data race.
   Blocking waiter uses a semaphore, so CPU time is the primary metric. */
struct sync_args { atomic_int released; sem_t started,gate; int blocking; };
static void *wait_worker(void *arg) {
    struct sync_args *a=arg;
    post_sem(&a->started);
    if(a->blocking) wait_sem(&a->gate);
    else while(!atomic_load_explicit(&a->released,memory_order_acquire)) {}
    return NULL;
}
static void sync_bench(int blocking) {
    struct sync_args a; atomic_init(&a.released,0);a.blocking=blocking;
    if(sem_init(&a.started,0,0)||sem_init(&a.gate,0,0)) fail("sem_init");
    pthread_t worker;double cp=cpu_ms(),t=now_ms();
    int e=pthread_create(&worker,NULL,wait_worker,&a);if(e){errno=e;fail("pthread_create");}
    wait_sem(&a.started);sleep_ms(40);
    if(blocking) post_sem(&a.gate);
    else atomic_store_explicit(&a.released,1,memory_order_release);
    e=pthread_join(worker,NULL);if(e){errno=e;fail("pthread_join");}
    double wall=now_ms()-t,cpu=cpu_ms()-cp;
    sem_destroy(&a.started);sem_destroy(&a.gate);
    report(40,blocking?1:0,wall,cpu);
}
/* Same deterministic task results; baseline creates one process per task.
   Reused process computes all tasks sequentially. */
static uint64_t task_value(unsigned i) {
    uint64_t x=i+1;
    for(unsigned j=0;j<1000;j++) x=(x*1664525u+1013904223u) ^ (x>>11);
    return x;
}
static void verify_task(int fd,unsigned i) {
    uint64_t v; if(read_all(fd,&v,sizeof(v))!=sizeof(v)||v!=task_value(i)){fputs("Task result mismatch\n",stderr);exit(1);}
}
static void workers_bench(int reuse) {
    enum { TASKS=32 };
    unsigned long forks=0;double cp=cpu_ms(),t=now_ms();
    if(reuse) {
        int fds[2];if(pipe(fds))fail("pipe");
        pid_t child=fork();++forks;if(child<0)fail("fork");
        if(!child) {
            close_fd(fds[0]);for(unsigned i=0;i<TASKS;i++){uint64_t v=task_value(i);write_all(fds[1],&v,sizeof(v),NULL);}
            close_fd(fds[1]);_exit(0);
        }
        close_fd(fds[1]);for(unsigned i=0;i<TASKS;i++)verify_task(fds[0],i);
        close_fd(fds[0]);wait_child(child);
    } else for(unsigned i=0;i<TASKS;i++) {
        int fds[2];if(pipe(fds))fail("pipe");pid_t child=fork();++forks;if(child<0)fail("fork");
        if(!child) {
            close_fd(fds[0]);uint64_t v=task_value(i);write_all(fds[1],&v,sizeof(v),NULL);close_fd(fds[1]);_exit(0);
        }
        close_fd(fds[1]);verify_task(fds[0],i);close_fd(fds[0]);wait_child(child);
    }
    report(TASKS,forks,now_ms()-t,cpu_ms()-cp);
}
/* Equal stop-and-wait message protocol with byte-for-byte verification.
   Each round is acknowledged; mapping and synchronization setup are timed. */
enum { MSG_SIZE=65536, MSG_ROUNDS=16 };
struct shared_slot { sem_t ready,done; unsigned char data[MSG_SIZE]; };
static void check_msg(const unsigned char *p,unsigned round) {
    for(size_t i=0;i<MSG_SIZE;i++) if(p[i]!=(unsigned char)(round+1)) _exit(3);
}
static void shared_bench(int shared) {
    unsigned long calls=0;double cp=cpu_ms(),t=now_ms();
    if(shared) {
        struct shared_slot *slot=mmap(NULL,sizeof(*slot),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
        if(slot==MAP_FAILED) fail("mmap");
        if(sem_init(&slot->ready,1,0)||sem_init(&slot->done,1,0)) fail("sem_init");
        pid_t child=fork();if(child<0)fail("fork");
        if(!child) {
            for(unsigned r=0;r<MSG_ROUNDS;r++){wait_sem(&slot->ready);check_msg(slot->data,r);post_sem(&slot->done);}
            _exit(0);
        }
        for(unsigned r=0;r<MSG_ROUNDS;r++){memset(slot->data,r+1,MSG_SIZE);post_sem(&slot->ready);wait_sem(&slot->done);}
        wait_child(child);sem_destroy(&slot->ready);sem_destroy(&slot->done);
        if(munmap(slot,sizeof(*slot)))fail("munmap");
    } else {
        int data[2],ack[2];if(pipe(data)||pipe(ack))fail("pipe");
        pid_t child=fork();if(child<0)fail("fork");
        if(!child) {
            close_fd(data[1]);close_fd(ack[0]);unsigned char buf[MSG_SIZE];
            for(unsigned r=0;r<MSG_ROUNDS;r++){
                if(read_all(data[0],buf,sizeof(buf))!=sizeof(buf)) _exit(2);
                check_msg(buf,r);unsigned char ok=(unsigned char)(r+1);write_all(ack[1],&ok,1,NULL);
            }
            close_fd(data[0]);close_fd(ack[1]);_exit(0);
        }
        close_fd(data[0]);close_fd(ack[1]);unsigned char buf[MSG_SIZE],ok;
        for(unsigned r=0;r<MSG_ROUNDS;r++){
            memset(buf,r+1,sizeof(buf));
            for(size_t off=0;off<sizeof(buf);off+=4096)write_all(data[1],buf+off,4096,&calls);
            if(read_all(ack[0],&ok,1)!=1||ok!=(unsigned char)(r+1)){fputs("IPC acknowledgement mismatch\n",stderr);exit(1);}
        }
        close_fd(data[1]);close_fd(ack[0]);wait_child(child);
    }
    report((unsigned long)MSG_ROUNDS*MSG_SIZE,calls,now_ms()-t,cpu_ms()-cp);
}

/* Observe a controlled child only. The waitid WNOWAIT status proves that
 * an exited child remains waitable, then wait4 reaps it. */
static char proc_state(pid_t pid) {
    char path[64],buf[1024];snprintf(path,sizeof(path),"/proc/%ld/stat",(long)pid);
    FILE *f=fopen(path,"r");if(!f)return '?';
    char *end=NULL;if(fgets(buf,sizeof(buf),f))end=strrchr(buf,')');
    char state=(end&&end[1]==' '&&end[2])?end[2]:'?';fclose(f);return state;
}
static pid_t wait_status(pid_t pid,int *status,int flags) {
    pid_t r;do{r=waitpid(pid,status,flags);}while(r<0&&errno==EINTR);return r;
}
static void lifecycle_demo(void) {
    int ready[2],gate[2];if(pipe2(ready,O_CLOEXEC)||pipe2(gate,O_CLOEXEC))fail("pipe2");
    pid_t child=fork();if(child<0)fail("fork");
    if(!child){
        close(ready[0]);close(gate[1]);char x='R';
        if(write(ready[1],&x,1)!=1)_exit(2);
        close(ready[1]);
        if(read_all(gate[0],&x,1)!=1||x!='G')_exit(3);
        close(gate[0]);_exit(0);
    }
    close(ready[1]);close(gate[0]);char x=0;int status=0;
    if(read_all(ready[0],&x,1)!=1||x!='R')goto error;
    close(ready[0]);ready[0]=-1;
    printf("STATE %ld %c Child created; ready handshake received\n",(long)child,proc_state(child));
    if(kill(child,SIGSTOP)||wait_status(child,&status,WUNTRACED)!=child||!WIFSTOPPED(status)||WSTOPSIG(status)!=SIGSTOP)goto error;
    printf("STATE %ld %c waitpid observed SIGSTOP\n",(long)child,proc_state(child));
    if(kill(child,SIGCONT)||wait_status(child,&status,WCONTINUED)!=child||!WIFCONTINUED(status))goto error;
    printf("STATE %ld %c waitpid observed continuation\n",(long)child,proc_state(child));
    x='G';if(write(gate[1],&x,1)!=1)goto error;
    close(gate[1]);gate[1]=-1;
    siginfo_t info;memset(&info,0,sizeof(info));int r;
    do{r=waitid(P_PID,(id_t)child,&info,WEXITED|WNOWAIT);}while(r<0&&errno==EINTR);
    if(r||info.si_pid!=child||info.si_code!=CLD_EXITED||info.si_status!=0)goto error;
    printf("STATE %ld %c waitid WNOWAIT confirmed exit without reaping\n",(long)child,proc_state(child));
    struct rusage ru;pid_t waited;
    do{waited=wait4(child,&status,0,&ru);}while(waited<0&&errno==EINTR);
    if(waited!=child)goto error;
    if(!WIFEXITED(status)||WEXITSTATUS(status))fail("child exit");
    printf("STATE %ld - wait4 reaped child, exit status 0\n",(long)child);
    printf("Child CPU: %.3f ms, max RSS: %ld KiB, voluntary context switches: %ld, minor faults: %ld\n",
       (ru.ru_utime.tv_sec+ru.ru_stime.tv_sec)*1000.0+(ru.ru_utime.tv_usec+ru.ru_stime.tv_usec)/1000.0,
       ru.ru_maxrss,ru.ru_nvcsw,ru.ru_minflt);
    return;
error:
    if(ready[0]>=0)close(ready[0]);
    if(gate[1]>=0)close(gate[1]);
    /* Only this exact unreaped child can receive the signal. */
    kill(child,SIGKILL);wait_status(child,&status,0);
    fputs("Controlled lifecycle verification failed\n",stderr);exit(1);
}

/* Bounded resource enforcement: child attempts three writes to its own
 * unlinked temporary file with a 2-block file-size limit. */
static void resource_limit_demo(void){
    fflush(stdout);pid_t child=fork();if(child<0)fail("fork");
    if(!child){
        int fd=temp_fd();struct rlimit limit={8192,8192};
        if(setrlimit(RLIMIT_FSIZE,&limit))fail("setrlimit");
        if(signal(SIGXFSZ,SIG_IGN)==SIG_ERR)fail("signal");
        unsigned char buf[4096];memset(buf,0x5A,sizeof(buf));
        write_all(fd,buf,sizeof(buf),NULL);write_all(fd,buf,sizeof(buf),NULL);
        errno=0;ssize_t n=write(fd,buf,sizeof(buf));int err=errno;struct stat st;
        if(fstat(fd,&st)||n!=-1||err!=EFBIG||st.st_size!=8192){fputs("Resource limit verification failed\n",stderr);_exit(2);}
        printf("RLIMIT_FSIZE: 8192 bytes\nRequested workload: 12288 bytes\nActual file size: %ld bytes\nThird write blocked by kernel: EFBIG\nResource limit verified. No host file was modified.\n",(long)st.st_size);
        close_fd(fd);fflush(stdout);_exit(0);
    }
    wait_child(child);
}

int main(int argc, char **argv) {
    if(argc != 2) return 2;
    const char *m=argv[1];
    if(!strcmp(m,"process")) process_demo();
    else if(!strcmp(m,"file")) file_demo();
    else if(!strcmp(m,"memory")) memory_demo();
    else if(!strcmp(m,"pipe")) pipe_demo();
    else if(!strcmp(m,"sync")) sync_demo();
    else if(!strcmp(m,"lifecycle")) lifecycle_demo();
    else if(!strcmp(m,"limit")) resource_limit_demo();
    else if(!strcmp(m,"file-byte")) io_bench(1,0);
    else if(!strcmp(m,"file-block")) io_bench(4096,0);
    else if(!strcmp(m,"pipe-byte")) io_bench(1,1);
    else if(!strcmp(m,"pipe-block")) io_bench(4096,1);
    else if(!strcmp(m,"mmap-baseline")) mmap_bench(0);
    else if(!strcmp(m,"mmap-optimized")) mmap_bench(1);
    else if(!strcmp(m,"sync-baseline")) sync_bench(0);
    else if(!strcmp(m,"sync-optimized")) sync_bench(1);
    else if(!strcmp(m,"workers-baseline")) workers_bench(0);
    else if(!strcmp(m,"workers-optimized")) workers_bench(1);
    else if(!strcmp(m,"shared-baseline")) shared_bench(0);
    else if(!strcmp(m,"shared-optimized")) shared_bench(1);
    else return 2;
    return 0;
}
