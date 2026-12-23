---
icon: lucide/activity
---

# Metrics

Downtify can publish numbers about itself at **`GET /metrics`**, in the Prometheus text format: how many songs it downloaded and how long each took, why downloads failed, the queue, the library, what Maintenance still has to do, the requests to the web server and the process itself. [Prometheus](https://prometheus.io/) collects them (so does anything else that reads its format: VictoriaMetrics, Grafana Alloy, the OpenTelemetry Collector, Telegraf, Netdata), and an example dashboard to draw them comes with Downtify, one for [Grafana](#grafana-dashboard) and one for [OpenObserve](#openobserve-dashboard).

The page is **off** unless whoever runs the server turns it on. While it is off, `/metrics` answers `404` and nothing is measured for the web server.

## Turning it on

Set `DOWNTIFY_METRICS` and restart:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    environment:
      - DOWNTIFY_METRICS=true
      # Optional: only requests that send this token may read the page
      - DOWNTIFY_METRICS_TOKEN=change-me
```

| Variable | Default | Description |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | `true` (also `1`, `yes` or `on`) serves the page at `/metrics`. |
| `DOWNTIFY_METRICS_TOKEN` | _(unset)_ | When set, `/metrics` answers only requests that send it as `Authorization: Bearer <token>`; any other request gets `401`. |

Then look at it:

```bash
curl http://localhost:8000/metrics
curl -H 'Authorization: Bearer change-me' http://localhost:8000/metrics
```

::: warning Who can read the page
The page needs no account: Prometheus can't sign in. Without `DOWNTIFY_METRICS_TOKEN`, anyone who reaches Downtify's port can read it. It holds no song, artist, playlist or user names and no file paths, only counts, times, sizes, the version and the addresses of Downtify's own pages. If Downtify is reachable from the internet, set the token, or have the reverse proxy refuse `/metrics` from outside.
:::

## Prometheus

Add Downtify to `scrape_configs` in `prometheus.yml`:

```yaml
scrape_configs:
  - job_name: downtify
    scrape_interval: 30s
    static_configs:
      - targets: ['downtify:8000']
    # Only with DOWNTIFY_METRICS_TOKEN:
    authorization:
      credentials: change-me
```

`downtify:8000` is the address Prometheus reaches Downtify at: the service name when both run in the same Compose project, otherwise the server's host name or IP and the published port.

## Grafana dashboard

The dashboard is an example to start your own from: import it, see what the numbers of your server look like, then change it or copy panels into a dashboard of your own.

<a href="/assets/grafana/downtify.json" download="downtify.json">Download the dashboard</a> and import it: in Grafana, **Dashboards → New → Import**, upload the file. The **Data source** box at the top of the dashboard picks your Prometheus; it starts on the default one. It needs no plugins.

If Prometheus scrapes less often than every 15 seconds, enter the same interval as **Scrape interval** in the settings of the Grafana data source. Grafana sizes the windows of the time and request panels by it, and they stay empty when a window holds fewer than two scrapes.

| Row | What it shows |
|-----|---------------|
| Overview | Version, running time, songs, albums, artists, library size, free space, the queue, the state of the YouTube cookies and the last bot check, the AI helper, the last library scan |
| Downloads | Downloads by outcome and by source, time per song and per step, failures by reason, why slskd had nothing, the queue over time |
| Library, watches and maintenance | What the artist watches still miss, what each Maintenance section has to work on, the watches and their last check, when which maintenance job ran and how far it is, the library and the disks over time |
| Web server | Requests per second by kind of answer, response times, the slowest and the most requested pages (without the scrapes of `/metrics` and the health check) |
| Process | Memory, CPU and the requests being answered |

Pick the server at the top (**Job**, **Instance**) when Prometheus collects from more than one.

## OpenObserve dashboard

[OpenObserve](https://openobserve.ai/) stores the numbers and draws them itself, without Prometheus' own storage and without Grafana. The same example exists for it: <a href="/assets/openobserve/downtify.json" download="downtify.json">download the dashboard</a> and import it under **Dashboards → Import**. Like the Grafana one, it is there to start your own from.

The numbers reach OpenObserve either from Prometheus, with a `remote_write` to it, or from an OpenTelemetry Collector that reads the page (see [OpenTelemetry](#opentelemetry)) and sends OTLP. Both keep the names of the page, so the dashboard works with either. OpenObserve shows the address and the sign-in for both under **Data sources → Custom → Metrics** (**Prometheus** and **OTEL Collector**).

| Tab | What it shows |
|-----|---------------|
| Overview | Running time, songs, albums, artists, library size, free space, the queue, the state of the YouTube cookies and the last bot check, the AI helper and its last request, the last library scan, downloads, the version and the queue over time |
| Downloads | Downloads by outcome and by source, time per song and per step, failures by reason, why slskd had nothing |
| Library and maintenance | The library and the disks, what the artist watches still miss, the watches and their last check, what each Maintenance section has to work on, when which maintenance job ran and how far it is |
| Web server and process | Requests per second by kind of answer, response times, the slowest and the most requested pages (without the scrapes of `/metrics` and the health check), memory, CPU, the requests being answered and the connected clients |

The download panels count per five minutes, and a time such as the last bot check is shown as how long ago it was. The dashboard draws every Downtify that sends to the organization as one; with more than one, add a filter at the top.

## What is on the page

Names that end in `_total` only ever count up and start again at 0 when the server restarts; Prometheus handles that. A name with `_bucket`, `_sum` and `_count` is a histogram: use `histogram_quantile` for a median or a percentile, and `_sum` divided by `_count` for an average.

### Downloads

| Name | Labels | What it is |
|------|--------|------------|
| `downtify_downloads_total` | `outcome`, `provider` | Songs the downloader finished with: `completed`, `failed` or `skipped` (the library already had it). `provider` is where the audio came from (`youtube-music`, `youtube`, `soundcloud`, `slskd`, `deemix`), empty when none delivered |
| `downtify_download_duration_seconds` | `outcome`, `provider` | Histogram. From the start of a download to the tagged file, or to the error |
| `downtify_download_stage_duration_seconds` | `stage` | Histogram. Time in one step: `search` (finding the audio), `fetch` (downloading and converting it), `tag` (writing tags, cover and lyrics into the file). They add up to less than the whole download: the cover and the lyrics are looked up alongside |
| `downtify_downloaded_bytes_total` | `provider` | Size of the files downloaded |
| `downtify_download_failures_total` | `reason` | Failed downloads by why: `no_match` (no source had the song), `too_long`, `bot_check` (YouTube asked to confirm you're not a bot), `unavailable` (removed, private, not in your country, age-restricted), `network`, `youtube` (any other yt-dlp error), `other` |
| `downtify_slskd_misses_total` | `reason` | Downloads slskd had nothing for, by why (`no_results`, `low_confidence`, `quality_filtered`, `timeout`, …): another source fetched them, or they failed |
| `downtify_queue_jobs` | `status` | Songs in the queue: `queued`, `downloading`, `done`, `error`. Finished and failed ones count until they are cleared |
| `downtify_queue_paused` | | `1` while new downloads wait (the queue is paused, or Focus is on) |

The counts come from the same events as the **Downloads** section of [Storage & Usage](storage-usage.md).

### Library, watches and Wanted

| Name | Labels | What it is |
|------|--------|------------|
| `downtify_library_tracks`, `downtify_library_albums`, `downtify_library_artists` | | Songs, albums and artists in the library, as Home counts them |
| `downtify_library_size_bytes` | | Size of the library |
| `downtify_library_last_scan_timestamp_seconds` | | When the library was last listed from disk |
| `downtify_watches` | `kind` | Watches that are switched on: `playlist`, `artist`, `podcast` |
| `downtify_watch_last_check_timestamp_seconds` | `kind` | The newest check among the watches of a kind |
| `downtify_wanted_missing_tracks` | | Songs the artist watches still miss, the total of the [Wanted](playlist-monitor.md#wanted) page |
| `downtify_wanted_missing_releases` | | Releases they miss songs of |
| `downtify_wanted_unchecked_releases` | | Releases whose tracklist was never read, so nobody knows yet whether the library has them |
| `downtify_disk_free_bytes`, `downtify_disk_size_bytes` | `folder` | Free space and size of the disk that holds the music (`downloads`) and the databases (`data`) |

### Maintenance

| Name | Labels | What it is |
|------|--------|------------|
| `downtify_maintenance_jobs` | `kind`, `state` | Jobs of the Maintenance line (library upgrade, Doctor checks, star ratings, backups, …): `running`, `waiting` or `interrupted`. A kind without a job is left out |
| `downtify_maintenance_job_items_done`, `downtify_maintenance_job_items` | `kind` | How far the running jobs of a kind are, and how much they have to do in all (`0`: not known) |
| `downtify_maintenance_paused` | | `1` while the line is paused by hand |
| `downtify_maintenance_pending` | `section` | What a section still has to work on, the number in its header: songs the library upgrade can improve (`library-upgrade`), songs without an slskd copy (`youtube-upgrade`), songs in the low-bitrate report (`low-bitrate`), problems of the Doctor's last check (`doctor`). A section that has not looked yet is left out |

### YouTube and the AI helper

| Name | Labels | What it is |
|------|--------|------------|
| `downtify_youtube_cookies_state` | `state` | `1` for the state the uploaded cookies are in: `valid`, `signed_out`, `no_account`, `error` (the check itself failed) or `unknown` (none uploaded, or not checked yet) |
| `downtify_youtube_bot_check_timestamp_seconds` | | When YouTube last asked a download to confirm it's not a bot. Missing until it did |
| `downtify_mcp_up` | | `1` while the [AI helper](doctor.md#ai-helper)'s MCP endpoint is on. It is started by hand and stops by itself, so `0` is the usual value |
| `downtify_mcp_last_request_timestamp_seconds` | | When an assistant last called it with the right key. Missing until one did, since the helper was last started |

### Web server and process

| Name | Labels | What it is |
|------|--------|------------|
| `http_server_request_duration_seconds` | `http_request_method`, `http_route`, `http_response_status_code` | Histogram. Time to answer a request. `http_route` is the route as Downtify declares it (`/api/monitor/playlists/{playlist_id}/cover`), never the address that was asked for; requests no route matches are `/*` |
| `http_server_active_requests` | `http_request_method` | Requests being answered right now, open streams included. The web app's open connections are `downtify_websocket_clients` |
| `downtify_websocket_clients` | | Browser tabs and apps with a live connection |
| `downtify_uptime_seconds` | | Seconds since the server started |
| `downtify_build_info` | `version` | Always `1`; the version is the label |
| `process_…`, `python_…` | | Memory, CPU, open files and the Python runtime, from the Prometheus client library. The `process_…` ones only where Downtify runs on Linux, as the Docker image does |

The timestamps are Unix times in seconds; `time() - downtify_library_last_scan_timestamp_seconds` is how long ago.

## How fresh the numbers are

A scrape is cheap however often it comes. Most values are read from memory when the page is asked for. Five are not: four come from the database or need the whole library, and asking for the disk space can hang when a folder is on a network share that stopped answering. Downtify keeps the last reading of these, serves it, and takes a new one in the background once it is old:

| Values | Read again after |
|--------|------------------|
| Disk space | 30 seconds |
| Library (songs, albums, artists, size) | 1 minute |
| Watches | 1 minute |
| What Maintenance has to work on | 1 minute |
| Wanted | 10 minutes |

These are missing on the first scrape after a start. The library and Wanted values also stay missing until Downtify has listed the library once, which it does in the background when it starts. A value that can't be read is left out, and so is one whose new reading has not come back after five minutes; the rest of the page is still served.

## Alerts

Two rules that tend to matter on a home server:

```yaml
groups:
  - name: downtify
    rules:
      - alert: DowntifyYouTubeSignedOut
        expr: downtify_youtube_cookies_state{state="signed_out"} == 1
        for: 10m
        annotations:
          summary: The YouTube cookies are signed out. Upload a new cookies.txt.
      - alert: DowntifyBotCheck
        expr: increase(downtify_download_failures_total{reason="bot_check"}[1h]) > 0
        annotations:
          summary: YouTube asked Downtify to confirm it is not a bot.
```

## OpenTelemetry

Downtify does not send OTLP itself, and it has no traces. The page works with an OpenTelemetry setup all the same: the web server's metrics use the names of the OpenTelemetry HTTP conventions (`http.server.request.duration`, `http.route`, …) as Prometheus spells them, and the Collector's `prometheus` receiver reads the page and passes everything on over OTLP:

```yaml
receivers:
  prometheus:
    config:
      scrape_configs:
        - job_name: downtify
          static_configs:
            - targets: ['downtify:8000']
```
