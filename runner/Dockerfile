# A plain Ubuntu 24.04 with what GitHub's own runner of that name already has and the workflow uses.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
COPY ca-bundle.crt /opt/runner/ca-bundle.crt
COPY apt-proxy.conf /etc/apt/apt.conf.d/90proxy
RUN sed -i 's|http://|https://|' /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get update --quiet \
 && apt-get install --yes --quiet --no-install-recommends ca-certificates curl git gcc libc6-dev make python3 python3-venv ruby sudo util-linux
# GitHub's runner works as a user of this name, who may use sudo.
RUN useradd --create-home --uid 1001 --shell /bin/bash runner \
 && echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner
