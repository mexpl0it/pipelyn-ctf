# The VPN gateway of a course hosted on one server (scripts/host.sh).
FROM docker.io/library/alpine:3.20
RUN apk add --no-cache openvpn openssl nftables iproute2
COPY entrypoint.sh keys.sh route.sh /gateway/
RUN chmod 0755 /gateway/*.sh
ENTRYPOINT ["sh", "/gateway/entrypoint.sh"]
