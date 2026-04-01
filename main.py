#!/usr/bin/env python3

import argparse
import base64
import hmac
import ipaddress
import json
import queue
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
	<meta charset="utf-8">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<title>Cowrie Attack Map</title>
	<link
		rel="stylesheet"
		href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
		integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
		crossorigin=""
	>
	<style>
		@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Inter:wght@400;500;600;700&display=swap');

		:root {
			color-scheme: dark;
			--bg: #060d13;
			--panel: rgba(10, 22, 32, 0.88);
			--panel-border: rgba(100, 180, 255, 0.12);
			--panel-glow: rgba(100, 180, 255, 0.04);
			--text: #e8f4ff;
			--muted: #7a9bb5;
			--accent: #f4b860;
			--danger: #ff5c46;
			--danger-soft: rgba(255, 92, 70, 0.15);
			--success: #3dd68c;
			--success-soft: rgba(61, 214, 140, 0.12);
			--cyan: #4ad8e0;
			--line-color: #ff5c46;
		}

		* { box-sizing: border-box; margin: 0; padding: 0; }

		body {
			font-family: "Inter", "Segoe UI", system-ui, sans-serif;
			background: var(--bg);
			color: var(--text);
			overflow: hidden;
		}

		#map { height: 100vh; width: 100vw; }
		.leaflet-container { background: #060d13 !important; }
		.leaflet-tile-pane { filter: saturate(0.35) brightness(0.9) contrast(1.05); }

		/* ── Panels ── */
		.panel {
			position: fixed;
			z-index: 1000;
			backdrop-filter: blur(20px) saturate(1.4);
			-webkit-backdrop-filter: blur(20px) saturate(1.4);
			background: var(--panel);
			border: 1px solid var(--panel-border);
			border-radius: 14px;
			box-shadow: 0 4px 30px rgba(0,0,0,0.4), inset 0 1px 0 var(--panel-glow);
			overflow: hidden;
		}

		.panel-header {
			display: flex;
			align-items: center;
			justify-content: space-between;
			cursor: pointer;
			user-select: none;
			padding: 14px 16px;
			border-bottom: 1px solid transparent;
			transition: border-color 0.2s;
		}

		.panel.collapsed .panel-header { border-bottom-color: transparent; }
		.panel:not(.collapsed) .panel-header { border-bottom-color: var(--panel-border); }

		.panel-body {
			overflow: hidden;
			transition: max-height 0.35s ease, opacity 0.25s ease, padding 0.3s ease;
			max-height: 600px;
			opacity: 1;
			padding: 14px 16px 16px;
		}

		.panel.collapsed .panel-body {
			max-height: 0;
			opacity: 0;
			padding-top: 0;
			padding-bottom: 0;
		}

		.collapse-btn {
			background: none;
			border: 1px solid var(--panel-border);
			border-radius: 8px;
			color: var(--muted);
			font-size: 14px;
			width: 28px; height: 28px;
			display: flex; align-items: center; justify-content: center;
			cursor: pointer;
			transition: color 0.2s, border-color 0.2s, transform 0.3s;
			flex-shrink: 0;
		}

		.collapse-btn:hover { color: var(--text); border-color: var(--muted); }
		.panel.collapsed .collapse-btn { transform: rotate(180deg); }

		/* ── Title Panel ── */
		.title-panel { top: 16px; left: 16px; width: min(380px, calc(100vw - 32px)); }

		.panel-title-row { display: flex; align-items: center; gap: 10px; flex: 1; min-width: 0; }

		.eyebrow {
			font-family: "JetBrains Mono", monospace;
			font-size: 10px;
			text-transform: uppercase;
			letter-spacing: 0.2em;
			color: var(--accent);
			margin-bottom: 2px;
		}

		h1 { font-size: 20px; font-weight: 700; line-height: 1.1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

		.pill {
			padding: 5px 10px; border-radius: 999px;
			font-family: "JetBrains Mono", monospace;
			font-size: 10px; font-weight: 700; letter-spacing: 0.1em;
			text-transform: uppercase; border: 1px solid transparent; flex-shrink: 0;
		}

		.online { color: var(--success); background: var(--success-soft); border-color: rgba(61,214,140,0.25); }
		.offline { color: var(--danger); background: var(--danger-soft); border-color: rgba(255,92,70,0.25); }

		.stats { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }

		.stat {
			border: 1px solid var(--panel-border); border-radius: 10px;
			padding: 10px; background: rgba(255,255,255,0.02); text-align: center;
		}

		.stat-label {
			font-family: "JetBrains Mono", monospace;
			font-size: 9px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.14em;
		}

		.stat-value {
			margin-top: 4px;
			font-family: "JetBrains Mono", monospace;
			font-size: 22px; font-weight: 700; color: var(--cyan);
		}

		/* ── Feed Panel ── */
		.feed-panel { left: 16px; bottom: 16px; width: min(380px, calc(100vw - 32px)); }
		.feed-panel .panel-body { padding: 0; max-height: min(36vh, 380px); }
		.feed-panel.collapsed .panel-body { max-height: 0; }

		#feed {
			list-style: none; padding: 8px 12px 12px; margin: 0;
			overflow-y: auto; max-height: min(36vh, 380px);
			display: flex; flex-direction: column; gap: 6px;
		}

		#feed::-webkit-scrollbar { width: 4px; }
		#feed::-webkit-scrollbar-track { background: transparent; }
		#feed::-webkit-scrollbar-thumb { background: rgba(100,180,255,0.15); border-radius: 4px; }

		.feed-item {
			border: 1px solid rgba(100,180,255,0.08); border-radius: 8px;
			padding: 8px 10px; background: rgba(255,255,255,0.02);
			animation: slide-in 0.25s ease; font-size: 12px; line-height: 1.4;
		}

		.feed-top {
			display: flex; justify-content: space-between; gap: 8px; margin-bottom: 3px;
			font-family: "JetBrains Mono", monospace; font-size: 10px; color: var(--muted);
		}

		.feed-main { color: var(--text); }
		.feed-main strong { color: var(--cyan); font-weight: 600; }
		.feed-arrow { color: var(--danger); margin: 0 2px; }

		/* ── Buffer indicator ── */
		.buffer-bar {
			position: fixed; bottom: 0; left: 0; right: 0; height: 3px; z-index: 999;
			background: rgba(255,255,255,0.04);
		}

		.buffer-fill {
			height: 100%;
			background: linear-gradient(90deg, var(--cyan), var(--accent));
			width: 0%; transition: width 0.3s linear;
		}

		@keyframes slide-in {
			from { transform: translateY(-6px); opacity: 0; }
			to { transform: translateY(0); opacity: 1; }
		}

		@media (max-width: 720px) {
			.title-panel, .feed-panel { width: calc(100vw - 24px); left: 12px; }
			.title-panel { top: 12px; }
			.feed-panel { bottom: 12px; }
			.stats { grid-template-columns: repeat(2, 1fr); }
		}
	</style>
</head>
<body>
	<div id="map"></div>

	<section class="panel title-panel" id="title-panel">
		<div class="panel-header" onclick="togglePanel('title-panel')">
			<div class="panel-title-row">
				<div>
					<div class="eyebrow">Cyphercon CTI Ward</div>
					<h1>Live Attack Map</h1>
				</div>
				<div id="status-pill" class="pill offline">Connecting</div>
			</div>
			<button class="collapse-btn" title="Minimize">&#9650;</button>
		</div>
		<div class="panel-body">
			<div class="stats">
				<div class="stat">
					<div class="stat-label">Honeypots</div>
					<div class="stat-value" id="honeypot-count">0</div>
				</div>
				<div class="stat">
					<div class="stat-label">Events</div>
					<div class="stat-value" id="event-count">0</div>
				</div>
			</div>
		</div>
	</section>

	<section class="panel feed-panel" id="feed-panel">
		<div class="panel-header" onclick="togglePanel('feed-panel')">
			<span style="font-weight:600; font-size:13px;">Recent Activity</span>
			<button class="collapse-btn" title="Minimize">&#9650;</button>
		</div>
		<div class="panel-body">
			<ol id="feed"></ol>
		</div>
	</section>

	<div class="buffer-bar"><div class="buffer-fill" id="buffer-fill"></div></div>

	<script
		src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
		integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
		crossorigin=""
	></script>
	<script>
		/* ── Map ── */
		const map = L.map("map", {
			zoomControl: false, preferCanvas: true, worldCopyJump: true,
		}).setView([22, 0], 2);

		L.control.zoom({ position: "topright" }).addTo(map);

		L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png", {
			maxZoom: 18, attribution: "&copy; OpenStreetMap &amp; CartoDB", subdomains: "abcd",
		}).addTo(map);

		const honeypotLayer = L.layerGroup().addTo(map);
		const attackLayer = L.layerGroup().addTo(map);
		const honeypotMarkers = new Map();

		const eventCountEl = document.getElementById("event-count");
		const honeypotCountEl = document.getElementById("honeypot-count");
		const feedEl = document.getElementById("feed");
		const statusPillEl = document.getElementById("status-pill");
		const bufferFillEl = document.getElementById("buffer-fill");

		const ATTACK_TTL_MS = 6000;
		const FEED_MAX = 50;
		let totalEvents = 0;
		let liveLines = 0;

		/* ── Event buffer / replay ── */
		const eventBuffer = [];
		let draining = false;

		function enqueueEvent(ev) {
			eventBuffer.push(ev);
			if (!draining) startDrain();
		}

		function startDrain() {
			if (draining) return;
			draining = true;
			scheduleDrain();
		}

		function scheduleDrain() {
			if (eventBuffer.length === 0) { draining = false; bufferFillEl.style.width = "0%"; return; }
			const count = eventBuffer.length;
			const spacing = Math.max(40, Math.min(600, 2000 / count));
			bufferFillEl.style.width = Math.min(100, count * 2) + "%";
			setTimeout(() => {
				if (eventBuffer.length === 0) { draining = false; return; }
				renderAttack(eventBuffer.shift());
				scheduleDrain();
			}, spacing);
		}

		/* ── Panel collapse ── */
		function togglePanel(id) { document.getElementById(id).classList.toggle("collapsed"); }

		/* ── Helpers ── */
		function setStatus(s, l) {
			statusPillEl.textContent = l;
			statusPillEl.classList.remove("online","offline");
			statusPillEl.classList.add(s);
		}

		function updateCounts() {
			eventCountEl.textContent = totalEvents.toLocaleString();
			honeypotCountEl.textContent = String(honeypotMarkers.size);
		}

		function esc(v) { return String(v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;"); }

		function hKey(h) { return h.sensor || h.dest_ip || h.name; }

		function ensureHoneypotMarker(h) {
			if (!h || h.latitude == null || h.longitude == null) return;
			const key = hKey(h), ll = [h.latitude, h.longitude];
			const ex = honeypotMarkers.get(key);
			if (ex) { ex.setLatLng(ll); updateCounts(); return; }
			const m = L.circleMarker(ll, { radius: 6, weight: 2, color: "rgba(74,216,224,0.7)", fillColor: "#4ad8e0", fillOpacity: 0.6 });
			m.bindPopup("<strong>" + esc(h.name) + "</strong><br>" + esc(h.dest_ip) + "<br><em>" + esc(h.label||"") + "</em>");
			m.addTo(honeypotLayer);
			honeypotMarkers.set(key, m);
			updateCounts();
		}

		function addFeedItem(ev) {
			const li = document.createElement("li");
			li.className = "feed-item";
			const sl = ev.src_geo.label || ev.src_ip;
			const dl = ev.dest_geo.label || ev.honeypot.label || ev.honeypot.name;
			li.innerHTML = '<div class="feed-top"><span>' + esc(ev.eventid) + '</span><span>' + esc(new Date(ev.timestamp).toLocaleTimeString()) + '</span></div><div class="feed-main"><strong>' + esc(sl) + '</strong> <span class="feed-arrow">&rarr;</span> <strong>' + esc(dl) + '</strong></div>';
			feedEl.prepend(li);
			while (feedEl.children.length > FEED_MAX) feedEl.removeChild(feedEl.lastChild);
		}

		/* ── Render attack with directional animation ── */
		function renderAttack(ev) {
			ensureHoneypotMarker(ev.honeypot);
			totalEvents += 1;
			addFeedItem(ev);

			const src = [ev.src_geo.latitude, ev.src_geo.longitude];
			const dst = [ev.dest_geo.latitude, ev.dest_geo.longitude];

			/* Color by source type */
			const lineColor = ev.source === "authlog" ? "#f4b860" : "#ff5c46";

			/* Source pulse */
			const pulse = L.circleMarker(src, { radius: 5, weight: 0, fillColor: lineColor, fillOpacity: 0.9 }).addTo(attackLayer);
			pulse.bindTooltip(esc(ev.src_ip) + "<br>" + esc(ev.src_geo.label || ""));

			/* Traveling dot */
			const traveler = L.circleMarker(src, { radius: 3, weight: 0, fillColor: "#fff", fillOpacity: 1 }).addTo(attackLayer);

			/* Trail line — starts empty, extends as dot moves */
			const trail = L.polyline([src], { color: lineColor, weight: 1.8, opacity: 0.7 }).addTo(attackLayer);
			trail.bindTooltip(esc(ev.src_ip) + " \\u2192 " + esc(ev.dest_ip) + "<br>" + esc(ev.eventid));

			liveLines += 1;
			updateCounts();

			/* Phase 1: travel from src to dst (600ms) */
			const travelDur = 600;
			const t0 = performance.now();

			function lerp(a, b, t) { return a + (b - a) * t; }

			function animateTravel(now) {
				const p = Math.min((now - t0) / travelDur, 1);
				const ease = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2; /* easeInOutQuad */
				const lat = lerp(src[0], dst[0], ease);
				const lng = lerp(src[1], dst[1], ease);
				traveler.setLatLng([lat, lng]);
				trail.setLatLngs([src, [lat, lng]]);

				if (p < 1) {
					requestAnimationFrame(animateTravel);
				} else {
					/* Remove traveler, complete the line */
					attackLayer.removeLayer(traveler);
					trail.setLatLngs([src, dst]);
					impact();
				}
			}

			/* Phase 2: impact ring at destination */
			function impact() {
				const ring = L.circleMarker(dst, {
					radius: 3, weight: 2, color: "#4ad8e0", fillColor: "#4ad8e0", fillOpacity: 0.6, opacity: 0.9
				}).addTo(attackLayer);

				const ringStart = performance.now();
				const ringDur = 500;

				function animateRing(now) {
					const p = Math.min((now - ringStart) / ringDur, 1);
					const r = 3 + 12 * p;
					const op = 0.9 * (1 - p);
					ring.setRadius(r);
					ring.setStyle({ opacity: op, fillOpacity: 0.6 * (1 - p) });
					if (p < 1) requestAnimationFrame(animateRing);
					else attackLayer.removeLayer(ring);
				}
				requestAnimationFrame(animateRing);

				/* Phase 3: hold then fade out */
				setTimeout(fadeOut, ATTACK_TTL_MS * 0.2);
			}

			/* Phase 3: fade out line + source pulse */
			function fadeOut() {
				const dur = ATTACK_TTL_MS * 0.8;
				const t1 = performance.now();
				function step(now) {
					const p = Math.min((now - t1) / dur, 1);
					/* easeOutQuart: fast initial fade, gentle tail */
					const e = 1 - (1 - Math.pow(1 - p, 4));
					trail.setStyle({ opacity: 0.7 * e });
					pulse.setStyle({ fillOpacity: 0.9 * e, opacity: e });
					if (p < 1) { requestAnimationFrame(step); }
					else {
						attackLayer.removeLayer(trail);
						attackLayer.removeLayer(pulse);
						liveLines = Math.max(0, liveLines - 1);
						updateCounts();
					}
				}
				requestAnimationFrame(step);
			}

			requestAnimationFrame(animateTravel);
		}

		/* ── Bootstrap & connect ── */
		async function bootstrap() {
			const r = await fetch("/api/bootstrap");
			if (!r.ok) throw new Error("Bootstrap " + r.status);
			const p = await r.json();
			(p.honeypots || []).forEach(ensureHoneypotMarker);
			(p.recent_events || []).forEach(enqueueEvent);
		}

		function connect() {
			setStatus("offline", "Connecting");
			const s = new EventSource("/events");
			s.onopen = () => setStatus("online", "Live");
			s.onerror = () => setStatus("offline", "Reconnecting");
			s.onmessage = (m) => enqueueEvent(JSON.parse(m.data));
		}

		bootstrap().then(connect).catch(e => { console.error(e); setStatus("offline","Error"); });
	</script>
</body>
</html>
"""


@dataclass(frozen=True)
class GeoPoint:
	label: str
	latitude: float
	longitude: float
	country: str = ""
	region: str = ""
	city: str = ""

	def as_dict(self) -> dict[str, Any]:
		return {
			"label": self.label,
			"latitude": self.latitude,
			"longitude": self.longitude,
			"country": self.country,
			"region": self.region,
			"city": self.city,
		}


@dataclass(frozen=True)
class Honeypot:
	name: str
	dest_ip: str
	latitude: float
	longitude: float
	label: str = ""
	sensor: str = ""
	log_path: str = ""
	source: str = "config"

	def as_geo(self) -> GeoPoint:
		return GeoPoint(
			label=self.label or self.name or self.dest_ip,
			latitude=self.latitude,
			longitude=self.longitude,
		)

	def as_dict(self) -> dict[str, Any]:
		return {
			"name": self.name,
			"dest_ip": self.dest_ip,
			"latitude": self.latitude,
			"longitude": self.longitude,
			"label": self.label,
			"sensor": self.sensor,
			"log_path": self.log_path,
			"source": self.source,
		}


class GeoLocator:
	BATCH_URL = "http://ip-api.com/batch?fields=status,country,regionName,city,lat,lon,query"
	SINGLE_URL = "http://ip-api.com/json/{ip}?fields=status,country,regionName,city,lat,lon,query"

	def __init__(self, cache_file: Path) -> None:
		self.cache_file = cache_file
		self.lock = threading.Lock()
		self.cache = self._load_cache()
		self._cache_dirty = False

	def _load_cache(self) -> dict[str, dict[str, Any]]:
		if not self.cache_file.exists():
			return {}
		try:
			return json.loads(self.cache_file.read_text(encoding="utf-8"))
		except (OSError, json.JSONDecodeError):
			return {}

	def _save_cache(self) -> None:
		with self.lock:
			if not self._cache_dirty:
				return
			self._cache_dirty = False
			data = dict(self.cache)
		try:
			self.cache_file.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
		except OSError:
			pass

	def _parse_result(self, payload: dict[str, Any]) -> GeoPoint | None:
		if payload.get("status") != "success":
			return None
		label_bits = [part for part in (payload.get("city"), payload.get("regionName"), payload.get("country")) if part]
		return GeoPoint(
			label=", ".join(label_bits) or payload.get("query", ""),
			latitude=float(payload["lat"]),
			longitude=float(payload["lon"]),
			country=payload.get("country", ""),
			region=payload.get("regionName", ""),
			city=payload.get("city", ""),
		)

	def _is_public_ip(self, ip_text: str) -> bool:
		try:
			ip_obj = ipaddress.ip_address(ip_text)
		except ValueError:
			return False
		return not (ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_multicast or ip_obj.is_reserved)

	def resolve(self, ip_address_text: str) -> GeoPoint | None:
		with self.lock:
			cached = self.cache.get(ip_address_text)
			if cached:
				return GeoPoint(**cached)

		if not self._is_public_ip(ip_address_text):
			return None

		request = Request(
			self.SINGLE_URL.format(ip=ip_address_text),
			headers={"User-Agent": "cowrie-attack-map/1.0"},
		)

		try:
			with urlopen(request, timeout=5) as response:
				payload = json.loads(response.read().decode("utf-8"))
		except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
			return None

		point = self._parse_result(payload)
		if point:
			with self.lock:
				self.cache[ip_address_text] = point.as_dict()
				self._cache_dirty = True
			self._save_cache()
		return point

	def resolve_batch(self, ip_list: list[str]) -> None:
		"""Pre-warm cache for a list of IPs using the ip-api.com batch endpoint (up to 100 per call)."""
		uncached = []
		with self.lock:
			for ip in ip_list:
				if ip not in self.cache and self._is_public_ip(ip):
					uncached.append(ip)

		if not uncached:
			return

		# ip-api batch supports up to 100 per request
		for i in range(0, len(uncached), 100):
			chunk = uncached[i:i + 100]
			body = json.dumps(chunk).encode("utf-8")
			request = Request(
				self.BATCH_URL,
				data=body,
				headers={"User-Agent": "cowrie-attack-map/1.0", "Content-Type": "application/json"},
				method="POST",
			)
			try:
				with urlopen(request, timeout=10) as response:
					results = json.loads(response.read().decode("utf-8"))
			except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
				continue

			if not isinstance(results, list):
				continue

			with self.lock:
				for result in results:
					ip_text = result.get("query", "")
					point = self._parse_result(result)
					if point and ip_text:
						self.cache[ip_text] = point.as_dict()
						self._cache_dirty = True

		self._save_cache()


class LokiClient:
	def __init__(self, config: dict[str, Any]) -> None:
		self.enabled = bool(config.get("enabled", False))
		self.poll_interval_seconds = float(config.get("poll_interval_seconds", 3))
		self.query_limit = int(config.get("query_limit", 200))
		self.lookback_seconds = int(config.get("lookback_seconds", 30))
		self.lag_ns = int(config.get("lag_seconds", 15)) * 1_000_000_000
		self.query = str(config.get("query") or '{job=~"cowrie|authlog"}')
		self.timeout = int(config.get("timeout_seconds", 15))
		self.query_url = self._build_query_url(config)
		self.auth_header = self._build_auth_header(config)

	@staticmethod
	def _build_query_url(config: dict[str, Any]) -> str:
		query_url = str(config.get("query_url") or "").strip()
		if query_url:
			return query_url

		base_url = str(config.get("base_url") or "").strip()
		if base_url:
			return base_url.rstrip("/") + "/loki/api/v1/query_range"

		push_url = str(config.get("push_url") or "").strip()
		if push_url:
			return push_url.replace("/loki/api/v1/push", "/loki/api/v1/query_range")

		return ""

	@staticmethod
	def _build_auth_header(config: dict[str, Any]) -> str:
		username = str(config.get("username") or "")
		password = str(config.get("password") or "")
		if username or password:
			token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
			return f"Basic {token}"

		push_url = str(config.get("push_url") or "").strip()
		if not push_url:
			return ""

		parts = urlsplit(push_url)
		if parts.username is None and parts.password is None:
			return ""

		raw_user = parts.username or ""
		raw_password = parts.password or ""
		token = base64.b64encode(f"{raw_user}:{raw_password}".encode("utf-8")).decode("ascii")
		return f"Basic {token}"

	def is_configured(self) -> bool:
		return self.enabled and bool(self.query_url)

	def sanitized_query_url(self) -> str:
		parts = urlsplit(self.query_url)
		if parts.username is None and parts.password is None:
			return self.query_url
		clean_netloc = parts.hostname or ""
		if parts.port:
			clean_netloc = f"{clean_netloc}:{parts.port}"
		return urlunsplit((parts.scheme, clean_netloc, parts.path, parts.query, parts.fragment))

	def fetch(self, start_ns: int, end_ns: int) -> list[tuple[dict[str, str], str, int]]:
		params = urlencode(
			{
				"query": self.query,
				"start": str(start_ns),
				"end": str(end_ns),
				"limit": str(self.query_limit),
				"direction": "forward",
			}
		)
		separator = "&" if "?" in self.sanitized_query_url() else "?"
		request_url = f"{self.sanitized_query_url()}{separator}{params}"
		headers = {"User-Agent": "cowrie-attack-map/1.0"}
		if self.auth_header:
			headers["Authorization"] = self.auth_header
		request = Request(request_url, headers=headers)

		with urlopen(request, timeout=self.timeout) as response:
			payload = json.loads(response.read().decode("utf-8"))

		results: list[tuple[dict[str, str], str, int]] = []
		data = payload.get("data") or {}
		for stream in data.get("result") or []:
			labels = {str(key): str(value) for key, value in (stream.get("stream") or {}).items()}
			for value in stream.get("values") or []:
				if not isinstance(value, list) or len(value) != 2:
					continue
				try:
					timestamp_ns = int(value[0])
				except (TypeError, ValueError):
					continue
				results.append((labels, str(value[1]), timestamp_ns))

		results.sort(key=lambda item: item[2])
		return results


class AttackMapApp:
	def __init__(self, config_path: Path) -> None:
		self.config_path = config_path
		self.config = self._load_config(config_path)
		self.event_filters = set(self.config.get("event_filters") or [])
		self.read_from_start = bool(self.config.get("read_from_start", False))
		self.dedupe_seconds = int(self.config.get("dedupe_seconds", 20))
		self.allow_dynamic_honeypots = bool(self.config.get("allow_dynamic_honeypots", True))
		self.ingest_token = str((self.config.get("ingest") or {}).get("token") or "")
		self.geo = GeoLocator(config_path.parent / self.config.get("geo_cache_file", "geo_cache.json"))
		self.loki = LokiClient(self.config.get("loki") or {})
		self.subscribers: list[queue.Queue[str]] = []
		self.subscribers_lock = threading.Lock()
		self.recent_events: deque[dict[str, Any]] = deque(maxlen=100)
		self.last_seen: dict[tuple[str, str, str], float] = {}
		self.last_seen_lock = threading.Lock()
		self.threads: list[threading.Thread] = []
		self.honeypots: list[Honeypot] = []
		self.honeypots_lock = threading.Lock()

		# Seen-set for deduplication across lag re-queries: (timestamp_ns, src_ip)
		self._seen_ts: set[tuple[int, str]] = set()
		self._seen_ts_lock = threading.Lock()

		# Diagnostic counters
		self._stats_lock = threading.Lock()
		self._stats = {
			"loki_rows_fetched": 0,
			"loki_polls": 0,
			"ingested": 0,
			"dropped_no_src_ip": 0,
			"dropped_no_honeypot": 0,
			"dropped_dedupe": 0,
			"dropped_filter": 0,
			"dropped_no_geo": 0,
			"dropped_parse_fail": 0,
		}

		self._load_honeypots_from_config()
		self._load_honeypots_from_ip_inventory()

		if not self.honeypots and not self.allow_dynamic_honeypots and not self.loki.is_configured():
			raise SystemExit("Config must define honeypots, a honeypot_ips_file, or a Loki source.")

	@staticmethod
	def _load_config(config_path: Path) -> dict[str, Any]:
		try:
			return json.loads(config_path.read_text(encoding="utf-8"))
		except FileNotFoundError as exc:
			raise SystemExit(f"Config file not found: {config_path}") from exc
		except json.JSONDecodeError as exc:
			raise SystemExit(f"Config file is not valid JSON: {exc}") from exc

	def _load_honeypots_from_config(self) -> None:
		for entry in self.config.get("honeypots", []):
			dest_ip = str(entry.get("dest_ip") or "").strip()
			latitude = self._coerce_float(entry.get("latitude"))
			longitude = self._coerce_float(entry.get("longitude"))
			label = str(entry.get("label") or "").strip()
			if (latitude is None or longitude is None) and dest_ip:
				resolved = self.geo.resolve(dest_ip)
				if resolved:
					latitude = resolved.latitude
					longitude = resolved.longitude
					if not label:
						label = resolved.label

			if latitude is None or longitude is None:
				print(f"Skipping honeypot without coordinates: {entry.get('name') or dest_ip}")
				continue

			honeypot = Honeypot(
				name=str(entry.get("name") or entry.get("sensor") or dest_ip or f"honeypot-{len(self.honeypots) + 1:02d}"),
				dest_ip=dest_ip,
				latitude=latitude,
				longitude=longitude,
				label=label,
				sensor=str(entry.get("sensor") or "").strip(),
				log_path=str(entry.get("log_path") or "").strip(),
				source="config",
			)
			self._register_honeypot(honeypot)

	def _load_honeypots_from_ip_inventory(self) -> None:
		inventory_value = self.config.get("honeypot_ips_file")
		if not inventory_value:
			default_inventory = self.config_path.parent / "ips.txt"
			if default_inventory.exists():
				inventory_value = default_inventory.name

		if not inventory_value:
			return

		inventory_path = Path(str(inventory_value))
		if not inventory_path.is_absolute():
			inventory_path = self.config_path.parent / inventory_path

		if not inventory_path.exists():
			print(f"Honeypot IP inventory not found: {inventory_path}")
			return

		content = inventory_path.read_text(encoding="utf-8")
		ip_values = [value.strip() for value in content.replace(",", " ").split() if value.strip()]
		for index, dest_ip in enumerate(ip_values, start=1):
			if self._find_matching_honeypot(dest_ip=dest_ip):
				continue

			resolved = self.geo.resolve(dest_ip)
			if not resolved:
				print(f"Could not geolocate honeypot IP from inventory: {dest_ip}")
				continue

			honeypot = Honeypot(
				name=f"honeypot-{index:02d}",
				dest_ip=dest_ip,
				latitude=resolved.latitude,
				longitude=resolved.longitude,
				label=resolved.label or dest_ip,
				source="inventory",
			)
			self._register_honeypot(honeypot)

	@staticmethod
	def _inventory_index_from_text(value: str) -> int | None:
		match = re.search(r"(?:^|[^0-9])(\d{1,3})(?:[^0-9]|$)", value)
		if not match:
			return None
		try:
			return int(match.group(1))
		except ValueError:
			return None

	@staticmethod
	def _coerce_float(value: Any) -> float | None:
		if value in (None, ""):
			return None
		try:
			return float(value)
		except (TypeError, ValueError):
			return None

	_AUTHLOG_IP_RE = re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\s+port\s+\d+")
	_AUTHLOG_IP_RE_FALLBACK = re.compile(r"\bfrom\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")
	_AUTHLOG_EVENT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
		(re.compile(r"Failed password", re.IGNORECASE), "auth.failed_password"),
		(re.compile(r"Invalid user", re.IGNORECASE), "auth.invalid_user"),
		(re.compile(r"Accepted\s+(?:password|publickey)", re.IGNORECASE), "auth.accepted"),
		(re.compile(r"Connection closed.*preauth", re.IGNORECASE), "auth.connection_closed"),
		(re.compile(r"Disconnected from", re.IGNORECASE), "auth.disconnected"),
		(re.compile(r"Unable to negotiate", re.IGNORECASE), "auth.negotiate_fail"),
		(re.compile(r"Bad protocol", re.IGNORECASE), "auth.bad_protocol"),
	]

	@classmethod
	def _parse_authlog_line(cls, line: str) -> dict[str, Any] | None:
		"""Parse a syslog auth.log line into a payload dict with src_ip and eventid."""
		ip_match = cls._AUTHLOG_IP_RE.search(line) or cls._AUTHLOG_IP_RE_FALLBACK.search(line)
		if not ip_match:
			return None
		src_ip = ip_match.group(1)
		eventid = "auth.unknown"
		for pattern, eid in cls._AUTHLOG_EVENT_PATTERNS:
			if pattern.search(line):
				eventid = eid
				break
		return {"src_ip": src_ip, "eventid": eventid}

	def _find_matching_honeypot(self, *, sensor: str = "", dest_ip: str = "", name: str = "") -> Honeypot | None:
		with self.honeypots_lock:
			for honeypot in self.honeypots:
				if sensor and honeypot.sensor and honeypot.sensor == sensor:
					return honeypot
				if dest_ip and honeypot.dest_ip and honeypot.dest_ip == dest_ip:
					return honeypot
				if name and honeypot.name == name:
					return honeypot
		return None

	def _register_honeypot(self, candidate: Honeypot) -> Honeypot:
		with self.honeypots_lock:
			for index, existing in enumerate(self.honeypots):
				matches_sensor = candidate.sensor and existing.sensor and candidate.sensor == existing.sensor
				matches_ip = candidate.dest_ip and existing.dest_ip and candidate.dest_ip == existing.dest_ip
				matches_name = candidate.name and existing.name == candidate.name
				if not (matches_sensor or matches_ip or matches_name):
					continue

				merged = Honeypot(
					name=candidate.name or existing.name,
					dest_ip=candidate.dest_ip or existing.dest_ip,
					latitude=candidate.latitude,
					longitude=candidate.longitude,
					label=candidate.label or existing.label,
					sensor=candidate.sensor or existing.sensor,
					log_path=candidate.log_path or existing.log_path,
					source=candidate.source or existing.source,
				)
				self.honeypots[index] = merged
				return merged

			self.honeypots.append(candidate)
			return candidate

	def snapshot_honeypots(self) -> list[Honeypot]:
		with self.honeypots_lock:
			return list(self.honeypots)

	def start(self) -> None:
		log_paths = sorted({honeypot.log_path for honeypot in self.snapshot_honeypots() if honeypot.log_path})
		for log_path in log_paths:
			thread = threading.Thread(target=self._tail_log, args=(log_path,), daemon=True)
			thread.start()
			self.threads.append(thread)

		if self.loki.is_configured():
			thread = threading.Thread(target=self._poll_loki, daemon=True)
			thread.start()
			self.threads.append(thread)
			print(f"Polling Loki from {self.loki.sanitized_query_url()}")

		if log_paths:
			print(f"Watching {len(log_paths)} local Cowrie log path(s)")
		elif not self.loki.is_configured():
			print("No local log files or Loki source configured. Waiting for manual ingest.")

	def _tail_log(self, log_path: str) -> None:
		path = Path(log_path)
		while not path.exists():
			print(f"Waiting for log file: {path}")
			time.sleep(3)

		print(f"Watching {path}")
		with path.open("r", encoding="utf-8") as handle:
			if not self.read_from_start:
				handle.seek(0, 2)

			while True:
				line = handle.readline()
				if not line:
					time.sleep(0.5)
					continue
				try:
					payload = json.loads(line)
				except json.JSONDecodeError:
					continue
				self.ingest_payload(payload, log_path=log_path)

	def _poll_loki(self) -> None:
		# Start behind real-time by max(lookback, lag) to catch Alloy-batched late entries
		start_ns = time.time_ns() - max(self.loki.lookback_seconds * 1_000_000_000, self.loki.lag_ns)
		while True:
			end_ns = time.time_ns()
			try:
				batch_start_ns = start_ns
				poll_rows = 0
				while batch_start_ns <= end_ns:
					rows = self.loki.fetch(batch_start_ns, end_ns)
					if not rows:
						break

					poll_rows += len(rows)

					# Parse all rows — handle both JSON (cowrie) and syslog (authlog)
					parsed: list[tuple[dict[str, str], dict[str, Any], int, str]] = []
					parse_fails = 0
					for labels, line, timestamp_ns in rows:
						job = labels.get("job", "")
						if job == "authlog":
							payload = self._parse_authlog_line(line)
							if payload is None:
								parse_fails += 1
								continue
							parsed.append((labels, payload, timestamp_ns, "authlog"))
						else:
							try:
								payload = json.loads(line)
							except json.JSONDecodeError:
								parse_fails += 1
								continue
							parsed.append((labels, payload, timestamp_ns, "cowrie"))
					if parse_fails:
						with self._stats_lock:
							self._stats["dropped_parse_fail"] += parse_fails

					# Deduplicate against seen-set (re-queries overlap due to lag window)
					new_parsed = []
					with self._seen_ts_lock:
						for entry in parsed:
							ts, src_ip = entry[2], entry[1].get("src_ip") or entry[1].get("source_ip") or ""
							key = (ts, src_ip)
							if key not in self._seen_ts:
								self._seen_ts.add(key)
								new_parsed.append(entry)
						# Prune seen-set: drop entries older than lag window + 5s buffer
						cutoff = end_ns - self.loki.lag_ns - 5_000_000_000
						self._seen_ts = {k for k in self._seen_ts if k[0] > cutoff}
					parsed = new_parsed

					# Batch-resolve all unique source IPs at once
					unique_src_ips = list({pl.get("src_ip") or pl.get("source_ip") or "" for _, pl, _, _ in parsed} - {""})
					if unique_src_ips:
						self.geo.resolve_batch(unique_src_ips)

					for labels, payload, timestamp_ns, source in parsed:
						remote_honeypot = {
							"sensor": labels.get("sensor") or labels.get("host") or payload.get("sensor") or "",
							"name": labels.get("host") or labels.get("sensor") or payload.get("sensor") or "",
							"label": labels.get("region") or labels.get("sensor") or labels.get("host") or "",
							"provider": labels.get("provider") or "",
							"dest_ip": payload.get("dst_ip") or payload.get("destination_ip") or "",
						}
						self.ingest_payload(payload, remote_honeypot=remote_honeypot, source=source)
						start_ns = max(start_ns, timestamp_ns + 1)

					if len(rows) < self.loki.query_limit:
						break

					batch_start_ns = rows[-1][2] + 1

				with self._stats_lock:
					self._stats["loki_rows_fetched"] += poll_rows
					self._stats["loki_polls"] += 1

				if poll_rows:
					with self._stats_lock:
						s = dict(self._stats)
					print(f"[poll] rows={poll_rows} ingested={s['ingested']} dropped: no_src={s['dropped_no_src_ip']} no_hp={s['dropped_no_honeypot']} dedup={s['dropped_dedupe']} filter={s['dropped_filter']} no_geo={s['dropped_no_geo']} parse_fail={s['dropped_parse_fail']}")

			except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
				print(f"Loki poll failed: {exc}")

			# Keep window anchored lag_ns behind real-time so Alloy-batched late entries aren't missed
			start_ns = max(start_ns, end_ns - self.loki.lag_ns)
			time.sleep(self.loki.poll_interval_seconds)

	def ingest_payload(self, payload: dict[str, Any], *, log_path: str = "", remote_honeypot: dict[str, Any] | None = None, source: str = "cowrie") -> bool:
		event = self._build_event(payload, log_path=log_path, remote_honeypot=remote_honeypot, source=source)
		if not event:
			return False

		message = json.dumps(event)
		self.recent_events.append(event)
		with self.subscribers_lock:
			for subscriber in list(self.subscribers):
				subscriber.put(message)
		return True

	def _resolve_honeypot(self, payload: dict[str, Any], log_path: str, remote_honeypot: dict[str, Any] | None) -> Honeypot | None:
		if remote_honeypot:
			return self._resolve_remote_honeypot(payload, remote_honeypot)

		sensor_name = str(payload.get("sensor") or "").strip()
		dest_ip = str(payload.get("dst_ip") or payload.get("destination_ip") or "").strip()
		candidates = [honeypot for honeypot in self.snapshot_honeypots() if honeypot.log_path == log_path]

		if sensor_name:
			for honeypot in candidates:
				if honeypot.sensor == sensor_name or honeypot.name == sensor_name:
					return honeypot

		if dest_ip:
			for honeypot in candidates:
				if honeypot.dest_ip == dest_ip:
					return honeypot

		if len(candidates) == 1:
			return candidates[0]
		return None

	def _resolve_remote_honeypot(self, payload: dict[str, Any], remote_honeypot: dict[str, Any]) -> Honeypot | None:
		sensor_name = str(remote_honeypot.get("sensor") or remote_honeypot.get("name") or payload.get("sensor") or "").strip()
		name = str(remote_honeypot.get("name") or sensor_name or payload.get("sensor") or "").strip()
		dest_ip = str(remote_honeypot.get("dest_ip") or payload.get("dst_ip") or payload.get("destination_ip") or "").strip()
		label = str(remote_honeypot.get("label") or remote_honeypot.get("region") or name or dest_ip).strip()
		latitude = self._coerce_float(remote_honeypot.get("latitude"))
		longitude = self._coerce_float(remote_honeypot.get("longitude"))

		existing = self._find_matching_honeypot(sensor=sensor_name, dest_ip=dest_ip, name=name)
		if not existing and not dest_ip:
			for candidate_text in (sensor_name, name, str(payload.get("sensor") or "")):
				inventory_index = self._inventory_index_from_text(candidate_text)
				if inventory_index is None:
					continue
				existing = self._find_matching_honeypot(name=f"honeypot-{inventory_index:02d}")
				if existing:
					dest_ip = existing.dest_ip
					if not label:
						label = existing.label
					break
		if existing:
			if latitude is None:
				latitude = existing.latitude
			if longitude is None:
				longitude = existing.longitude
			if not label:
				label = existing.label
			if not name:
				name = existing.name
			if not dest_ip:
				dest_ip = existing.dest_ip

		if (latitude is None or longitude is None) and dest_ip:
			resolved = self.geo.resolve(dest_ip)
			if resolved:
				latitude = resolved.latitude
				longitude = resolved.longitude
				if not label:
					label = resolved.label

		if latitude is None or longitude is None:
			return existing

		if not name:
			name = dest_ip or f"honeypot-{len(self.snapshot_honeypots()) + 1:02d}"

		candidate = Honeypot(
			name=name,
			dest_ip=dest_ip,
			latitude=latitude,
			longitude=longitude,
			label=label,
			sensor=sensor_name,
			source="remote",
		)
		if existing or self.allow_dynamic_honeypots:
			return self._register_honeypot(candidate)
		return None

	def _should_emit(self, src_ip: str, honeypot: Honeypot, eventid: str) -> bool:
		if self.event_filters and eventid not in self.event_filters:
			with self._stats_lock:
				self._stats["dropped_filter"] += 1
			return False

		key = (src_ip, honeypot.name, eventid)
		now = time.time()
		with self.last_seen_lock:
			previous = self.last_seen.get(key, 0.0)
			if now - previous < self.dedupe_seconds:
				with self._stats_lock:
					self._stats["dropped_dedupe"] += 1
				return False
			self.last_seen[key] = now
		return True

	def _build_event(self, payload: dict[str, Any], *, log_path: str, remote_honeypot: dict[str, Any] | None, source: str = "cowrie") -> dict[str, Any] | None:
		src_ip = str(payload.get("src_ip") or payload.get("source_ip") or "").strip()
		if not src_ip:
			with self._stats_lock:
				self._stats["dropped_no_src_ip"] += 1
			return None

		eventid = str(payload.get("eventid") or payload.get("event") or ("auth.unknown" if source == "authlog" else "cowrie.unknown"))
		honeypot = self._resolve_honeypot(payload, log_path, remote_honeypot)
		if not honeypot:
			with self._stats_lock:
				self._stats["dropped_no_honeypot"] += 1
			return None
		if not self._should_emit(src_ip, honeypot, eventid):
			return None

		source_geo = self.geo.resolve(src_ip)
		if not source_geo:
			with self._stats_lock:
				self._stats["dropped_no_geo"] += 1
			return None

		with self._stats_lock:
			self._stats["ingested"] += 1

		timestamp = self._normalize_timestamp(payload.get("timestamp"))
		destination_ip = str(payload.get("dst_ip") or payload.get("destination_ip") or honeypot.dest_ip)

		return {
			"timestamp": timestamp,
			"eventid": eventid,
			"src_ip": src_ip,
			"dest_ip": destination_ip,
			"src_geo": source_geo.as_dict(),
			"dest_geo": honeypot.as_geo().as_dict(),
			"honeypot": honeypot.as_dict(),
			"source": source,
		}

	@staticmethod
	def _normalize_timestamp(timestamp_value: Any) -> str:
		if isinstance(timestamp_value, str) and timestamp_value:
			try:
				if timestamp_value.endswith("Z"):
					parsed = datetime.fromisoformat(timestamp_value.replace("Z", "+00:00"))
				else:
					parsed = datetime.fromisoformat(timestamp_value)
				return parsed.astimezone(timezone.utc).isoformat()
			except ValueError:
				return timestamp_value
		return datetime.now(timezone.utc).isoformat()

	def register_subscriber(self) -> queue.Queue[str]:
		subscriber: queue.Queue[str] = queue.Queue()
		with self.subscribers_lock:
			self.subscribers.append(subscriber)
		return subscriber

	def unregister_subscriber(self, subscriber: queue.Queue[str]) -> None:
		with self.subscribers_lock:
			if subscriber in self.subscribers:
				self.subscribers.remove(subscriber)

	def bootstrap_payload(self) -> dict[str, Any]:
		return {
			"honeypots": [honeypot.as_dict() for honeypot in self.snapshot_honeypots()],
			"recent_events": list(self.recent_events),
		}

	def health_payload(self) -> dict[str, Any]:
		with self._stats_lock:
			stats = dict(self._stats)
		return {
			"honeypots": len(self.snapshot_honeypots()),
			"subscribers": len(self.subscribers),
			"recent_events": len(self.recent_events),
			"loki_enabled": self.loki.is_configured(),
			"loki_query_url": self.loki.sanitized_query_url(),
			"pipeline_stats": stats,
		}


class AttackMapHandler(BaseHTTPRequestHandler):
	server: "AttackMapServer"

	def do_GET(self) -> None:
		if self.path == "/":
			self._send_html(HTML_PAGE)
			return
		if self.path == "/api/bootstrap":
			self._send_json(self.server.app.bootstrap_payload())
			return
		if self.path == "/api/health":
			self._send_json(self.server.app.health_payload())
			return
		if self.path == "/events":
			self._stream_events()
			return
		self.send_error(HTTPStatus.NOT_FOUND, "Not found")

	def do_POST(self) -> None:
		if self.path == "/api/ingest":
			self._handle_ingest()
			return
		self.send_error(HTTPStatus.NOT_FOUND, "Not found")

	def log_message(self, format_string: str, *args: Any) -> None:
		print(f"{self.address_string()} - {format_string % args}")

	def _handle_ingest(self) -> None:
		if not self._is_authorized():
			self.send_error(HTTPStatus.UNAUTHORIZED, "Unauthorized")
			return

		content_length = int(self.headers.get("Content-Length") or "0")
		if content_length <= 0:
			self.send_error(HTTPStatus.BAD_REQUEST, "Request body required")
			return

		try:
			body = self.rfile.read(content_length)
			payload = json.loads(body.decode("utf-8"))
		except (OSError, UnicodeDecodeError, json.JSONDecodeError):
			self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
			return

		remote_honeypot = payload.get("honeypot") or payload.get("sensor") or {}
		events = payload.get("events")
		if not isinstance(events, list):
			event = payload.get("event")
			if isinstance(event, dict):
				events = [event]
			elif isinstance(payload, dict) and "src_ip" in payload:
				events = [payload]
			else:
				events = []

		accepted = 0
		for event_payload in events:
			if isinstance(event_payload, dict) and self.server.app.ingest_payload(event_payload, remote_honeypot=remote_honeypot):
				accepted += 1

		status = HTTPStatus.ACCEPTED if accepted else HTTPStatus.BAD_REQUEST
		self._send_json({"accepted": accepted, "received": len(events)}, status=status)

	def _is_authorized(self) -> bool:
		token = self.server.app.ingest_token
		if not token:
			return True

		authorization = self.headers.get("Authorization") or ""
		if authorization.startswith("Bearer "):
			provided = authorization.removeprefix("Bearer ").strip()
			return hmac.compare_digest(provided, token)

		provided = (self.headers.get("X-API-Key") or "").strip()
		return bool(provided) and hmac.compare_digest(provided, token)

	def _send_html(self, payload: str) -> None:
		encoded = payload.encode("utf-8")
		self.send_response(HTTPStatus.OK)
		self.send_header("Content-Type", "text/html; charset=utf-8")
		self.send_header("Content-Length", str(len(encoded)))
		self.end_headers()
		self.wfile.write(encoded)

	def _send_json(self, payload: dict[str, Any], *, status: HTTPStatus = HTTPStatus.OK) -> None:
		encoded = json.dumps(payload).encode("utf-8")
		self.send_response(status)
		self.send_header("Content-Type", "application/json")
		self.send_header("Cache-Control", "no-store")
		self.send_header("Content-Length", str(len(encoded)))
		self.end_headers()
		self.wfile.write(encoded)

	def _stream_events(self) -> None:
		subscriber = self.server.app.register_subscriber()
		self.send_response(HTTPStatus.OK)
		self.send_header("Content-Type", "text/event-stream")
		self.send_header("Cache-Control", "no-cache")
		self.send_header("Connection", "keep-alive")
		self.end_headers()

		try:
			while True:
				try:
					message = subscriber.get(timeout=10)
					self.wfile.write(f"data: {message}\n\n".encode("utf-8"))
				except queue.Empty:
					self.wfile.write(b": ping\n\n")
				self.wfile.flush()
		except (BrokenPipeError, ConnectionResetError, OSError):
			pass
		finally:
			self.server.app.unregister_subscriber(subscriber)


class AttackMapServer(ThreadingHTTPServer):
	def __init__(self, server_address: tuple[str, int], app: AttackMapApp) -> None:
		super().__init__(server_address, AttackMapHandler)
		self.app = app


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Realtime Cowrie attack map")
	parser.add_argument("--config", default="config.example.json", help="Path to the JSON config file")
	parser.add_argument("--host", default=None, help="Bind host override")
	parser.add_argument("--port", default=None, type=int, help="Bind port override")
	return parser.parse_args()


def main() -> None:
	args = parse_args()
	config_path = Path(args.config).expanduser().resolve()
	app = AttackMapApp(config_path)
	app.start()

	listen_config = app.config.get("listen", {})
	host = args.host or listen_config.get("host", "0.0.0.0")
	port = args.port or int(listen_config.get("port", 8080))
	server = AttackMapServer((host, port), app)
	print(f"Cowrie attack map listening on http://{host}:{port}")
	try:
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		server.server_close()


if __name__ == "__main__":
	main()