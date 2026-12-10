/**
 * IP -> ISP / location lookup via ip-api.com's free endpoint (no key,
 * ~45 req/min on the free tier). Results are cached briefly in-memory so a
 * visitor's repeat page views in the same session don't re-query it.
 */
export interface GeoInfo {
  ip: string;
  isp: string | null;
  org: string | null;
  city: string | null;
  region: string | null;
  country: string | null;
  lat: number | null;
  lon: number | null;
}

const CACHE_TTL_MS = 30 * 60 * 1000;
const cache = new Map<string, { value: GeoInfo; expiresAt: number }>();

function isPrivateOrLocalIp(ip: string): boolean {
  return (
    ip === "unknown" ||
    ip === "::1" ||
    ip === "127.0.0.1" ||
    ip.startsWith("10.") ||
    ip.startsWith("192.168.") ||
    /^172\.(1[6-9]|2\d|3[0-1])\./.test(ip)
  );
}

function emptyGeo(ip: string): GeoInfo {
  return { ip, isp: null, org: null, city: null, region: null, country: null, lat: null, lon: null };
}

export async function lookupIp(ip: string): Promise<GeoInfo> {
  if (!ip || isPrivateOrLocalIp(ip)) {
    return emptyGeo(ip || "unknown");
  }

  const cached = cache.get(ip);
  if (cached && cached.expiresAt > Date.now()) return cached.value;

  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 3000);
    const res = await fetch(
      `http://ip-api.com/json/${encodeURIComponent(ip)}?fields=status,message,country,regionName,city,isp,org,lat,lon,query`,
      { signal: controller.signal },
    );
    clearTimeout(timeout);
    if (!res.ok) return emptyGeo(ip);

    const data = await res.json();
    if (data.status !== "success") return emptyGeo(ip);

    const info: GeoInfo = {
      ip,
      isp: data.isp ?? null,
      org: data.org ?? null,
      city: data.city ?? null,
      region: data.regionName ?? null,
      country: data.country ?? null,
      lat: typeof data.lat === "number" ? data.lat : null,
      lon: typeof data.lon === "number" ? data.lon : null,
    };
    cache.set(ip, { value: info, expiresAt: Date.now() + CACHE_TTL_MS });
    return info;
  } catch {
    return emptyGeo(ip);
  }
}
