"""Measure end-to-end latency of the DEPLOYED Trinetra API from your own machine.
Usage: python measure_latency.py https://aipredictiondisastersystem.vercel.app 100
Reports median / p95 / min / max wall-clock time per request for
  (a) GET /weather/live?city=...   (geocode + live fetch + both models + alert)
  (b) POST /predict                (feature vector -> models only, no data fetch)
The first call is reported separately (cold start). Run it from the location your users are in
and quote the location, network and date in the paper. Be polite to the free APIs: calls are spaced."""
import sys, time, json, statistics, urllib.request, urllib.parse
base = sys.argv[1].rstrip("/"); n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
cities = ["Mumbai", "Delhi", "Kolkata", "Chennai", "Wayanad", "Chamoli", "Bhuj", "Guwahati", "Kochi", "Patna"]
def get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as r: r.read(); ok = r.status == 200
    except Exception as e: ok = False
    return (time.perf_counter() - t) * 1000, ok
def summarize(name, xs, oks):
    xs = sorted(xs)
    if not xs: print(name, "no successful calls"); return
    p95 = xs[min(len(xs) - 1, int(0.95 * len(xs)))]
    print(f"{name}: n={len(xs)} ok={sum(oks)}/{len(oks)}  median={statistics.median(xs):.0f} ms  p95={p95:.0f} ms  min={xs[0]:.0f}  max={xs[-1]:.0f}")
lat, oks = [], []
prefix = "/api" if "vercel.app" in base and not base.endswith("/api") else ""
cold, ok0 = get(f"{base}{prefix}/weather/live?city={urllib.parse.quote(cities[0])}"); print(f"cold first call: {cold:.0f} ms ok={ok0}")
for i in range(n):
    t, ok = get(f"{base}{prefix}/weather/live?city={urllib.parse.quote(cities[i % len(cities)])}"); oks.append(ok)
    if ok: lat.append(t)
    time.sleep(0.5)
summarize("GET /weather/live (end to end)", lat, oks)
payload = json.dumps({"rainfall": 5.0, "humidity": 80.0, "temperature": 28.0, "pressure": 1000.0, "wind_speed": 20.0, "magnitude": 0.0, "time": 12, "location_name": "Mumbai"}).encode()
lat2, oks2 = [], []
for i in range(n):
    t, ok = get(f"{base}{prefix}/predict", payload); oks2.append(ok)
    if ok: lat2.append(t)
    time.sleep(0.2)
summarize("POST /predict (models only)", lat2, oks2)
