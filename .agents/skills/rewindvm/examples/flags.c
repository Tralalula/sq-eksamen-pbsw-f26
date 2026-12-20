// A synthetic two-bit register, deliberately split read/modify/write.
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static atomic_uint state;
static int combined, delayed;

static void *update(void *arg) {
    unsigned bit = *(unsigned *)arg;
    unsigned seen = atomic_load(&state);
    // A syscall alone need not cause a context switch. Model blocking I/O separately.
    if (delayed && usleep(100)) _exit(2);
    for (int i = 0; i < 10; ++i) (void)getpid();
    if (combined) atomic_fetch_or(&state, bit);
    else atomic_store(&state, seen | bit);
    printf("bit=%u read=%u\n", bit, seen);
    return NULL;
}

int main(int argc, char **argv) {
    delayed = argc == 3 && !strcmp(argv[2], "delay");
    combined = argc >= 2 && !strcmp(argv[1], "combined");
    unsigned first = 1, second = 2;
    pthread_t thread;
    if (pthread_create(&thread, NULL, update, &first)) return 2;
    update(&second);
    if (pthread_join(thread, NULL)) return 2;
    printf("state=%u\n", atomic_load(&state));
    return atomic_load(&state) == 3 ? 0 : 1;
}
