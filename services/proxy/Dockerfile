FROM docker.io/library/traefik:v3.3
COPY traefik.yml /etc/traefik/traefik.yml
COPY dynamic/ /etc/traefik/dynamic/
COPY registry.yml.tmpl /etc/traefik/registry.yml.tmpl
COPY entrypoint.sh /pipelyn-entrypoint.sh
ENTRYPOINT ["/pipelyn-entrypoint.sh"]
CMD ["traefik"]
