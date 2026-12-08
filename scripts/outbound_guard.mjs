/**
 * Shared Node/Playwright SSRF, Private-Network, Metadata, and WebSocket Guard (DC-006).
 */
import dns from 'node:dns/promises';
import net from 'node:net';

const METADATA_HOSTS = new Set([
  'metadata.google.internal',
  'metadata.goog',
  'instance-data',
]);

function ipv4ToInt(ip) {
  const parts = ip.split('.').map((n) => Number(n));
  if (parts.length !== 4 || parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return null;
  return ((parts[0] << 24) >>> 0) + ((parts[1] << 16) >>> 0) + ((parts[2] << 8) >>> 0) + (parts[3] >>> 0);
}

export function isBlockedIpAddress(rawIp, { allowLoopback = false } = {}) {
  let ip = String(rawIp || '').trim().toLowerCase().split('%')[0];
  if (ip.startsWith('[') && ip.endsWith(']')) ip = ip.slice(1, -1);
  if (ip.startsWith('::ffff:')) {
    ip = ip.slice('::ffff:'.length);
  }
  const v = net.isIP(ip);
  if (v === 4) {
    const n = ipv4ToInt(ip);
    if (n === null) return 'invalid_ipv4';
    const b0 = (n >>> 24) & 0xff;
    const b1 = (n >>> 16) & 0xff;
    if (b0 === 0) return 'blocked_unspecified';
    if (b0 === 127) return allowLoopback ? null : 'blocked_loopback';
    if (b0 === 10) return 'blocked_rfc1918_10';
    if (b0 === 172 && b1 >= 16 && b1 <= 31) return 'blocked_rfc1918_172';
    if (b0 === 192 && b1 === 168) return 'blocked_rfc1918_192';
    if (b0 === 169 && b1 === 254) return 'blocked_link_local_metadata';
    if (b0 === 100 && b1 >= 64 && b1 <= 127) return 'blocked_cgnat';
    if (b0 >= 224) return 'blocked_multicast_or_reserved';
    return null;
  }
  if (v === 6) {
    if (ip === '::' || ip === '0:0:0:0:0:0:0:0') return 'blocked_unspecified';
    if (ip === '::1' || ip === '0:0:0:0:0:0:0:1') return allowLoopback ? null : 'blocked_loopback';
    if (ip.startsWith('fe8') || ip.startsWith('fe9') || ip.startsWith('fea') || ip.startsWith('feb')) {
      return 'blocked_link_local';
    }
    if (ip.startsWith('fc') || ip.startsWith('fd')) return 'blocked_ula_private';
    if (ip.startsWith('ff')) return 'blocked_multicast';
    return null;
  }
  return 'invalid_ip';
}

export function isLoopbackHostname(hostname) {
  const h = String(hostname || '').trim().toLowerCase().replace(/^\[|\]$/g, '');
  return h === 'localhost' || h === '127.0.0.1' || h === '::1';
}

export async function assertSafeOutboundUrl(rawUrl, { allowLoopback = false, allowWs = false } = {}) {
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
  const host = u.hostname.toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '');
  if (!host || METADATA_HOSTS.has(host)) {
    throw new Error(`Blocked restricted metadata hostname: ${host || '(empty)'}`);
  }
  if (host === 'localhost') {
    if (!allowLoopback) throw new Error('Blocked loopback hostname: localhost');
    return { url: u, pinnedAddress: '127.0.0.1' };
  }
  if (net.isIP(host)) {
    const reason = isBlockedIpAddress(host, { allowLoopback });
    if (reason) throw new Error(`Blocked target IP (${reason}): ${host}`);
    return { url: u, pinnedAddress: host };
  }
  let records;
  try {
    records = await dns.lookup(host, { all: true, verbatim: true });
  } catch {
    throw new Error(`DNS resolution failed for ${host}`);
  }
  if (!records || records.length === 0) {
    throw new Error(`DNS resolution returned no addresses for ${host}`);
  }
  for (const rec of records) {
    const reason = isBlockedIpAddress(rec.address, { allowLoopback });
    if (reason) throw new Error(`Blocked DNS-resolved private/metadata IP (${reason}) for ${host}`);
  }
  return { url: u, pinnedAddress: records[0].address, hostname: host };
}

export function buildPinnedChromiumArgs(pinned) {
  if (!pinned || !pinned.hostname || !pinned.pinnedAddress) return [];
  if (net.isIP(pinned.hostname) || pinned.hostname === 'localhost') return [];
  return [`--host-resolver-rules=MAP ${pinned.hostname} ${pinned.pinnedAddress}`];
}

export async function installPlaywrightOutboundGuard(context, { allowLoopback = false, onBlocked = null } = {}) {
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
      let curUrl = reqUrl;
      let curMethod = req.method();
      let finalResp = null;
      for (let hop = 0; hop < 6; hop += 1) {
        await assertSafeOutboundUrl(curUrl, { allowLoopback, allowWs: false });
        const fetchOpts = { url: curUrl, maxRedirects: 0 };
        if (hop > 0 && [301, 302, 303].includes(lastStatus)) {
          fetchOpts.method = 'GET';
          fetchOpts.postData = '';
        }
        const resp = await route.fetch(fetchOpts);
        const st = resp.status();
        const hdrs = resp.headers();
        const loc = hdrs?.location;
        if (st >= 300 && st < 400 && loc) {
          var lastStatus = st;
          curUrl = new URL(loc, curUrl).toString();
          await resp.dispose().catch(() => {});
          continue;
        }
        finalResp = resp;
        break;
      }
      if (!finalResp) {
        recordBlocked('redirect_limit', curUrl, 'too_many_redirects');
        await route.abort('blockedbyclient');
        return;
      }
      await route.fulfill({ response: finalResp });
    } catch (err) {
      recordBlocked(req.isNavigationRequest() ? 'navigation_or_redirect' : 'http_request', reqUrl, err?.message || 'ssrf_blocked');
      await route.abort('blockedbyclient');
    }
  });

  if (typeof context.routeWebSocket === 'function') {
    await context.routeWebSocket('**/*', async (ws) => {
      const wsUrl = ws.url();
      try {
        await assertSafeOutboundUrl(wsUrl, { allowLoopback, allowWs: true });
        ws.connectToServer();
      } catch (err) {
        recordBlocked('websocket', wsUrl, err?.message || 'ssrf_blocked_ws');
        try {
          ws.close({ code: 1008, reason: 'ssrf_blocked' });
        } catch {
          // ignore close errors on unestablished socket
        }
      }
    });
  }

  context.on('page', (pg) => {
    pg.on('response', async (resp) => {
      try {
        const addr = await resp.serverAddr();
        if (addr?.ipAddress) {
          const reason = isBlockedIpAddress(addr.ipAddress, { allowLoopback });
          if (reason) {
            recordBlocked('actual_peer_ip_violation', resp.url(), `${addr.ipAddress} (${reason})`);
          }
        }
      } catch {
        // Ignore non-network (cached/data/aborted) responses
      }
    });
  });

  return blockedEvents;
}
