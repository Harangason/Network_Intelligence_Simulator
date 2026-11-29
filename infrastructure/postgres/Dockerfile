# Keep the existing PostgreSQL major, libc and data-directory format.
FROM postgres:16-alpine@sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685 AS extension
ARG PGVECTOR_VERSION=0.8.7
ARG PGVECTOR_SHA256=cac0b10c360f05b2d521200105ba3697e773d4cd3731f5a915a7e37ebe0bea85
RUN apk add --no-cache build-base curl \
    && curl --fail --location --output /tmp/vector.tar.gz "https://codeload.github.com/pgvector/pgvector/tar.gz/refs/tags/v${PGVECTOR_VERSION}" \
    && echo "${PGVECTOR_SHA256}  /tmp/vector.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/vector.tar.gz -C /tmp \
    && cd "/tmp/pgvector-${PGVECTOR_VERSION}" \
    && make OPTFLAGS="" with_llvm=no \
    && make install with_llvm=no DESTDIR=/extension

FROM postgres:16-alpine@sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685
COPY --from=extension /extension/ /
LABEL org.opencontainers.image.title="NIS PostgreSQL with pgvector" \
      org.opencontainers.image.version="16-pgvector-0.8.7"
