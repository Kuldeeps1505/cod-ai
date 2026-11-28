# Performance benchmarks

These are local development measurements taken on 28 November 2026. The host was an Intel Core i5-13420H with 12 logical CPUs and 15 GiB of RAM. The running development environment used other system resources during the test. The baseline was revision `5613d84` from a clean Git archive. Both APIs ran through a single Uvicorn process and used separate databases in the same loopback PostgreSQL 18.7 instance. The upgraded API used a PostgreSQL pool and Valkey 9.2.1 for rate limiting. Provider calls were excluded from the read workload and mocked for the job workload.

## Comparable project reads

Each run requested 10 users at 5 users per second for 25 seconds. A user creates a project before reading it. The original client supplied its project capability. The upgraded client registered and logged in before using its session cookie. Setup is excluded from the rows below. Locust's stats reset after load-user start, so accepted sample counts and measured windows differ.

| Build | Reads | Errors | Reads/s | P50 | P95 | P99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 1,620 | 0 | 70.39 | 8 ms | 20 ms | 30 ms |
| Upgraded | 1,250 | 0 | 73.66 | 3 ms | 5 ms | 11 ms |

The upgraded read path completed below the original P95 in this run. Different startup costs and variable machine load limit interpretation of the throughput difference. The API pool snapshot showed five connections, all available at the sampling instant, zero waiting requests and 5 ms of cumulative wait. This is a point-in-time sample.

```bash
CODAI_LOAD_MODE=legacy locust -f ops/load/locustfile.py --headless --host http://127.0.0.1:18180 -u 10 -r 5 -t 25s --tags read --reset-stats --csv /tmp/codai-load-results/baseline
CODAI_LOAD_MODE=current locust -f ops/load/locustfile.py --headless --host http://127.0.0.1:18280 -u 10 -r 5 -t 25s --tags read --reset-stats --csv /tmp/codai-load-results/current
```

## Admission and mock worker saturation

Eight users ramped at four per second for 22 seconds. Two Celery worker processes used one scheduler, a global capacity of 18 active jobs and a three-job account cap. Both generation variations and twelve-row batches used mock images with real MinIO writes.

| Request | Attempts | Admission limited | P50 | P95 | P99 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generation submission | 830 | 788 | 4 ms | 7 ms | 9 ms |
| Twelve-row batch submission | 403 | 367 | 5 ms | 8 ms | 11 ms |

Admission limits are expected 429 or 503 responses. The run recorded no other request errors. The queue held 18 pending jobs at the end of load. Eight seconds later the database showed 90 completed jobs and no active rows. That count includes work submitted before Locust's stats reset.

| Completed kind | Jobs | Mean submission-to-worker start | Mean worker execution |
| --- | ---: | ---: | ---: |
| Generation | 49 | 5,015 ms | 28 ms |
| Twelve-row batch | 41 | 4,936 ms | 178 ms |

The five-second scheduler interval and bounded worker capacity account for much of the queue wait in this test. The sampled Celery worker parent used 93,688 KiB RSS, with 7.0% average process CPU. The scheduler parent used 94,000 KiB RSS and 6.3% average process CPU. The sample excludes child processes and is neither a peak nor a service resource budget. Cache hit rate was unmeasured because the workload did not scrape brands. Live model latency, network latency and production capacity remain unmeasured.

```bash
CODAI_LOAD_MODE=current locust -f ops/load/locustfile.py --headless --host http://127.0.0.1:18280 -u 8 -r 4 -t 22s --tags jobs batch --reset-stats --csv /tmp/codai-load-results/burst
```

The version-write scenario is available with `--tags versions`. Actual simultaneous writes were validated separately in the PostgreSQL integration suite.
