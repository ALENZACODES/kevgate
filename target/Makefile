# QNX OS 8.0 build. Source qnxsdp-env.sh from QNX SDP 8.0 first.
#   make                 x86_64 target (image made with mkqnximage)
#   make VARIANT=aarch64le   aarch64 target (not tested)
#   make host            Linux or macOS build for a smoke test (no trace events)
VARIANT ?= x86_64
QCC ?= qcc
CFLAGS ?= -O2 -Wall -Wextra

all: rtbench

rtbench: rtbench.c
	$(QCC) -Vgcc_nto$(VARIANT) $(CFLAGS) -o $@ $<

host: rtbench.c
	$(CC) $(CFLAGS) -pthread -o rtbench-host $<

clean:
	rm -f rtbench rtbench-host

.PHONY: all host clean
