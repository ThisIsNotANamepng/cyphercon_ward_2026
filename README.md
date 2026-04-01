# Cyphercon CTI Ward 2026

## Network Intrusion and Threat Hunting



## Dark Web Monitoring

### What is the dark web

- Tor handouts (Reed)
- [Diagram](https://en.wikipedia.org/wiki/Tor_(network)#/media/File:Tor_Onion_Service_Diagram.svg)
- [Tor flow](https://torflow.uncharted.software/)
- [CIA onion site](ciadotgov4sjwlzihbbgxnqg3xiyrg7so2r2o3lt5wz5ypk4sxyjstad.onion)

### Intel from the dark web

Put the following on a monitor and talk about them:

#### Forums

- [Dark Forums database leaks](https://darkforums.su/Forum-Databases)
- [Dread](https://dreadytognbh7m5nlmqsogzzlxjy75iuxkulewbhxcorupbqahact2yd.onion)
- [Ransomware gang website tracker](https://www.ransomware.live/)
- Talk about the value in monitoring the dark web, mainly knowing the threats to your organization through what gangs are attacking


Check back on this - https://darkforums.su/Thread-WillowTheFox-Transgender-Twitter-Leftist

#### Ransomware gangs wesbite

- [Anubis gang](http://om6q4a6cyipxvt7ioudxt24cw4oqu4yodmqzl25mqd2hgllymrgu4aqd.onion/)
- [Underground gang](https://47glxkuxyayqrvugfumgsblrdagvrah7gttfscgzn56eyss5wg3uvmqd.onion/)
- [Rhydisia gang](http://rhysidafohrhyy2aszi7bm32tnjat5xri65fopcxkdfxhi4tidsg7cad.onion)

#### Leaks

- [HaveIBeenPwned](https://haveibeenpwned.com/)
- [Alerts Bar](https://my.alerts.bar/search/)

## Geopolitical Influences

## Malware Analysis

## Honeypots

### Live Cowrie attack map

The dashboard reads live Cowrie events from Loki and renders source-to-destination attack lines on a map.

Current working access path:

```bash
ssh -L 3101:localhost:3100 root@cti.silaseacret.com
python main.py --config config.example.json --port 5003
```

Notes:

- `config.example.json` is set to query Loki through `http://127.0.0.1:3101/loki/api/v1/query_range`.
- Honeypot destinations are preloaded from `ips.txt`.
- If a Cowrie event does not include `dst_ip`, the app falls back to matching labels like `node-02` or `cowrie-node-02` to `honeypot-02` in the IP inventory.
- Attack lines now fade out over a few seconds instead of disappearing abruptly.
- The sample config is tuned for higher event throughput with a faster Loki poll interval, larger batch size, and much lower dedupe window.
- The sample config now uses an empty `event_filters` list and `dedupe_seconds: 0`, which means every Cowrie event type is eligible to be rendered.

## Analytic Methodologies

- [Handout](Analytic_Methodology_Handout.pdf)

## Capture The Con challenges