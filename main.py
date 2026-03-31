#!/usr/bin/env python3

import argparse
import base64
import hmac
import ipaddress
import json
import queue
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
		:root {
			color-scheme: light;
			--bg: #08141b;
			--panel: rgba(8, 20, 27, 0.84);
			--panel-border: rgba(166, 197, 213, 0.24);
			--text: #ecf7ff;
			--muted: #a4c2d2;
			--accent: #f4b860;
			--danger: #ff6b57;
			--success: #49c97d;
		}

		* {
			box-sizing: border-box;
		}

		body {
			margin: 0;
			font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
			background:
				radial-gradient(circle at top left, rgba(244, 184, 96, 0.16), transparent 24%),
				radial-gradient(circle at 80% 20%, rgba(104, 212, 255, 0.14), transparent 20%),
				linear-gradient(180deg, #0f2430 0%, #08141b 100%);
			color: var(--text);
			min-height: 100vh;
		}

		#map {
			height: 100vh;
			width: 100vw;
		}

		.panel {
			position: fixed;
			z-index: 1000;
			backdrop-filter: blur(16px);
			background: var(--panel);
			border: 1px solid var(--panel-border);
			border-radius: 18px;
			box-shadow: 0 20px 40px rgba(0, 0, 0, 0.25);
		}

		.title-panel {
			top: 18px;
			left: 18px;
			padding: 16px 18px;
			width: min(420px, calc(100vw - 36px));
		}

		.feed-panel {
			right: 18px;
			bottom: 18px;
			width: min(420px, calc(100vw - 36px));
			max-height: min(42vh, 460px);
			overflow: hidden;
			display: flex;
			flex-direction: column;
		}

		.eyebrow {
			font-size: 11px;
			text-transform: uppercase;
			letter-spacing: 0.18em;
			color: var(--accent);
			margin-bottom: 6px;
		}

		.title-header {
			display: flex;
			align-items: center;
			justify-content: space-between;
			gap: 12px;
		}

		h1 {
			margin: 0;
			font-size: clamp(24px, 3vw, 34px);
			line-height: 1.04;
			font-weight: 700;
		}

		.subcopy {
			margin: 10px 0 0;
			color: var(--muted);
			font-size: 14px;
			line-height: 1.5;
		}

		.stats {
			display: grid;
			grid-template-columns: repeat(3, minmax(0, 1fr));
			gap: 10px;
			margin-top: 16px;
		}

		.stat {
			border: 1px solid rgba(166, 197, 213, 0.16);
			border-radius: 14px;
			padding: 10px 12px;
			background: rgba(255, 255, 255, 0.03);
		}

		.stat-label {
			font-size: 11px;
			color: var(--muted);
			text-transform: uppercase;
			letter-spacing: 0.12em;
		}

		.stat-value {
			margin-top: 6px;
			font-size: 22px;
			font-weight: 700;
		}

		.pill {
			padding: 7px 10px;
			border-radius: 999px;
			font-size: 12px;
			font-weight: 700;
			letter-spacing: 0.08em;
			text-transform: uppercase;
			border: 1px solid rgba(255, 255, 255, 0.08);
		}

		.online {
			color: var(--success);
			background: rgba(73, 201, 125, 0.14);
		}

		.offline {
			color: var(--danger);
			background: rgba(255, 107, 87, 0.14);
		}

		#feed {
			list-style: none;
			padding: 0 16px 16px;
			margin: 0;
			overflow: auto;
			display: flex;
			flex-direction: column-reverse;
			gap: 10px;
		}

		.feed-title {
			padding: 16px 16px 12px;
			font-weight: 700;
			font-size: 15px;
		}

		.feed-item {
			border: 1px solid rgba(166, 197, 213, 0.12);
			border-radius: 14px;
			padding: 12px;
			background: rgba(255, 255, 255, 0.03);
			animation: rise-in 320ms ease;
		}

		.feed-top {
			display: flex;
			justify-content: space-between;
			gap: 12px;
			margin-bottom: 6px;
			font-size: 12px;
			color: var(--muted);
		}

		.feed-main {
			font-size: 14px;
			line-height: 1.45;
		}

		.feed-main strong {
			color: var(--text);
		}

		.leaflet-container {
			background: #071118;
		}

		@keyframes rise-in {
			from {
				transform: translateY(8px);
				opacity: 0;
			}
			to {
				transform: translateY(0);
				opacity: 1;
			}
		}

		@media (max-width: 720px) {
			.title-panel,
			.feed-panel {
				width: calc(100vw - 24px);
			}

			.title-panel {
				top: 12px;
				left: 12px;
			}

			.feed-panel {
				right: 12px;
				bottom: 12px;
			}

			.stats {
				grid-template-columns: repeat(2, minmax(0, 1fr));
			}
		}
	</style>
</head>
<body>
	<div id="map"></div>

	<section class="panel title-panel">
		<div class="eyebrow">Cyphercon CTI Ward</div>
		<div class="title-header">
			<div>
				<h1>Live Cowrie Attack Map</h1>
			</div>
			<div id="status-pill" class="pill offline">Connecting</div>
		</div>
		<p class="subcopy">Cowrie events are read live from Loki and rendered as source-to-destination attack paths across your honeypot fleet.</p>
		<div class="stats">
			<div class="stat">
				<div class="stat-label">Honeypots</div>
				<div class="stat-value" id="honeypot-count">0</div>
			</div>
			<div class="stat">
				<div class="stat-label">Events Seen</div>
				<div class="stat-value" id="event-count">0</div>
			</div>
			<div class="stat">
				<div class="stat-label">Lines Active</div>
				<div class="stat-value" id="line-count">0</div>
			</div>
		</div>
	</section>

	<section class="panel feed-panel">
		<div class="feed-title">Recent Activity</div>
		<ol id="feed"></ol>
	</section>

	<script
		src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
		integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
		crossorigin=""
	></script>
	<script>
		const map = L.map("map", {
			zoomControl: true,
			preferCanvas: true,
			worldCopyJump: true,
		}).setView([22, 0], 2);

		L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
			maxZoom: 18,
			attribution: "&copy; OpenStreetMap contributors",
		}).addTo(map);

		const honeypotLayer = L.layerGroup().addTo(map);
		const attackLayer = L.layerGroup().addTo(map);
		const honeypotMarkers = new Map();
		const eventCountEl = document.getElementById("event-count");
		const lineCountEl = document.getElementById("line-count");
		const honeypotCountEl = document.getElementById("honeypot-count");
		const feedEl = document.getElementById("feed");
		const statusPillEl = document.getElementById("status-pill");

		let totalEvents = 0;
		let liveLines = 0;

		function setStatus(state, label) {
			statusPillEl.textContent = label;
			statusPillEl.classList.remove("online", "offline");
			statusPillEl.classList.add(state);
		}

		function updateCounts() {
			eventCountEl.textContent = String(totalEvents);
			lineCountEl.textContent = String(liveLines);
			honeypotCountEl.textContent = String(honeypotMarkers.size);
		}

		function escapeHtml(value) {
			return String(value)
				.replaceAll("&", "&amp;")
				.replaceAll("<", "&lt;")
				.replaceAll(">", "&gt;")
				.replaceAll('"', "&quot;")
				.replaceAll("'", "&#039;");
		}

		function honeypotKey(honeypot) {
			return honeypot.sensor || honeypot.dest_ip || honeypot.name;
		}

		function honeypotPopup(honeypot) {
			return `<strong>${escapeHtml(honeypot.name)}</strong><br>${escapeHtml(honeypot.dest_ip)}<br>${escapeHtml(honeypot.label || "")}`;
		}

		function ensureHoneypotMarker(honeypot) {
			if (!honeypot || honeypot.latitude == null || honeypot.longitude == null) {
				return;
			}

			const key = honeypotKey(honeypot);
			const latLng = [honeypot.latitude, honeypot.longitude];
			const existing = honeypotMarkers.get(key);
			if (existing) {
				existing.setLatLng(latLng);
				existing.bindPopup(honeypotPopup(honeypot));
				updateCounts();
				return;
			}

			const marker = L.circleMarker(latLng, {
				radius: 7,
				weight: 2,
				color: "#c9f1ff",
				fillColor: "#68d4ff",
				fillOpacity: 0.84,
			});
			marker.bindPopup(honeypotPopup(honeypot));
			marker.addTo(honeypotLayer);
			honeypotMarkers.set(key, marker);
			updateCounts();
		}

		function addFeedItem(event) {
			const item = document.createElement("li");
			item.className = "feed-item";
			const sourceLabel = event.src_geo.label || event.src_ip;
			const destLabel = event.dest_geo.label || event.honeypot.label || event.honeypot.name;
			item.innerHTML = `
				<div class="feed-top">
					<span>${escapeHtml(event.eventid)}</span>
					<span>${escapeHtml(new Date(event.timestamp).toLocaleTimeString())}</span>
				</div>
				<div class="feed-main">
					<strong>${escapeHtml(sourceLabel)}</strong> (${escapeHtml(event.src_ip)})
					&rarr;
					<strong>${escapeHtml(destLabel)}</strong> (${escapeHtml(event.dest_ip)})
				</div>
			`;
			feedEl.prepend(item);
			while (feedEl.children.length > 12) {
				feedEl.removeChild(feedEl.lastChild);
			}
		}

		function renderAttack(event) {
			ensureHoneypotMarker(event.honeypot);
			totalEvents += 1;
			updateCounts();
			addFeedItem(event);

			const src = [event.src_geo.latitude, event.src_geo.longitude];
			const dst = [event.dest_geo.latitude, event.dest_geo.longitude];

			const line = L.polyline([src, dst], {
				color: "#ff6b57",
				weight: 2,
				opacity: 0.86,
			}).addTo(attackLayer);

			const pulse = L.circleMarker(src, {
				radius: 5,
				weight: 1,
				color: "#ffe2dc",
				fillColor: "#ff6b57",
				fillOpacity: 0.95,
			}).addTo(attackLayer);

			line.bindTooltip(`${event.src_ip} → ${event.dest_ip}<br>${event.eventid}`);
			pulse.bindTooltip(`${event.src_ip}<br>${event.src_geo.label || "Unknown source"}`);

			liveLines += 1;
			updateCounts();

			window.setTimeout(() => {
				attackLayer.removeLayer(line);
				attackLayer.removeLayer(pulse);
				liveLines = Math.max(0, liveLines - 1);
				updateCounts();
			}, 15000);
		}

		async function bootstrap() {
			const response = await fetch("/api/bootstrap");
			if (!response.ok) {
				throw new Error(`Bootstrap failed: ${response.status}`);
			}
			const payload = await response.json();
			(payload.honeypots || []).forEach(ensureHoneypotMarker);
			(payload.recent_events || []).forEach(renderAttack);
		}

		function connect() {
			setStatus("offline", "Connecting");
			const stream = new EventSource("/events");
			stream.onopen = () => setStatus("online", "Live");
			stream.onerror = () => setStatus("offline", "Reconnecting");
			stream.onmessage = (message) => {
				const event = JSON.parse(message.data);
				renderAttack(event);
			};
		}

		bootstrap().then(connect).catch((error) => {
			console.error(error);
			setStatus("offline", "Error");
		});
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
	def __init__(self, cache_file: Path) -> None:
		self.cache_file = cache_file
		self.lock = threading.Lock()
		self.cache = self._load_cache()

	def _load_cache(self) -> dict[str, dict[str, Any]]:
		if not self.cache_file.exists():
			return {}
		try:
			return json.loads(self.cache_file.read_text(encoding="utf-8"))
		except (OSError, json.JSONDecodeError):
			return {}

	def _save_cache(self) -> None:
		self.cache_file.write_text(json.dumps(self.cache, indent=2, sort_keys=True), encoding="utf-8")

	def resolve(self, ip_address_text: str) -> GeoPoint | None:
		with self.lock:
			cached = self.cache.get(ip_address_text)
			if cached:
				return GeoPoint(**cached)

		try:
			ip_obj = ipaddress.ip_address(ip_address_text)
		except ValueError:
			return None

		if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_multicast or ip_obj.is_reserved:
			return None

		request = Request(
			f"http://ip-api.com/json/{ip_address_text}?fields=status,country,regionName,city,lat,lon,query",
			headers={"User-Agent": "cowrie-attack-map/1.0"},
		)

		try:
			with urlopen(request, timeout=5) as response:
				payload = json.loads(response.read().decode("utf-8"))
		except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
			return None

		if payload.get("status") != "success":
			return None

		label_bits = [part for part in (payload.get("city"), payload.get("regionName"), payload.get("country")) if part]
		point = GeoPoint(
			label=", ".join(label_bits) or ip_address_text,
			latitude=float(payload["lat"]),
			longitude=float(payload["lon"]),
			country=payload.get("country", ""),
			region=payload.get("regionName", ""),
			city=payload.get("city", ""),
		)

		with self.lock:
			self.cache[ip_address_text] = point.as_dict()
			self._save_cache()

		return point


class LokiClient:
	def __init__(self, config: dict[str, Any]) -> None:
		self.enabled = bool(config.get("enabled", False))
		self.poll_interval_seconds = float(config.get("poll_interval_seconds", 3))
		self.query_limit = int(config.get("query_limit", 200))
		self.lookback_seconds = int(config.get("lookback_seconds", 30))
		self.query = str(config.get("query") or '{job="cowrie"}')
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
	def _coerce_float(value: Any) -> float | None:
		if value in (None, ""):
			return None
		try:
			return float(value)
		except (TypeError, ValueError):
			return None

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
		start_ns = time.time_ns() - (self.loki.lookback_seconds * 1_000_000_000)
		while True:
			end_ns = time.time_ns()
			try:
				for labels, line, timestamp_ns in self.loki.fetch(start_ns, end_ns):
					try:
						payload = json.loads(line)
					except json.JSONDecodeError:
						continue
					remote_honeypot = {
						"sensor": labels.get("sensor") or labels.get("host") or payload.get("sensor") or "",
						"name": labels.get("host") or labels.get("sensor") or payload.get("sensor") or "",
						"label": labels.get("region") or labels.get("sensor") or labels.get("host") or "",
						"provider": labels.get("provider") or "",
						"dest_ip": payload.get("dst_ip") or payload.get("destination_ip") or "",
					}
					self.ingest_payload(payload, remote_honeypot=remote_honeypot)
					start_ns = max(start_ns, timestamp_ns + 1)
			except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
				print(f"Loki poll failed: {exc}")

			start_ns = max(start_ns, end_ns)
			time.sleep(self.loki.poll_interval_seconds)

	def ingest_payload(self, payload: dict[str, Any], *, log_path: str = "", remote_honeypot: dict[str, Any] | None = None) -> bool:
		event = self._build_event(payload, log_path=log_path, remote_honeypot=remote_honeypot)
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
			return False

		key = (src_ip, honeypot.name, eventid)
		now = time.time()
		with self.last_seen_lock:
			previous = self.last_seen.get(key, 0.0)
			if now - previous < self.dedupe_seconds:
				return False
			self.last_seen[key] = now
		return True

	def _build_event(self, payload: dict[str, Any], *, log_path: str, remote_honeypot: dict[str, Any] | None) -> dict[str, Any] | None:
		src_ip = str(payload.get("src_ip") or payload.get("source_ip") or "").strip()
		if not src_ip:
			return None

		eventid = str(payload.get("eventid") or payload.get("event") or "cowrie.unknown")
		honeypot = self._resolve_honeypot(payload, log_path, remote_honeypot)
		if not honeypot or not self._should_emit(src_ip, honeypot, eventid):
			return None

		source_geo = self.geo.resolve(src_ip)
		if not source_geo:
			return None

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
		return {
			"honeypots": len(self.snapshot_honeypots()),
			"subscribers": len(self.subscribers),
			"recent_events": len(self.recent_events),
			"loki_enabled": self.loki.is_configured(),
			"loki_query_url": self.loki.sanitized_query_url(),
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