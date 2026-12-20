/* Controlled file/pipe write-buffer study, equal work and verified content. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MAX_BYTES 262144
#define READ_BLOCK 8192
static void die(const char *s){perror(s);exit(2);}
static double clock_ms(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))die("clock_gettime");return t.tv_sec*1000.0+t.tv_nsec/1e6;}
static double timeval_ms(struct timeval t){return t.tv_sec*1000.0+t.tv_usec/1000.0;}
typedef struct {double user,system;long voluntary,involuntary,minor,major;} Usage;
static Usage usage(void){
    struct rusage a,b;if(getrusage(RUSAGE_SELF,&a)||getrusage(RUSAGE_CHILDREN,&b))die("getrusage");
    return (Usage){timeval_ms(a.ru_utime)+timeval_ms(b.ru_utime),timeval_ms(a.ru_stime)+timeval_ms(b.ru_stime),
        a.ru_nvcsw+b.ru_nvcsw,a.ru_nivcsw+b.ru_nivcsw,a.ru_minflt+b.ru_minflt,a.ru_majflt+b.ru_majflt};
}
static size_t parse(char *s){char *e;errno=0;unsigned long n=strtoul(s,&e,10);if(errno||*e||e==s||n>MAX_BYTES)return 0;return (size_t)n;}
static unsigned char value(size_t i){return (unsigned char)((i*131U+(i>>8))%251U);}
static int verify(int fd,size_t total){
    unsigned char b[READ_BLOCK];size_t offset=0;
    for(;;){
        ssize_t n=read(fd,b,sizeof(b));
        if(n<0&&errno==EINTR)continue;
        if(n<0)return -1;
        if(!n)break;
        if((size_t)n>total-offset)return -1;
        for(ssize_t i=0;i<n;i++)if(b[i]!=value(offset+(size_t)i))return -1;
        offset+=(size_t)n;
    }return offset==total?0:-1;
}
static int write_all(int fd,const unsigned char *p,size_t left,uint64_t *attempts,uint64_t *shorts){
    while(left){(*attempts)++;ssize_t n=write(fd,p,left);if(n<0&&errno==EINTR)continue;if(n<=0)return -1;
        if((size_t)n<left)(*shorts)++;
        p+=n;left-=(size_t)n;}
    return 0;
}
static int reap(pid_t child){
    int status;pid_t r;do{r=waitpid(child,&status,0);}while(r<0&&errno==EINTR);
    return r==child&&WIFEXITED(status)&&WEXITSTATUS(status)==0?0:-1;
}
int main(int argc,char **argv){
    if(argc!=4)return 2;
    int ipc=!strcmp(argv[1],"pipe");
    if(!ipc&&strcmp(argv[1],"file"))return 2;
    size_t bytes=parse(argv[2]),chunk=parse(argv[3]);
    if(!(bytes==16384||bytes==65536||bytes==262144)||!(chunk==1||chunk==64||chunk==256||chunk==1024||chunk==4096||chunk==16384)||chunk>bytes)return 2;
    unsigned char *data=malloc(bytes);if(!data)die("malloc");for(size_t i=0;i<bytes;i++)data[i]=value(i);
    int fd=-1;pid_t child=-1;
    if(ipc){int fds[2];if(pipe2(fds,O_CLOEXEC))die("pipe2");
        child=fork();if(child<0)die("fork");
        if(child==0){close(fds[1]);int result=verify(fds[0],bytes);close(fds[0]);_exit(result?2:0);}
        close(fds[0]);fd=fds[1];
    }else{
        char path[]="/tmp/cybershield-research-XXXXXX";fd=mkstemp(path);if(fd<0)die("mkstemp");if(unlink(path))die("unlink");
    }
    signal(SIGPIPE,SIG_IGN);
    uint64_t calls=0,shorts=0;Usage before=usage();double start=clock_ms();
    for(size_t i=0;i<bytes;i+=chunk){
        size_t count=bytes-i<chunk?bytes-i:chunk;
        if(write_all(fd,data+i,count,&calls,&shorts)){
            close(fd);if(child>0)reap(child);free(data);die("write");
        }
    }
    if(ipc){if(close(fd))die("close");if(reap(child))die("child verification");}
    double elapsed=clock_ms()-start;Usage after=usage();
    if(!ipc){struct stat st;if(fstat(fd,&st)||st.st_size!=(off_t)bytes||lseek(fd,0,SEEK_SET)<0||verify(fd,bytes))die("file verification");close(fd);}
    free(data);if(elapsed<=0)return 2;
    double user=after.user-before.user,system=after.system-before.system;
    printf("{\"mode\":\"%s\",\"bytes\":%zu,\"chunk\":%zu,\"calls\":%"PRIu64",\"short_writes\":%"PRIu64",\"elapsed_ms\":%.6f,\"cpu_ms\":%.6f,\"user_ms\":%.6f,\"system_ms\":%.6f,\"voluntary_cs\":%ld,\"involuntary_cs\":%ld,\"minor_faults\":%ld,\"major_faults\":%ld,\"verified\":true}\n",
     argv[1],bytes,chunk,calls,shorts,elapsed,user+system,user,system,
     after.voluntary-before.voluntary,after.involuntary-before.involuntary,after.minor-before.minor,after.major-before.major);
    return 0;
}
