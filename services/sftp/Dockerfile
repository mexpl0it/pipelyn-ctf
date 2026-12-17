# HR's SFTP server: one chrooted, SFTP-only user `hr`. (Own image instead of
# atmoz/sftp, which has no arm64 build.) Runs as root: sshd needs it.
FROM docker.io/library/alpine:3.20
RUN apk add --no-cache openssh-server
COPY sshd_config /etc/ssh/sshd_config
COPY entrypoint.sh /entrypoint.sh
RUN chmod 0755 /entrypoint.sh
EXPOSE 22
ENTRYPOINT ["/entrypoint.sh"]
