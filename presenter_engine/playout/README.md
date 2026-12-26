# 234 News Broadcast Playout Engine

Private single-output playout service. It reads only approved programme master MP4 files from the shared private media volume and publishes the same encoded programme to the internal MediaMTX HLS route and, when supplied, an encrypted YouTube RTMPS destination.

## API

- `GET /health`: service and encoder status (no stream secrets).
- `POST /v1/start`: start one session from a private master path.
- `POST /v1/stop`: stop the matching session.
- `GET /v1/status`: report session state.

All control requests require a bearer token. The service has no public port mapping. It accepts no arbitrary URLs for video input; the path must remain inside the private `masters` directory. It supports one programme output at a time.

## Limitations

This first engine plays one complete programme master from start to finish. It is not yet the full 24-hour rundown automation system: live breaking-news insertion, dynamic mid-programme queue changes, fallback slates, presenter handovers between separately rendered segments, and multi-channel playout remain later work. The master is assembled before transmission and has been reviewed before being made eligible for broadcast.
