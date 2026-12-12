---
title: "Logs Are a Monitoring Layer. Most Teams Use Them as a Forensics Archive."
description: "Metrics tell you something broke. Structured logs tell you what, for whom and where. Why logs belong in monitoring, not only in the search after an incident."
date: 2026-12-12
lastmod: 2026-12-12
draft: false
excerpt: "The error rate says something is wrong. Your logs say which tenant, which operation and which dependency. That's the gap between knowing and understanding."
readtime: 7
tags: ["Logs", "Observability", "Alerting"]
card:
  panel:
    - {key: error_rate, value: "4.2%", state: error, label: "the metric"}
    - {key: tenant, value: "acme-eu", state: warn, label: "one tenant"}
    - {key: dep.status, value: "503", state: warn, label: "one dependency"}
    - {key: region, value: "eu-west-1", state: warn, label: "97% of errors"}
---

Most teams treat logs as the thing you open after the alert fires. The metrics page, the dashboard, the burn rate: that's monitoring. Logs are for the investigation afterwards. That split costs you incidents you could've caught earlier, and fixes that take twice as long as they should.

Your logs aren't a forensics archive. They're a live signal stream. Once you see them that way, it changes what you instrument, how you shape your events, and what you wire up for alerting.

## What Metrics Can't Tell You

Metrics aggregate. That's their strength: one number sums up thousands of requests per second. It's also their ceiling. When your error rate climbs to 4%, the metric tells you 4% of requests are failing. It doesn't tell you which customer or which order ID. It only tells you which endpoint or which dependency if someone added that label in advance.

Logs tell you all of that. The single event is the unit, and every field on it is queryable. The information is already there. You're probably just not monitoring with it.

Picture one incident from two seats. On the metrics dashboard, the error rate jumps from 0.2% to 4.2% inside a minute. You're on call. You see the spike, open a runbook and start checking services. Five minutes in, you still don't know where to look. The metric is an alarm, not a diagnosis.

The log stream for that same minute reads differently. `op=checkout.submit` is failing for `tenant=acme-eu`. The calls to `dep=payments-api` come back with `status=503` and `pool=exhausted`, and nearly all of it sits in `region=eu-west-1`. It isn't spreading. It isn't a cascade. It's one tenant, one dependency and one region, and the logs had that answer the moment the spike began. The metrics page only shows you that if someone built that exact breakdown before the incident.

The metric told you something was wrong. The log told you what.

{{< obs-same-incident-two-views >}}

The numbers in that figure are invented. The gap between its two halves isn't. And this is the easy case: the metric fired, and the logs only had to explain it. The harder case is the failure that never crosses the threshold. That's where logs stop being triage and start being monitoring.

## The Signal Hidden in Structured Logs

You can search free-text logs. You can query structured ones. That gap decides what your monitoring layer can actually do.

Take a payment that doesn't go through. When the log line reads `"error processing payment for user 4821"`, you can grep for it and count how often it shows up. That's about it. The string is the data, and the data is opaque. Every analysis means pattern matching against text a human typed however they felt that day.

When the same event is structured JSON, every field is its own dimension:

```json
{
  "event": "payment.failed",
  "error_type": "card_expired",
  "gateway": "stripe",
  "user_id": "4821",
  "op": "checkout.confirm"
}
```

You can filter on `gateway`, group by `error_type`, count distinct `user_id` values, and alert on any combination. What used to be a string is now a row in a dataset you can query.

This isn't a tooling difference. It's an instrumentation decision, and you make it the moment you write the log call:

```python
# String matching on this event, forever
logger.error("payment failed")

# A row you can query
logger.error(
    "payment.failed",
    extra={
        "gateway": gateway,
        "error_type": err.code,
        "user_id": user.id,
    },
)
```

The second call buys you a monitoring capability, on one condition: your logging setup has to write those fields out. Python's standard formatter drops `extra` fields unless you configure a JSON or structured formatter. The log store you query it with, whether that's Loki, OpenSearch, Datadog or anything else, comes second. The field structure is what counts, and it lives in your application code.

Consistent fields matter as much as having fields at all. A `level` field that flips between `error`, `ERROR`, `err` and `Error` across services forces every query to allow for all four. Agree on canonical field names once and enforce them through a shared logging library. Then your queries work across service boundaries with no per-service cleanup. OpenTelemetry goes one step further on levels and gives each record a numeric `SeverityNumber`, so you alert on the number and not the text. The field names in this piece are short for readability. The guides linked at the end use OpenTelemetry's own, like `error.type`.

## Log-Based Alerting: What It Catches That Thresholds Miss

Metric thresholds are tuned to aggregate behavior. You set them to ignore noise: a 0.5% wobble in error rate, a p99 spike that lasts ten seconds. That tuning is right for broad degradations. It's reliably wrong for narrow failures.

Here are three failure patterns that an aggregate rate hides and log fields make obvious. A metric can catch each one too, but only if you labelled for it before it happened.

**The narrow gateway failure.** A specific payment gateway returns 402s on a subset of transactions. The volume isn't enough to push the aggregate error rate over any alert threshold. But `gateway="stripe" AND status=402` is a clean, narrow log filter, and an alert on how often that pair shows up fires within one evaluation interval. Set it against the normal baseline, because a few declined cards an hour is business as usual and a sudden run of them isn't. Your affected customers see failures. The metric sees a rounding error.

**The small, expensive segment.** A high-value customer segment hits an undocumented rate limit on a third-party dependency. The overall error rate looks normal, because the segment is a small share of total traffic. But `customer_tier="enterprise" AND error_type="rate_limit"` is spiking in the log stream. These are the customers most likely to call your account team at 9am. The aggregate never shows it.

**The retry storm.** A retry storm is under way. From the client's side the success rate looks fine, because the retries get through in the end. Nobody built a metric for retry frequency. It's not a counter anyone thought to expose. But if you log each retry as its own event, the stream shows it plainly: `event="request.retry"` for `dep="inventory"` jumps from a handful a minute to hundreds. You count the retry events. You don't hunt for one request ID that keeps coming back. The signal was there the whole time, as long as each attempt left a record.

In all three cases, the log alert isn't a fallback for a missing metric. It's a different kind of check. Metrics summarize populations. Log-based alerts target specific conditions inside those populations. They cover different ground.

## The Right Mental Model

Metrics, traces and logs aren't three ways of capturing the same thing. They answer different questions, at different resolutions, at different query costs.

Metrics answer "what changed?" That's aggregate behavior over time. They're cheap to store and fast to query, which makes them the right fit for dashboards and burn rate calculations. Traces answer "where in the request path?" That's the sequence of spans a single request crossed on its way through your services. Logs answer "what exactly happened?" That's the full event record at the moment something occurred, with every field your instrumentation captured.

Resolution is the real difference. A metric is a summary. A log is a single event. That makes logs precise for specific conditions and expensive to query at scale. Query a week of logs across every service for a field combination you didn't index, and it's slow and costly. Query a fifteen-minute window with a specific filter, and it's fast and cheap.

The common mistake is treating logs as a fallback, the thing you reach for when metrics run out. That framing keeps logs stuck in the forensics role. Here's a better model: logs are the layer you use when metrics aren't specific enough for the question you're asking. Metrics and logs work side by side. Neither replaces the other.

## Three Prerequisites

You need three things in place before any of this works.

**The same fields everywhere.** You need structured log output with the same field names in every service. Not structured in one service and free text in another. Not `error_type` here and `err_code` there. Canonical names, enforced by a shared logging configuration or wrapper library. Without that, an alert written against one service's schema breaks silently when the events come from another.

**A store you can query live.** You need a log store you can query in near real time. Alerting needs low-latency queries against recent data, so cold storage like S3 Glacier or a cheap archive tier can't be your primary monitoring layer. The store has to filter by field on recently ingested data, fast enough to alert on. Most purpose-built log platforms can. Object storage alone can't.

**Volume control.** Your chattiest services need it. Log everything in development. In production, high-frequency `INFO` events on hot paths, like health check responses and per-request access lines, can make field-level queries too expensive long before they add any monitoring value. Filter or sample the high-volume, low-signal events so the store stays focused on what matters. Keep errors and warnings at full fidelity. Sample or drop verbose debug events at the collector.

Start with what you already investigate by hand. If there's a dashboard you open after every deployment, the conditions you check on it are the right place for your first log-based alert. Which log fields would tell you straight away what you currently find by clicking around? Alert on those. Automate the manual check.

{{< obs-scene name="log-forensics" head="12" alt="A chicken detective in a deerstalker hat sits at a desk reading a long paper scroll through a magnifying glass, beside a pile of rolled scrolls. Behind it, through a stone archway, a server rack is on fire under a cloud of black smoke, and two small chickens run past with water buckets." caption="Exhibit A: a very thorough investigation, begun slightly too late." >}}
{{< obs-say who="Detective" x="3" y="3" w="36" tail="28" >}}Fascinating. The logs say exactly what went wrong.{{< /obs-say >}}
{{< obs-say who="Hen with bucket" x="45" y="31" w="31" tail="52" >}}They've been saying it for five minutes!{{< /obs-say >}}
{{< /obs-scene >}}

- [Log-Based Monitoring: Alerting on the Evidence](/guides/log-based-monitoring/): the query patterns, log-to-metric derivation and cost controls behind this argument
- [Set Up Log-Based Alerting with Loki and Grafana](/howtos/set-up-log-based-alerting/): the walkthrough for wiring up the alerts this piece argues for
- [Structured Logging: Teaching Machines to Read](/guides/structured-logging-machine-readable/): the structured-vs-free-text distinction, in depth
- [Log Context Enrichment: Adding Meaning to Your Events](/guides/log-context-enrichment/): where the canonical fields this piece assumes actually come from
