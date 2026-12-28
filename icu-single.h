// ICU synchronization for a single-threaded WASI reactor.
// A wait would indicate recursive initialization, never block indefinitely.
#pragma once
namespace icu_wasi {
struct mutex {
    void lock() {}
    void unlock() {}
};
struct once_flag { bool done = false; };
inline void call_once(once_flag& flag, void (*init)()) {
    if (!flag.done) { init(); flag.done = true; }
}
template<class M> struct lock_guard {
    M& m;
    explicit lock_guard(M& value) : m(value) { m.lock(); }
    ~lock_guard() { m.unlock(); }
};
template<class M> using unique_lock = lock_guard<M>;
struct condition_variable {
    void notify_all() {}
    void wait(unique_lock<mutex>&) { __builtin_trap(); }
};
}
