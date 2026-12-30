# The Kali box (make kali): Kali with the tools the challenges ask for, and some to look around with.
# It has no internet while it runs. To add a tool, name it here and run `make kali` again.
# Build context: the repo root.
FROM docker.io/kalilinux/kali-rolling:latest
RUN apt-get update && apt-get install -y --no-install-recommends \
	bash-completion bind9-dnsutils curl dirb ffuf file iproute2 jq less libcap2-bin nano ncat nmap \
	openssh-client procps python3-cryptography python3-httpx skopeo socat unzip vim-tiny \
 && rm -rf /var/lib/apt/lists/*
# Kali's nmap command insists on raw sockets, which a container does not hand out, and then does nothing.
# Without them nmap scans with ordinary connections. Not root: the scanner's challenge depends on it.
RUN setcap -r /usr/lib/nmap/nmap && ln -s /usr/lib/nmap/nmap /usr/local/bin/nmap \
 && useradd --uid 1000 --create-home --shell /bin/bash kali \
 && mkdir -p /state /home/kali/pipelyn-ctf && chown kali: /state /home/kali/pipelyn-ctf
COPY services/scanner/pipescan.py /usr/local/bin/scanner
COPY services/agent/agent/ /opt/pipelyn/agent/
COPY services/kali/docker services/kali/agentctl services/kali/kali-start /usr/local/bin/
RUN chmod 0755 /usr/local/bin/* && ln -s scanner /usr/local/bin/pipescan
USER kali
WORKDIR /home/kali/pipelyn-ctf
ENTRYPOINT ["kali-start"]
CMD ["bash"]
