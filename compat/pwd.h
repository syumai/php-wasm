#pragma once
#include <sys/types.h>
struct passwd { char *pw_name, *pw_dir; uid_t pw_uid; gid_t pw_gid; };
struct group { gid_t gr_gid; };
static inline struct passwd *getpwnam(const char *s) { return 0; }
static inline struct passwd *getpwuid(uid_t id) { return 0; }
static inline struct group *getgrnam(const char *s) { return 0; }
