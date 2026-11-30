#!/bin/sh
# Squid's basic-auth helper (squid.conf): every user name is accepted. The proxy user
# name is not a secret and not a password check; it only names the scan a request
# belongs to (scan-<32 hex>), so each refusal in the proxy's log is tied to its scan.
# The name's form is checked by the scan_user ACL. Protocol: one "user password" line
# in, "OK" out. Only shell built-ins: the Squid image has no coreutils.
while read -r _; do
    echo OK
done
