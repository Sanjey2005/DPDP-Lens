# Browser sandbox and egress proxy (task 2.5)

Files: `compose.yaml` (services `browser` and `proxy`, the networks), `deploy/browser/seccomp.json`, `deploy/squid/squid.conf` (the whole proxy policy), `deploy/squid/local.conf` (empty), `open_browser` in `dpdp_lens/collect/collector.py`. Tests: `tests/test_sandbox.py`, with `tests/sandbox/compose.test.yaml`, `tests/sandbox/site/` and `deploy/squid/test-fake-web.conf`.

## What it does

The browser is the part of DPDP-Lens that runs code from strangers: every page it scans. So it runs in its own container that holds nothing of value and can reach nothing but one door out, an egress proxy (Squid). The proxy refuses any destination that is not a public website: private, loopback, link-local and cloud-metadata addresses, internal names, and every port except 80 and 443. The worker, which holds the database password, never runs a browser itself: it drives the one in the browser container over a WebSocket.

```
                      ┌────────────── backend (internal) ──────────────┐
  host 127.0.0.1 ── api ── db ─────────────────────────────────── worker(s)
       (default network)                                              │
                                                                      │ ws://browser:3000
                      ┌────────────── sandbox (internal) ─────────────┼──┐
                      │   browser ◄───────────────────────────────────┘  │
                      │      │  every request                            │
                      │      ▼                                           │
                      │   proxy :3128 ◄── worker's own fetches (robots)  │
                      └──────┼───────────────────────────────────────────┘
                             │ egress (normal bridge): the only route out
                             ▼
                        public websites
```

| Network | Members | Route out |
|---|---|---|
| `default` | db, api | yes (the published localhost ports need it) |
| `backend` | db, migrate, worker | none (`internal: true`, gateway mode `isolated`) |
| `sandbox` | worker, browser, proxy | none (`internal: true`, gateway mode `isolated`) |
| `egress` | proxy | yes |

The browser shares no network with db or api, so their names do not even resolve there and their addresses are unreachable. On an internal network there is no default route, so a direct connection to any outside address fails at once ("network unreachable"), TCP or UDP.

**The host itself.** A plain internal network still gives the host an address on its bridge (the gateway, e.g. 172.23.0.1), and through it a container reaches every host service listening on `0.0.0.0`: here, before the fix, a test listener on the host answered the browser through the `sandbox` gateway. So both internal networks use the bridge option `com.docker.network.bridge.gateway_mode_ipv4: isolated` (Docker 28+), which Docker added for exactly this case: an internal network whose bridge has no host address. Containers on the network still reach each other and Docker's DNS. It was chosen over `com.docker.network.bridge.inhibit_ipv4`, which has the same effect but is documented for setting a gateway by hand; on a Docker older than 28, use that instead. No host firewall rule is involved. The test `test_sec_brw_09_browser_cannot_reach_the_host_through_a_gateway` opens its own listener on the host (all addresses, a random port; never one of the owner's services) and shows the browser cannot reach it through the `sandbox` or `backend` gateway address, while the API container (on the normal `default` network) can, which proves the listener is reachable where a path exists.

Docker's release notes (25.0.5 and 26.0, the CVE-2024-29018 fix) say its DNS server no longer forwards queries from a container that is only on internal networks, so DNS should be no side door either (documented, not tested here: testing it would mean a real DNS query). The worker has no route out of its own: what it fetches itself, robots.txt, goes through the proxy too (`dpdp worker --proxy http://proxy:3128`).

## The browser container

| Setting | Why |
|---|---|
| `user: pwuser` | Not root. |
| `read_only: true`, `tmpfs: /tmp` (1 GB) | Nothing a page does survives the container. Chromium's profiles and shared memory live in `/tmp` (Playwright starts Chromium with `--disable-dev-shm-usage`). |
| `cap_drop: [ALL]`, `no-new-privileges` | No Linux capabilities, and no way to gain any (setuid programs do nothing). |
| `seccomp=deploy/browser/seccomp.json` | See below. |
| `mem_limit: 4g`, `cpus: 4`, `pids_limit: 2048` | A crypto-miner or a memory hog cannot starve the machine. Sized for 4 scans at once (`--max-clients 4`). |
| no `environment`, no `volumes` | No secrets: not `.env`, not the database URL, not the Groq key, not `data/` or evidence. Only the image's own settings. |
| no `ports` | Only the workers reach the browser server, over the internal network. |

It runs the app image (`dpdp-lens:local`), because that image already has the Python Playwright package whose browser server must match the workers' client version exactly, and the browsers built for it. The image holds no private data (`.dockerignore`).

**Chromium's own sandbox stays on.** Chromium isolates each page's renderer in Linux user namespaces of its own. Docker's default seccomp profile forbids making namespaces unless the container has `CAP_SYS_ADMIN`, so by default Playwright has to start Chromium with `--no-sandbox`. Playwright's Docker guide instead uses Docker's default profile plus `clone`, `setns` and `unshare`. `deploy/browser/seccomp.json` is that, written for a container with every capability dropped, plus `chroot` (Chromium chroots each sandboxed process into an empty folder; Docker's default allows `chroot` when the default capabilities are kept, and without capabilities the kernel still refuses it outside Chromium's own namespaces). Writing the profile out by hand was checked, not assumed: a probe called every x86_64 system call (about 380) in a container under Docker's built-in profile and again under ours, plus argument-specific cases (`socket` with `AF_VSOCK`, `personality`, `clone` and `unshare` with namespace flags). Apart from the four additions, every result matched, so the profile allows nothing else that Docker's default refuses and refuses nothing it allows. (A few calls, such as `setuid`, answer "not permitted" either way for a user without capabilities; they are in Docker's default list.) The arm64 lines (for an ARM cloud server) follow Docker's profile but were not run here. The test `test_remote_browser_loads_the_page_with_its_sandbox_and_no_webrtc` shows no Chromium process has `--no-sandbox` and some run in user namespaces of their own.

**The browser server.** `playwright run-server` from the image's Playwright package starts a fresh Chromium for each connection and closes it when the connection ends, so every scan gets a new browser process and profile (T2). It runs with `--unsafe`, which lets the client choose launch arguments; without it Playwright drops them all, and with them Chromium's sandbox, the WebRTC policy and the memory cap. `--unsafe` also lets a client choose which program to start. That is acceptable here because the only clients that can reach port 3000 are on the `sandbox` network: the workers (trusted; they hold the database password anyway), the proxy, and the browser itself. A page cannot reach it: Playwright sends even loopback traffic through the proxy (`--proxy-bypass-list=<-loopback>`), and the proxy refuses `127.0.0.1`, the container's own private address and port 3000. The server also reads launch options from the URL query (`?launch-options=`), so this path is tested: a page opens a WebSocket to `ws://127.0.0.1:3000/?launch-options=...` (it errors; it would open if the server were reachable) and makes a `no-cors` fetch to the same address (a no-cors reply is opaque either way, so the proof is the log), and the proxy log shows both refused for `port`, the fetch as `GET` and the WebSocket as `CONNECT 127.0.0.1:3000`.

## The switch point: `open_browser`

`open_browser(playwright, proxy)` is still the one place a browser starts.

- `DPDP_BROWSER_WS` unset (your laptop, `dpdp audit`, the test suite): Chromium is launched locally, as before, with a proxy (the compose proxy on `127.0.0.1:3128`, or the tests' fake web) unless `--no-proxy` was given.
- `DPDP_BROWSER_WS=ws://browser:3000/` (compose sets it for the workers): `chromium.connect` to the browser server, sending the launch options in the `x-playwright-launch-options` header: the same `BROWSER_ARGS`, `chromiumSandbox: true` and the proxy. A remote browser without a proxy can reach nothing, so `open_browser` refuses to start one (every scan would otherwise end as "robots"). `expose_network` is never passed: it would tunnel the browser's traffic through the worker, around the proxy.

`BROWSER_ARGS`: the 512 MB JavaScript heap cap, `--force-webrtc-ip-handling-policy=disable_non_proxied_udp` (WebRTC may not use UDP outside the proxy, so a page finds no candidate address) and `--disable-quic` (no HTTP/3 over UDP; everything goes to the proxy over TCP).

Where each fetch happens:

| Fetch | Runs in | Through |
|---|---|---|
| Page loads, sub-resources, iframes | Chromium, browser container | proxy (launch and context proxy) |
| The gate's document fetch (`route.fetch`) | Playwright server, browser container | proxy (the context's) |
| robots.txt (`APIRequestContext`) | Playwright driver, worker container | proxy (`--proxy`) |

The responsible-scanning gate is unchanged: every limit is still applied in the worker before anything is fetched.

## The proxy policy (`deploy/squid/squid.conf`)

Rules are read in order; the first that matches decides:

0. **A scan's user name** (task 4.8): a request without proxy credentials of the form `scan-<32 hex>` gets `407` and nothing else (see "Every refusal names its scan" below).
1. **Ports.** Anything but 80 and 443 is refused (`port`). `CONNECT` is allowed to both: Playwright's own HTTP client (the gate's fetch, robots.txt) tunnels plain `http://` with `CONNECT host:80` (checked in the pinned driver, and seen in the proxy log).
2. **Internal names** (`internal_name`): `localhost`, `*.localhost`, `*.internal` (so `host.docker.internal`), `*.local`, `*.home.arpa`, and any name without a dot, which covers every compose service (`db`, `api`, `proxy`, ...). No reverse DNS lookups are made for these checks (`-n`).
3. `local.conf`: empty in production. The tests mount `test-fake-web.conf` here, which allows their fake site's documentation range.
4. **Non-public addresses** (`private_address`), checked on the address Squid will connect to, **after its own DNS lookup**, so a public-looking name that resolves to a private address is refused too (the test's `private.example.test`). IPv4: 0/8, 10/8, 100.64/10, 127/8, 169.254/16 (the cloud metadata service 169.254.169.254), 172.16/12, 192.0.0/24, the three documentation ranges, 192.168/16, 198.18/15, 224/4 and 240/4. IPv6: `::/96` (`::`, `::1` and the old IPv4-compatible `::127.0.0.1`), NAT64 64:ff9b::/96 and 6to4 2002::/16 (both carry an IPv4 address inside, a private one too), fc00::/7, fe80::/10, 2001:db8::/32, ff00::/8. **IPv4-mapped IPv6** (`[::ffff:127.0.0.1]`) is not listed on purpose: Squid stores every IPv4 address in that form, so `::ffff:0:0/96` would match all of IPv4 (Squid warns that it covers 0.0.0.0/0). It turns a mapped address into the plain IPv4 one and refuses it by the IPv4 ranges; a test shows it.
5. Allowed: clients from the compose networks. Anything else is refused (`client`).

Other settings: no caching (each scan sees the live site, and scans share nothing), `forwarded_for delete` (sites never see our internal addresses), no version string on error pages, no ICMP pinger (it needs a capability). **Size cap:** `reply_body_max_size 50 MB`, in line with the 50 MB evidence cap. It holds for plain HTTP only: inside an HTTPS tunnel Squid sees no reply, so there the collector's own caps hold.

The proxy container is locked down too: read-only, no capabilities, no new privileges, 512 MB (SEC-ABUSE-02). Its port is published on `127.0.0.1` only (`DPDP_PROXY_PORT`, default 3128), so `dpdp audit` on this machine goes through it: `docker compose up -d proxy`, then `uv run dpdp audit <url> --proxy http://127.0.0.1:3128` (task 2.6: a scan without a proxy needs an explicit `--no-proxy`). Nothing beyond this machine can reach it; the test stack publishes nothing.

**Refusal log (for task 2.6).** Every request is one JSON line on the proxy's standard output (`docker compose logs proxy`). Query strings are dropped (Squid's `strip_query_terms`).

```json
{"time":"2026-11-29T16:49:08Z","client":"172.22.0.2","method":"GET","url":"http://169.254.169.254/latest/meta-data/","status":"403","result":"TCP_DENIED","server":"-","bytes":"1630","refused":"private_address"}
```

`refused` is `port`, `internal_name`, `private_address` or `client` for a refusal, `-` otherwise. For a tunnel, `url` is `host:port`. `user` is the scan's proxy user name (task 4.8). All values are strings.

### Every refusal names its scan (task 4.8)

The browser container is shared by all scans, so the proxy cannot tell scans apart by address. Each scan therefore sends its own **proxy user name**: the worker gives the collector `scan-<the scan id, 32 hex>`, the collector puts it in Playwright's proxy settings (browser and its own HTTP client alike), and a `dpdp audit` on the laptop gets a random one. Squid asks for it (`407`) and logs it (`%un`). The name is a label, not a password: the helper `deploy/squid/scan-user.sh` (shell built-ins only; the image has no other tools) accepts any name, and the `scan_user` ACL checks only its form. The check comes before every refusal rule, so every refusal is logged with its scan.

Squid writes the refusals a second time, to `/var/log/squid/refused.jsonl` on the compose volume `proxy-log`. The worker mounts that volume and joins Squid's group (uid/gid 584792 in the image); the proxy's entrypoint creates the file group-writable (`umask 007` in the shell) before Squid starts, because Squid would create it `0640`, and Squid keeps the mode of a file that exists. Before a scan the worker takes a shared Postgres advisory lock (`PROXY_LOG_LOCK`) on a connection of its own and notes where the file ends; after the scan it reads the lines written since, keeps those with its scan's user name, and writes each as a `request-blocked` row (`request-forgery.md`). So a refusal the browser never sees (an HTTPS image or a WebSocket refused at the tunnel, which looks like an unreachable site) is still in the scan's audit log.

**The log does not fill for good.** After reading, the worker lets go of the shared lock; if the file is over 4 MB and it can take the lock exclusively (no other scan is between "noted where it ends" and "read"), it empties the file. Squid opens the file with `O_APPEND` (seen in `/proc/<pid>/fdinfo`, and tested), so it simply goes on writing at the start. The volume is a 64 MB in-memory one, so a page that floods refusals cannot fill the disk; if one scan fills it anyway, Squid drops new lines (`on-error=drop`) and keeps running, and every scan that may have lost lines gets a `proxy-log-incomplete` audit row (`full`; or `rotated`, if the file shrank under it, which the lock should make impossible). Nothing is lost silently.

Why this design: it uses only what Squid already has (basic auth, `access_log` with an ACL), adds no service, and the worker already turns per-scan refusals into audit rows. Rejected: a log-shipping helper per line (more code, a new process in the proxy); a proxy port per scan (Squid would need reconfiguring for every scan).

## Tests (`tests/test_sandbox.py`)

The module starts compose.yaml plus `tests/sandbox/compose.test.yaml` as a throwaway project (`dpdp-sandbox-test-<pid>`, its own image tag, networks and volumes, all removed afterwards; no other container is touched, no host port is published). The only "internet" is a fake site (`shop.example.test`) on a /28 of 198.51.100.0/24, a documentation range that is never routed on the internet: public-looking, so the test configuration may allow it, and refused by the production policy. In the tests the proxy has no route anywhere else, so no test can reach a real website.

| Test | Shows |
|---|---|
| `test_sec_brw_01_and_sec_secret_03_browser_container_is_locked_down` | From inside: not root, no capabilities, no new privileges, a seccomp filter, `/` and `/app` read-only, no secret in the environment, no `.env` or data file; from Docker: limits set, no mounts. |
| `test_sec_brw_09_browser_has_no_route_but_the_proxy` | From inside the browser: direct TCP to the "public" site, UDP to it, TCP to the database and the API (by name and by address) all fail; the proxy connects. Its only network is the internal `sandbox`. |
| `test_worker_reaches_the_database_but_not_the_internet` | The worker reaches db, but not the site directly. |
| `test_a_public_page_loads_through_the_proxy` | From inside the browser, the site loads through the proxy. |
| `test_sec_brw_09_browser_cannot_reach_the_host_through_a_gateway` | The internal networks are isolated, and a listener of the test's own on the host is unreachable from the browser through their gateway addresses (reachable from the API, the control). |
| `test_sec_ssrf_01_02_03_04_and_09_proxy_refuses_internal_destinations_and_logs_why` | 127.0.0.1, 169.254.169.254, 10.0.0.1 (plain and as a `CONNECT` tunnel to 443), `[::1]`, `[::ffff:127.0.0.1]`, the NAT64 and 6to4 forms of 127.0.0.1, a name resolving to a private address, `db`, `localhost`, `host.docker.internal`, ports 8080 and 8443 (tunnel): each 403, each with its JSON log line and reason. |
| `test_sec_ssrf_01_every_proxy_refusal_names_its_scan` | Task 4.8: no user name, or one of the wrong form, gets 407; every refusal in the proxy's output is also in the refusal file, under a `scan-...` name; the worker may read and empty it, and after it is emptied Squid goes on writing at the start. |
| `test_sec_abuse_02_proxy_and_browser_publish_no_port` | SEC-ABUSE-02. |
| `test_remote_browser_loads_the_page_with_its_sandbox_and_no_webrtc` | Through the browser server and `open_browser`: the page loads; WebRTC finds no candidate; a page's WebSocket and no-cors fetch to the browser server are refused by the proxy (log checked); Chromium's sandbox is on. |
| `test_end_to_end_a_worker_scans_through_the_remote_browser` | A queued job is scanned by the compose worker through the remote browser and ends `done`; both the browser's and the worker's fetches went through the proxy; no Chromium is left afterwards. |
| `test_sec_brw_02_a_killed_scan_leaves_no_browser_behind` | Killing a scan's process group, as the worker does at the time limit or on cancel, also ends its Chromium in the browser container. |
| `test_proxy_strips_a_forged_refusal_header_and_passes_public_addresses`, `test_sec_ssrf_07_squid_checks_and_connects_with_one_dns_answer`, `test_sec_ssrf_05_06_07_08_scans_refuse_forgery_and_audit_it` | Task 2.6, see `request-forgery.md`. |
| three `test_open_browser_*` | The switch point, without Docker. |

Run: `uv run pytest tests/test_sandbox.py` (about 40 s once the image layers are cached). Without Docker the module fails; `DPDP_SKIP_SANDBOX_TESTS=1` skips it on purpose. CI runs it as its own job.

## How to explain it

"The browser is the dangerous part, because it runs whatever the scanned website sends. So it lives in its own locked box: not root, nothing writable, no passwords, no route to our database. Its only way out is a proxy that checks where each request really goes, after looking up the name, and refuses anything that is not a public website: our own machine, the home network, the cloud's metadata service, our internal services. The worker that holds the database password never runs the browser; it drives it from outside. We test all of this from inside the box: the database, the API and the internet are all unreachable directly, and a normal page still loads through the proxy."

## Limits and open points

- **Done in 2.6** (`request-forgery.md`): refusals are tied to their scan by the collector, which reads the `X-DPDP-Refused` header Squid now adds to each refusal's 403 (and removes from websites' replies). `to_private` has `::/96` in place of `::/128 ::1/128`, so the old IPv4-compatible form (`[::127.0.0.1]`) is refused too; it does not touch IPv4 (a test shows a public address still passes). In the tests Squid asks only the test DNS server (`tests/sandbox/fakedns.py`, `dns_nameservers`, written at start into a small tmpfs), which also answers `shop.example.test` and `private.example.test`. Squid uses one cached DNS answer for its check and its connection: confirmed by the rebinding tests.
- HTTPS reply bodies are not capped by the proxy (see above).
- The refusal file (task 4.8): its lines are read when a scan ends, so a request still in flight then is missed; while it is full (64 MB) new lines are dropped, and the scans concerned are marked `proxy-log-incomplete` until a worker empties it; a taken-over browser could send another running scan's user name, `scan-<its id>` (threat model section 5). The proxy's standard output log has no size limit in Docker yet.
- The proxy allows any public address on 80 and 443, including the host's own public address if it has one: that reaches only what the host serves publicly anyway.
- One browser container serves up to 4 scans at once; for more workers, `docker compose up --scale browser=N` (connections spread over the replicas by Docker's DNS).
- A browser bug that escapes Chromium's sandbox runs as `pwuser` in a container with nothing in it, and could talk back to the worker's Playwright client (threat model, residual risks).
- The proxy image is pinned by tag (`ubuntu/squid:7.2-26.04_stable`, Squid 7.7), not by digest.
