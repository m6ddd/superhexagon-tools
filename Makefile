CC ?= gcc
CFLAGS ?= -O2 -shared -fPIC -Wall -Wextra

all: sh_tools.so

sh_tools.so: sh_tools.c
	$(CC) $(CFLAGS) -o $@ $< -ldl

clean:
	rm -f sh_tools.so

.PHONY: all clean
