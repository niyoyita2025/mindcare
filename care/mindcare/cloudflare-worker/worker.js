// Free Cloudflare Worker proxy for MindCare Haven (gives a workers.dev address
// for people whose network cannot resolve onrender.com).
export default {
  async fetch(request) {
    const url = new URL(request.url);
    const origin = "https://mindcare-sabi.onrender.com";
    const target = origin + url.pathname + url.search;
    const headers = new Headers(request.headers);
    headers.set("Origin", origin);
    if (headers.get("Referer")) headers.set("Referer", origin + "/");
    const res = await fetch(target, {
      method: request.method,
      headers,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
      redirect: "manual",
    });
    const out = new Headers(res.headers);
    const loc = out.get("Location");
    if (loc) out.set("Location", loc.replace(origin, url.origin));
    const cookies = res.headers.getSetCookie ? res.headers.getSetCookie() : [];
    if (cookies.length) {
      out.delete("Set-Cookie");
      cookies.forEach(c => out.append("Set-Cookie", c.replace(/;\s*Domain=[^;]+/i, "")));
    }
    return new Response(res.body, { status: res.status, headers: out });
  },
};
