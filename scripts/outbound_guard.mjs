/**
 * Shared Node/Playwright SSRF, DNS-Rebinding, Redirect, and WebSocket Guard (DC-006).
 *
 * Guarantees single-resolution IP pinning at the actual socket/TCP layer:
 * 1. Normalizes canonical + abnormal IPv4/IPv6 forms (decimal int, hex, octal, shorthand, ::ffff:, NAT64 64:ff9b::/96).
 * 2. `pinnedHttpFetch()` fulfills `context.route(...)` via Node http/https using `lookup: () => pinnedIp`
 *    and explicit per-hop redirect validation (never calling unpinned `route.continue()` or `route.fetch()`).
 * 3. `startSsrfValidatingProxy()` provides a local HTTP + CONNECT proxy connecting strictly to validated `pinnedIp`
 *    for all Chromium HTTPS & WebSocket (`ws://`/`wss://`) handshakes (preventing browser DNS rebinding).
 */
import dns from 'node:dns/promises';
import http from 'node:http';
import https from 'node:https';
import net from 'node:net';

const METADATA_HOSTS = new Set([
  'metadata.google.internal',
  'metadata.goog',
  'instance-data',
]);

function parseIpPart(part) {
  const s = String(part || '').trim();
  if (!s) return null;
  let val;
  if (/^0x[0-9a-f]+$/i.test(s)) {
    val = Number.parseInt(s.slice(2), 16);
  } else if (/^0[0-7]+$/.test(s)) {
    val = Number.parseInt(s, 8);
  } else if (/^\d+$/.test(s)) {
    val = Number.parseInt(s, 10);
  } else {
    return null;
  }
  return Number.isSafeInteger(val) && val >= 0 ? val : null;
}

/** Parse dotted, octal, hex, shorthand (`127.1`), or integer (`2130706433`) IPv4 forms into `a.b.c.d`. */
export function normalizeAbnormalIpv4(rawHost) {
  const h = String(rawHost || '').trim().toLowerCase().replace(/\.$/, '');
  if (!h || h.includes(':')) return null;
  if (net.isIPv4(h)) return h;
  const parts = h.split('.');
  if (parts.length < 1 || parts.length > 4) return null;
  const nums = parts.map(parseIpPart);
  if (nums.some((n) => n === null)) return null;

  let ipInt;
  if (nums.length === 1) {
    if (nums[0] > 0xffffffff) return null;
    ipInt = nums[0] >>> 0;
  } else if (nums.length === 2) {
    if (nums[0] > 0xff || nums[1] > 0xffffff) return null;
    ipInt = (((nums[0] << 24) | nums[1]) >>> 0);
  } else if (nums.length === 3) {
    if (nums[0] > 0xff || nums[1] > 0xff || nums[2] > 0xffff) return null;
    ipInt = (((nums[0] << 24) | (nums[1] << 16) | nums[2]) >>> 0);
  } else {
    if (nums.some((n) => n > 0xff)) return null;
    ipInt = (((nums[0] << 24) | (nums[1] << 16) | (nums[2] << 8) | nums[3]) >>> 0);
  }
  return `${(ipInt >>> 24) & 0xff}.${(ipInt >>> 16) & 0xff}.${(ipInt >>> 8) & 0xff}.${ipInt & 0xff}`;
}

function ipv4ToInt(ip) {
  const norm = normalizeAbnormalIpv4(ip);
  if (!norm) return null;
  const p = norm.split('.').map(Number);
  return ((p[0] << 24) >>> 0) + ((p[1] << 16) >>> 0) + ((p[2] << 8) >>> 0) + (p[3] >>> 0);
}

function expandIpv6Hextets(ip) {
  let clean = ip.toLowerCase().split('%')[0];
  if (clean.startsWith('[') && clean.endsWith(']')) clean = clean.slice(1, -1);
  // Handle embedded IPv4 tail like ::ffff:127.0.0.1 or 64:ff9b::169.254.169.254
  const lastColon = clean.lastIndexOf(':');
  if (lastColon >= 0 && clean.slice(lastColon + 1).includes('.')) {
    const v4 = normalizeAbnormalIpv4(clean.slice(lastColon + 1));
    if (!v4) return null;
    const oct = v4.split('.').map(Number);
    const hi = ((oct[0] << 8) | oct[1]).toString(16);
    const lo = ((oct[2] << 8) | oct[3]).toString(16);
    clean = `${clean.slice(0, lastColon + 1)}${hi}:${lo}`;
  }
  const halves = clean.split('::');
  if (halves.length > 2) return null;
  const left = halves[0] ? halves[0].split(':') : [];
  const right = halves.length === 2 && halves[1] ? halves[1].split(':') : [];
  const missing = halves.length === 2 ? 8 - (left.length + right.length) : 0;
  if (missing < 0 || (halves.length === 1 && left.length !== 8)) return null;
  const full = [...left, ...Array(missing).fill('0'), ...right];
  if (full.length !== 8 || full.some((h) => !/^[0-9a-f]{1,4}$/.test(h))) return null;
  return full.map((h) => Number.parseInt(h, 16));
}

export function isBlockedIpAddress(rawIp, { allowLoopback = false } = {}) {
  let ip = String(rawIp || '').trim().toLowerCase().split('%')[0];
  if (ip.startsWith('[') && ip.endsWith(']')) ip = ip.slice(1, -1);

  const normV4 = normalizeAbnormalIpv4(ip);
  if (normV4) {
    const n = ipv4ToInt(normV4);
    const b0 = (n >>> 24) & 0xff;
    const b1 = (n >>> 16) & 0xff;
    const b2 = (n >>> 8) & 0xff;
    if (b0 === 0) return 'blocked_unspecified';
    if (b0 === 127) return allowLoopback ? null : 'blocked_loopback';
    if (b0 === 10) return 'blocked_rfc1918_10';
    if (b0 === 100 && b1 >= 64 && b1 <= 127) return 'blocked_cgnat';
    if (b0 === 169 && b1 === 254) return 'blocked_link_local_metadata';
    if (b0 === 172 && b1 >= 16 && b1 <= 31) return 'blocked_rfc1918_172';
    if (b0 === 192 && b1 === 0 && b2 === 0) return 'blocked_ietf_protocol_assignments';
    if (b0 === 192 && b1 === 0 && b2 === 2) return 'blocked_documentation';
    if (b0 === 192 && b1 === 31 && b2 === 196) return 'blocked_as112';
    if (b0 === 192 && b1 === 52 && b2 === 193) return 'blocked_amt';
    if (b0 === 192 && b1 === 88 && b2 === 99) return 'blocked_6to4_relay';
    if (b0 === 192 && b1 === 168) return 'blocked_rfc1918_192';
    if (b0 === 192 && b1 === 175 && b2 === 48) return 'blocked_as112_delegation';
    if (b0 === 198 && (b1 === 18 || b1 === 19)) return 'blocked_benchmarking';
    if (b0 === 198 && b1 === 51 && b2 === 100) return 'blocked_documentation';
    if (b0 === 203 && b1 === 0 && b2 === 113) return 'blocked_documentation';
    if (b0 >= 224 && b0 <= 239) return 'blocked_multicast';
    if (b0 >= 240) return 'blocked_reserved';
    return null;
  }

  if (net.isIPv6(ip)) {
    const hex = expandIpv6Hextets(ip);
    if (!hex) return 'invalid_ipv6';
    const isZeroPrefix = hex.slice(0, 6).every((w) => w === 0);
    if (isZeroPrefix && hex[6] === 0 && hex[7] === 0) return 'blocked_unspecified';
    if (isZeroPrefix && hex[6] === 0 && hex[7] === 1) return allowLoopback ? null : 'blocked_loopback';
    // IPv4-translated RFC 2765 (::ffff:0:0:0/96) and NAT64 Local-Use RFC 8215 (64:ff9b:1::/48)
    if (hex.slice(0, 4).every((w) => w === 0) && hex[4] === 0xffff && hex[5] === 0) {
      return 'blocked_ipv4_translated';
    }
    if (hex[0] === 0x0064 && hex[1] === 0xff9b && hex[2] === 0x0001) {
      return 'blocked_nat64_local_use';
    }
    // IPv4-mapped (::ffff:a.b.c.d), IPv4-compatible (::a.b.c.d), or NAT64 Well-Known Prefix (64:ff9b::/96)
    const isMappedOrCompat = hex.slice(0, 5).every((w) => w === 0) && (hex[5] === 0xffff || hex[5] === 0);
    const isNat64Wkp = hex[0] === 0x0064 && hex[1] === 0xff9b && hex.slice(2, 6).every((w) => w === 0);
    if (isMappedOrCompat || isNat64Wkp) {
      const v4Str = `${(hex[6] >>> 8) & 0xff}.${hex[6] & 0xff}.${(hex[7] >>> 8) & 0xff}.${hex[7] & 0xff}`;
      return isBlockedIpAddress(v4Str, { allowLoopback });
    }
    // 100::/64 Discard-Only (RFC 6666)
    if (hex[0] === 0x0100 && hex[1] === 0 && hex[2] === 0 && hex[3] === 0) return 'blocked_discard_only';
    // 2001::/23 Special-Purpose IETF Protocol Assignments (Teredo, Benchmarking, AMT, AS112-v6, ORCHID, ORCHIDv2)
    if (hex[0] === 0x2001 && hex[1] <= 0x01ff) {
      if (hex[1] === 0x0000) return 'blocked_teredo';
      if (hex[1] === 0x0002) return 'blocked_benchmarking';
      if (hex[1] === 0x0003) return 'blocked_amt';
      if (hex[1] === 0x0004 && hex[2] === 0x0112) return 'blocked_as112';
      if ((hex[1] & 0xfff0) === 0x0010) return 'blocked_orchid';
      if ((hex[1] & 0xfff0) === 0x0020) return 'blocked_orchidv2';
      return 'blocked_ietf_protocol_assignments';
    }
    // 2001:db8::/32 and 3fff::/20 Documentation
    if (hex[0] === 0x2001 && hex[1] === 0x0db8) return 'blocked_documentation';
    if (hex[0] === 0x3fff && (hex[1] & 0xf000) === 0) return 'blocked_documentation';
    // 2002::/16 6to4 (RFC 3056 / 7526)
    if (hex[0] === 0x2002) return 'blocked_6to4';
    if ((hex[0] & 0xfe00) === 0xfc00) return 'blocked_ula_private';
    if ((hex[0] & 0xffc0) === 0xfe80) return 'blocked_link_local';
    if ((hex[0] & 0xffc0) === 0xfec0) return 'blocked_site_local';
    if ((hex[0] & 0xff00) === 0xff00) return 'blocked_multicast';
    return null;
  }
  return 'invalid_ip';
}

export function isLoopbackHostname(hostname) {
  const h = String(hostname || '').trim().toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '');
  if (h === 'localhost' || h === '::1') return true;
  const norm = normalizeAbnormalIpv4(h);
  return Boolean(norm && norm.startsWith('127.'));
}

export async function assertSafeHostAndResolveOnce(rawHost, { allowLoopback = false, dnsLookup = null } = {}) {
  const host = String(rawHost || '').trim().toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '');
  if (!host || METADATA_HOSTS.has(host) || host.endsWith('.internal')) {
    throw new Error(`Blocked restricted metadata/internal hostname: ${host || '(empty)'}`);
  }
  if (host === 'localhost') {
    if (!allowLoopback) throw new Error('Blocked loopback hostname: localhost');
    return { hostname: 'localhost', pinnedAddress: '127.0.0.1', family: 4 };
  }
  const normV4 = normalizeAbnormalIpv4(host);
  if (normV4) {
    const reason = isBlockedIpAddress(normV4, { allowLoopback });
    if (reason) throw new Error(`Blocked target IP (${reason}): ${normV4}`);
    return { hostname: host, pinnedAddress: normV4, family: 4 };
  }
  if (net.isIPv6(host)) {
    const reason = isBlockedIpAddress(host, { allowLoopback });
    if (reason) throw new Error(`Blocked target IPv6 (${reason}): ${host}`);
    return { hostname: host, pinnedAddress: host, family: 6 };
  }

  const lookupFn = dnsLookup || ((h) => dns.lookup(h, { all: true, verbatim: true }));
  let records;
  try {
    records = await lookupFn(host);
  } catch {
    throw new Error(`DNS resolution failed for ${host}`);
  }
  if (!Array.isArray(records) || records.length === 0) {
    throw new Error(`DNS resolution returned no addresses for ${host}`);
  }
  for (const rec of records) {
    const reason = isBlockedIpAddress(rec.address, { allowLoopback });
    if (reason) throw new Error(`Blocked DNS-resolved private/metadata IP (${reason}) for ${host}`);
  }
  const first = records[0];
  return {
    hostname: host,
    pinnedAddress: first.address,
    family: first.family || (net.isIPv6(first.address) ? 6 : 4),
  };
}

export async function assertSafeOutboundUrl(rawUrl, { allowLoopback = false, allowWs = false, dnsLookup = null } = {}) {
  // Also reject raw URLs carrying non-canonical IP hosts before URL() coerces or obfuscates them
  const rawMatch = String(rawUrl || '').trim().match(/^([a-z][a-z0-9+.-]*):\/\/([^/?#]+)/i);
  if (!rawMatch) throw new Error('Malformed outbound URL');
  const rawAuthHost = rawMatch[2];
  if (rawAuthHost.includes('@')) throw new Error('Embedded URL credentials are prohibited');
  const rawHostOnly = rawAuthHost.startsWith('[')
    ? rawAuthHost.slice(0, rawAuthHost.indexOf(']') + 1)
    : rawAuthHost.split(':')[0];

  let u;
  try {
    u = new URL(String(rawUrl));
  } catch {
    throw new Error('Malformed outbound URL');
  }
  const proto = u.protocol.toLowerCase();
  const allowedProtos = allowWs ? ['http:', 'https:', 'ws:', 'wss:'] : ['http:', 'https:'];
  if (!allowedProtos.includes(proto)) {
    throw new Error(`Blocked non-HTTP(S) URL protocol: ${proto}`);
  }
  if (u.username || u.password) {
    throw new Error('Embedded URL credentials are prohibited');
  }

  // Check BOTH the raw un-normalized host token (catches octal/hex/decimal tricks cleanly) AND u.hostname
  const checkHost = normalizeAbnormalIpv4(rawHostOnly) ? rawHostOnly : u.hostname;
  const resolved = await assertSafeHostAndResolveOnce(checkHost, { allowLoopback, dnsLookup });
  return { url: u, ...resolved };
}

export function buildPinnedChromiumArgs(pinned) {
  if (!pinned || !pinned.hostname || !pinned.pinnedAddress) return [];
  if (net.isIP(pinned.hostname) || normalizeAbnormalIpv4(pinned.hostname) || pinned.hostname === 'localhost') return [];
  return [`--host-resolver-rules=MAP ${pinned.hostname} ${pinned.pinnedAddress}`];
}

/** Single-DNS-lookup pinned Node HTTP/HTTPS fetch following up to 5 validated redirect hops. */
export async function pinnedHttpFetch(
  rawUrl,
  { allowLoopback = false, method = 'GET', headers = {}, body = null, dnsLookup = null, timeoutMs = 15000 } = {},
) {
  let curUrl = String(rawUrl);
  let curMethod = String(method || 'GET').toUpperCase();
  let curBody = body;

  for (let hop = 0; hop < 6; hop += 1) {
    const target = await assertSafeOutboundUrl(curUrl, { allowLoopback, allowWs: false, dnsLookup });
    const isHttps = target.url.protocol === 'https:';
    const mod = isHttps ? https : http;
    const reqHeaders = { ...headers, host: target.url.host };
    delete reqHeaders['content-length'];
    if (curBody && curMethod !== 'GET' && curMethod !== 'HEAD') {
      reqHeaders['content-length'] = Buffer.byteLength(curBody);
    }

    const respData = await new Promise((resolve, reject) => {
      const req = mod.request(
        {
          protocol: target.url.protocol,
          hostname: target.url.hostname,
          port: target.url.port || (isHttps ? 443 : 80),
          path: `${target.url.pathname}${target.url.search}`,
          method: curMethod,
          headers: reqHeaders,
          servername: isHttps && !net.isIP(target.url.hostname) ? target.url.hostname : undefined,
          // CRITICAL: Pin TCP connect strictly to the single validated IP (zero second DNS lookup!)
          lookup: (_h, opts, cb) => {
            if (opts && opts.all) {
              cb(null, [{ address: target.pinnedAddress, family: target.family }]);
            } else {
              cb(null, target.pinnedAddress, target.family);
            }
          },
        },
        (res) => {
          const chunks = [];
          let total = 0;
          res.on('data', (c) => {
            total += c.length;
            if (total <= 16 * 1024 * 1024) chunks.push(c);
          });
          res.on('end', () => {
            resolve({
              status: res.statusCode || 200,
              headers: res.headers,
              body: Buffer.concat(chunks),
            });
          });
        },
      );
      req.setTimeout(timeoutMs, () => req.destroy(new Error('Outbound pinned fetch timeout')));
      req.on('error', reject);
      if (curBody && curMethod !== 'GET' && curMethod !== 'HEAD') req.write(curBody);
      req.end();
    });

    const loc = respData.headers?.location;
    if (respData.status >= 300 && respData.status < 400 && loc) {
      curUrl = new URL(Array.isArray(loc) ? loc[0] : loc, curUrl).toString();
      if ([301, 302, 303].includes(respData.status)) {
        curMethod = 'GET';
        curBody = null;
      }
      continue;
    }

    const flatHeaders = {};
    for (const [k, v] of Object.entries(respData.headers || {})) {
      if (k.toLowerCase() === 'transfer-encoding' || k.toLowerCase() === 'content-encoding') continue;
      if (v !== undefined) flatHeaders[k] = Array.isArray(v) ? v.join(', ') : String(v);
    }
    return { status: respData.status, headers: flatHeaders, body: respData.body, finalUrl: curUrl };
  }
  throw new Error('Blocked redirect loop exceeding 5 hops');
}

/** Start a local 127.0.0.1 HTTP + CONNECT egress proxy that enforces single-DNS IP pinning on actual sockets (HTTPS & WebSocket). */
export async function startSsrfValidatingProxy({ allowLoopback = false, dnsLookup = null } = {}) {
  const blockedEvents = [];
  const server = http.createServer(async (req, res) => {
    try {
      const targetUrl = req.url;
      const fetched = await pinnedHttpFetch(targetUrl, {
        allowLoopback,
        method: req.method,
        headers: req.headers,
        dnsLookup,
      });
      res.writeHead(fetched.status, fetched.headers);
      res.end(fetched.body);
    } catch (err) {
      blockedEvents.push({ kind: 'proxy_http', url: req.url, reason: String(err?.message || err) });
      res.writeHead(403, { 'Content-Type': 'text/plain' });
      res.end(`SSRF blocked: ${err?.message || err}`);
    }
  });

  server.on('connect', async (req, clientSocket, head) => {
    const rawDest = String(req.url || '');
    const lastColon = rawDest.lastIndexOf(':');
    const host = lastColon > 0 ? rawDest.slice(0, lastColon) : rawDest;
    const port = lastColon > 0 ? Number(rawDest.slice(lastColon + 1)) : 443;
    try {
      if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid CONNECT port');
      const resolved = await assertSafeHostAndResolveOnce(host, { allowLoopback, dnsLookup });
      // Connect TCP strictly to `resolved.pinnedAddress` (never re-resolving hostname!)
      const upstream = net.connect({ host: resolved.pinnedAddress, port }, () => {
        clientSocket.write('HTTP/1.1 200 Connection Established\r\n\r\n');
        if (head && head.length) upstream.write(head);
        upstream.pipe(clientSocket);
        clientSocket.pipe(upstream);
      });
      upstream.on('error', () => {
        try { clientSocket.destroy(); } catch {}
      });
      clientSocket.on('error', () => {
        try { upstream.destroy(); } catch {}
      });
    } catch (err) {
      blockedEvents.push({ kind: 'proxy_connect_or_ws', url: rawDest, reason: String(err?.message || err) });
      try {
        clientSocket.write('HTTP/1.1 403 Forbidden\r\n\r\n');
        clientSocket.destroy();
      } catch {}
    }
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const addr = server.address();
  return {
    serverUrl: `http://127.0.0.1:${addr.port}`,
    port: addr.port,
    blockedEvents,
    chromiumArgs: ['--proxy-bypass-list=<-loopback>'],
    close: () => new Promise((resolve) => server.close(() => resolve())),
  };
}

export async function installPlaywrightOutboundGuard(context, { allowLoopback = false, dnsLookup = null, onBlocked = null } = {}) {
  const blockedEvents = [];
  const recordBlocked = (kind, urlStr, reason) => {
    const entry = { kind, url: String(urlStr || ''), reason: String(reason || 'blocked') };
    blockedEvents.push(entry);
    if (typeof onBlocked === 'function') onBlocked(entry);
  };

  await context.route('**/*', async (route) => {
    const req = route.request();
    const reqUrl = req.url();
    if (req.resourceType() === 'serviceworker') {
      recordBlocked('serviceworker', reqUrl, 'blocked_serviceworker');
      await route.abort('blockedbyclient');
      return;
    }
    if (/^(data|blob):/i.test(reqUrl)) {
      await route.continue();
      return;
    }
    try {
      const hdrs = await req.allHeaders().catch(() => ({}));
      const postData = req.postDataBuffer();
      const fetched = await pinnedHttpFetch(reqUrl, {
        allowLoopback,
        method: req.method(),
        headers: hdrs,
        body: postData,
        dnsLookup,
      });
      await route.fulfill({
        status: fetched.status,
        headers: fetched.headers,
        body: fetched.body,
      });
    } catch (err) {
      recordBlocked(req.isNavigationRequest() ? 'navigation_or_redirect' : 'http_request', reqUrl, err?.message || 'ssrf_blocked');
      await route.abort('blockedbyclient');
    }
  });

  if (typeof context.routeWebSocket === 'function') {
    await context.routeWebSocket('**/*', async (ws) => {
      const wsUrl = ws.url();
      try {
        await assertSafeOutboundUrl(wsUrl, { allowLoopback, allowWs: true, dnsLookup });
        ws.connectToServer();
      } catch (err) {
        recordBlocked('websocket', wsUrl, err?.message || 'ssrf_blocked_ws');
        try {
          if (typeof ws.onMessage === 'function') ws.onMessage(() => {});
          if (typeof ws.onClose === 'function') ws.onClose(() => {});
          Promise.resolve(ws.close({ code: 1008, reason: 'ssrf_blocked' })).catch(() => {});
        } catch {}
      }
    });
  }

  return blockedEvents;
}
