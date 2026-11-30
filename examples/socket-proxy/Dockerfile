FROM alpine@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS build
RUN apk add --no-cache go
WORKDIR /src
COPY main.go .
RUN CGO_ENABLED=0 go build -trimpath -o /socket-proxy main.go

FROM scratch
COPY --from=build /socket-proxy /socket-proxy
USER 65534:65534
ENTRYPOINT ["/socket-proxy"]
