FROM golang:1.26-bookworm AS build
RUN CGO_ENABLED=0 GOBIN=/out go install github.com/minio/minio@v0.0.0-20251015172955-9e49d5e7a648

FROM debian:bookworm-slim
RUN groupadd -g 10002 storage \
    && useradd -u 10002 -g storage -M -d /data -s /usr/sbin/nologin storage \
    && install -d -o storage -g storage /data
COPY --from=build /out/minio /usr/local/bin/minio
ENV HOME=/data
USER 10002:10002
EXPOSE 9000
ENTRYPOINT ["minio"]
