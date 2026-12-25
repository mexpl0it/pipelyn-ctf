#!/bin/sh
# Prints a tar with the VPN's keys: keys.sh NAME... makes a CA, a server certificate, one
# certificate per NAME and a tls-crypt key. The CA's own key is thrown away: nobody can
# make another certificate for this course.
set -eu
cd "$(mktemp -d)"
exec 3>&1 >&2
ec() { openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$1.key" 2>/dev/null; }
mkdir keys; cd keys
ec ../ca
openssl req -x509 -new -key ../ca.key -sha256 -days 730 -subj "/CN=pipelyn-course" -out ca.crt
n=1
for name in server "$@"; do
	n=$((n + 1))
	[ "$name" = server ] && use=serverAuth || use=clientAuth
	printf 'basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=%s\n' "$use" > ../ext
	ec "$name"
	openssl req -new -key "$name.key" -subj "/CN=$name" -out ../csr
	openssl x509 -req -in ../csr -CA ca.crt -CAkey ../ca.key -set_serial $n -sha256 -days 730 -extfile ../ext -out "$name.crt" 2>/dev/null
done
openvpn --genkey tls-crypt ta.key
tar -cf - . >&3
