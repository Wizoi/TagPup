# TagPup's image: the tools folder of a container (docs/plans/linux-install.md, "The container"; docs/CONTAINER.md).
# Built from the repository's root by .github/workflows/image.yml, the context narrowed by Dockerfile.dockerignore:
#   docker build -f deploy/container/Dockerfile --build-arg REPO=<owner>/<name> --build-arg TAG=<release> .
# or, by .github/workflows/release.yml's smoke, from the release that run built and attested but has not published:
#   docker build -f deploy/container/Dockerfile --build-context release=dist --build-arg REPO=... --build-arg TAG=... .
# Every download is held to its SHA-256 before it is used, and a step that fails ends the build: nothing is pushed.
# The base by digest; Python 3.11.9 by uv (which holds each Python's SHA-256); uv, gh and tini by the SHA-256 their
# publishers' sums files give; ffmpeg by locks/ffmpeg.json's linux64-gpl pin, from the repository's mirror release.
# /opt/tagpup is root's and read-only: the tools folder, the release baked into <Tools>/drop/<tag>, its Python
# environment, the trust root and the file naming the repository and signer workflow (deploy/container/bake.py).

# The release's three assets, downloaded from the release $TAG of $REPO. A build given the named context `release`
# (`--build-context release=<a folder>`) takes that folder in place of this stage and downloads nothing: release.yml's
# smoke, its own run's assets. Either way bake.py's release.take holds them to SHA256SUMS and the attestation.
FROM scratch AS release
ARG REPO
ARG TAG
ADD https://github.com/${REPO}/releases/download/${TAG}/TagPup-${TAG}.zip \
    https://github.com/${REPO}/releases/download/${TAG}/SHA256SUMS \
    https://github.com/${REPO}/releases/download/${TAG}/attestation.jsonl /

FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS fetch
ARG REPO
ARG TAG
RUN test -n "$REPO" && test -n "$TAG"
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && rm -rf /var/lib/apt/lists/*
ENV TOOLS=/opt/tagpup/tools
ENV PATH=/opt/tagpup/tools:/opt/tagpup/tools/gh:/opt/tagpup/tools/ffmpeg:/usr/bin:/bin \
    UV_PYTHON_INSTALL_DIR=/opt/tagpup/tools/python UV_PYTHON_PREFERENCE=only-managed UV_CACHE_DIR=/fetch/uv-cache \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /fetch
RUN curl -fsSLo uv.tar.gz https://github.com/astral-sh/uv/releases/download/0.11.24/uv-x86_64-unknown-linux-gnu.tar.gz \
    && echo "5ce1ad074a78f96c5c8122088bb85a12eb282195bc1453151a48762e4fc31fed  uv.tar.gz" | sha256sum -c - \
    && curl -fsSLo gh.tar.gz https://github.com/cli/cli/releases/download/v2.102.0/gh_2.102.0_linux_amd64.tar.gz \
    && echo "bb766f710eef8ede859c18578c72c327597cd4c8a85b06001b1f3843c6019386  gh.tar.gz" | sha256sum -c - \
    && curl -fsSLo tini https://github.com/krallin/tini/releases/download/v0.19.0/tini-static-amd64 \
    && echo "c5b0666b4cb676901f90dfcb37106783c5fe2077b04590973b885950611b30ee  tini" | sha256sum -c - \
    && mkdir -p "$TOOLS/gh" "$TOOLS/ffmpeg" /opt/tagpup/init \
    && tar -xzf uv.tar.gz --strip-components=1 -C "$TOOLS" uv-x86_64-unknown-linux-gnu/uv \
    && tar -xzf gh.tar.gz --strip-components=2 -C "$TOOLS/gh" gh_2.102.0_linux_amd64/bin/gh \
    && install -m 0755 tini /opt/tagpup/init/tini \
    && uv python install 3.11.9 --no-bin
COPY locks/ffmpeg.json /fetch/ffmpeg.json
RUN eval "$("$(uv python find 3.11.9)" -I -c "import json, shlex; p = json.load(open('ffmpeg.json')); b = p['linux64-gpl']; print(' '.join('%s=%s' % (k, shlex.quote(v)) for k, v in (('mirror', p['mirror']), ('asset', b['asset']), ('sha256', b['sha256']), ('ffmpeg', b['ffmpeg']), ('ffprobe', b['ffprobe']))))")" \
    && curl -fsSLo ffmpeg.tar.xz "https://github.com/$REPO/releases/download/$mirror/$asset" \
    && echo "$sha256  ffmpeg.tar.xz" | sha256sum -c - \
    && tar -xJf ffmpeg.tar.xz "$ffmpeg" "$ffprobe" \
    && install -m 0755 "$ffmpeg" "$ffprobe" "$TOOLS/ffmpeg/"
# The release's three assets (the stage `release`, or the folder named so), held by bake.py to SHA256SUMS and the
# attestation (release.take), before anything of it runs.
COPY --from=release TagPup-${TAG}.zip SHA256SUMS attestation.jsonl /fetch/release/
COPY tagpup /fetch/src/tagpup
COPY deploy/container/bake.py deploy/container/compose.py deploy/container/serve.json deploy/container/funnel.json \
     deploy/container/machine.json deploy/container/machine_roots.json /fetch/src/deploy/container/
RUN "$(uv python find 3.11.9)" -I /fetch/src/deploy/container/bake.py --repo "$REPO" --tag "$TAG" --release /fetch/release \
    && chmod -R a-w /opt/tagpup

FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
# The volumes' mount points, 0700 and the default uid's: a named volume takes them at its first mount. The models
# volume's, the fill's uid's and 0755 (TagPup reads it, read-only), with nothing below it: a new volume is given what the
# image holds there, and the fill refuses a folder holding entries no fill held. The drop folder's bind, root's.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/tagpup/app /var/lib/tagpup/home /var/lib/tagpup/models /var/lib/tagpup/face-models \
       /photos/Pictures \
    && chown 568:568 /var/lib/tagpup/app /var/lib/tagpup/home && chmod 0700 /var/lib/tagpup/app /var/lib/tagpup/home \
    && chown 569:569 /var/lib/tagpup/models && chmod 0755 /var/lib/tagpup/models
COPY --from=fetch /opt/tagpup /opt/tagpup
# As host.environment spells them: a CLI run by `docker exec` finds the tools (ffmpeg for an index, a sync, thumbs),
# writes no bytecode beside a version's files, and reads the models volume offline. The fetch stage's PATH does not
# cross FROM.
ENV PATH=/opt/tagpup/tools:/opt/tagpup/tools/gh:/opt/tagpup/tools/ffmpeg:/usr/bin:/bin \
    PYTHONDONTWRITEBYTECODE=1 HOME=/tmp LANG=C.UTF-8 \
    HF_HOME=/var/lib/tagpup/models/huggingface TORCH_HOME=/var/lib/tagpup/models/torch HF_HUB_OFFLINE=1
USER 568:568
# The host hears SIGINT as WinSW's Ctrl+C (host.hear_the_stop); tini passes it on and reaps.
STOPSIGNAL SIGINT
ENTRYPOINT ["/opt/tagpup/init/tini", "--", "/opt/tagpup/entry"]
CMD ["latest"]
