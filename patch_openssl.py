"""Provide a request configuration without depending on /etc/ssl in the guest."""
from pathlib import Path

p = Path("ext/openssl/openssl_backend_common.c")
src = p.read_text()
start = src.index("int php_openssl_parse_config(")
helper = r'''static int wasi_load_config(CONF *config, const char *filename)
{
    if (filename != default_ssl_conf_filename || getenv("OPENSSL_CONF") || getenv("SSLEAY_CONF")) {
        return NCONF_load(config, filename, NULL);
    }
    static const char defaults[] =
        "[req]\ndefault_bits=2048\ndefault_md=sha256\ndistinguished_name=dn\n[dn]\n";
    BIO *bio = BIO_new_mem_buf(defaults, sizeof(defaults) - 1);
    if (!bio) return 0;
    int result = NCONF_load_bio(config, bio, NULL);
    BIO_free(bio);
    return result;
}

'''
for key, name in (("global", "default_ssl_conf_filename"), ("req", "req->config_filename")):
    call = f"NCONF_load(req->{key}_config, {name}, NULL)"
    if src.count(call) != 1:
        raise ValueError(f"missing {call}")
    src = src.replace(call, f"wasi_load_config(req->{key}_config, {name})")
p.write_text(src[:start] + helper + src[start:])
