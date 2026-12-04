---
title: "Data Masking in Telemetry: The Art of Safe Transformation"
seo_title: "Data Masking in Telemetry: Hash, Tokenise, Coarsen"
description: "Telemetry carries PII like any database. How to hash, tokenise and coarsen sensitive fields so signals stay useful, and how to pick the right tool for each."
date: 2026-06-07
lastmod: 2026-06-07
draft: false
excerpt: "Telemetry data is just as risky for PII as any database. Here's how to turn sensitive fields into safe, useful signals: hashing, tokenising, coarsening, and picking the right tool for the job."
readtime: 8
tags: ["Privacy", "OpenTelemetry", "Security", "Observability", "Collector"]
card:
  title: "Data Masking in Telemetry"
---

This guide dives straight into the how-to of transforming your data. If you're wondering which fields are trouble or what compliance wants from you, check out [Your Traces Are Leaking User Data](/guides/pii-in-telemetry/). This is about how to actually make your data safe.

{{< obs-telemetry-controls-map here="collector" >}}

## The Data Transformation Pipeline

Masking is a relay. Each stage hands off to the next, trusting the last step did its job. Miss a handoff and you leak fields you thought were safe.

{{< obs-mask-pipeline >}}

1. **Raw Telemetry**: The raw, sensitive data as it's initially collected. It contains PII, and if you export it unchanged, it lands in your trace backend indexed and searchable: a GDPR audit waiting to happen.

2. **Masking Decision**: This is where you sort the fields. Some need redaction. Others, like system metrics or anonymous usage stats, carry no personal identifiers and go through untouched.

3. **Transformation**: This is where the actual masking happens, matched to each field's type and sensitivity:
   - **Hashing**: Run sensitive data, like user IDs or email addresses, through a one-way function, and you get a fixed-length string. You can't get the original back, but you can still analyse and correlate.
   - **Tokenisation**: Swap the sensitive data for a random, unique token instead, and keep a secure lookup table that maps tokens back to original values. Only authorised systems that need re-identification get access to that table.

Which of the two you reach for is decided by the field, not by preference, and getting it wrong is the most common failure in this whole area:

{{< obs-hash-danger >}}

Hashing works when the input space is large enough that an attacker can't enumerate it. An opaque order ID with a secret salt qualifies. An email address doesn't: there are only so many email addresses in the world, and a single GPU walks the entire list in under a second. Personal identifiers get deleted or tokenised. Business identifiers get hashed.

## Transformation Examples

### User Activity Telemetry

Before transformation:

```json
{
  "event": "user_login",
  "timestamp": "2024-02-15T10:30:00Z",
  "attributes": {
    "user.email": "sarah.jones@company.com",
    "user.ip": "192.168.1.100",
    "device.id": "d789-xyz-456",
    "location": "San Francisco, CA",
    "browser": "Chrome 120.0.0",
    "login_success": true
  }
}
```

After transformation:

```json
{
  "event": "user_login",
  "timestamp": "2024-02-15T10:30:00Z",
  "attributes": {
    "user.id": "<hash_value>",
    "user.ip_prefix": "192.168.0.0/16",
    "device.type": "web_browser",
    "location.region": "US-WEST",
    "browser.family": "Chrome",
    "login_success": true
  }
}
```

## Transformation Patterns

{{< mermaid caption="Fig. — Each data type gets its own transformation: identifiers are hashed, locations are generalized, metrics are rounded, and timestamps are bucketed." >}}
graph LR
    A[/"Data input"/] --> B(Identifiers)
    A --> C(Locations)
    A --> D(Metrics)
    A --> E(Timestamps)

    B --> B1[Hash]
    C --> C1[Generalize]
    D --> D1[Round]
    E --> E1[Bucket]
    
    style A fill:#1C1C1C,stroke:#3A6FAF,color:#5B8DEF,stroke-width:1.5px,stroke-dasharray:2 2
    classDef second fill:#161616,stroke:#3A6FAF,color:#5B8DEF,stroke-width:1.5px,stroke-dasharray:2 2
    classDef third fill:#1C1C1C,stroke:#2A2A2A,color:#A8A8A0

    class B,C,D,E second;
    class B1,C1,D1,E1 third;
{{< /mermaid >}}

## Quality Control Gates

Each gate checks a structural property of the transformed data before it reaches the exporter:

{{< obs-mask-gates >}}

## Transformation Matrix

| Data Type  | Example              | Transformation | Rationale         | Result Example       |
| ---------- | -------------------- | -------------- | ----------------- | -------------------- |
| Email      | <user@company.com>     | Remove         | PII — no safe hash | *(deleted)*         |
| IP Address | 192.168.1.100        | Subnet Mask    | Network analysis  | 192.168.0.0/16       |
| Location   | San Francisco, CA    | Region Code    | Geographic trends | US-WEST              |
| Timestamp  | 2024-02-15T10:30:00Z | Time Bucket    | Pattern analysis  | 2024-02-15T10:00:00Z |

## Data Utility Preservation

The transformation must preserve the relationships between fields: statistical distributions, cross-span correlations, and time-series patterns. Lose those, and the data loses its diagnostic value:

{{< mermaid caption="Fig. — A transformation has to preserve three kinds of structure at once: statistical distributions, relationships between fields, and temporal sequence, or the masked data loses its diagnostic value." >}}

graph LR
    A[Data Value] --> B[Statistical]
    A --> C[Relational]
    A --> D[Temporal]

    B --> B1[Distributions]
    B --> B2[Aggregates]
    
    C --> C1[Dependencies]
    C --> C2[Hierarchies]
    
    D --> D1[Sequences]
    D --> D2[Patterns]
    
{{< /mermaid >}}

## Common Pitfalls and Solutions

These are the two failures that break pipelines in practice, over and over:

1. **Inconsistent Masking**

   ```json
   // Bad: Same value masked differently
   {
     "user_id": "hash1",
     "referenced_user": "hash2"  // Same user, different hash!
   }
   
   // Good: Consistent masking
   {
     "user_id": "hash1",
     "referenced_user": "hash1"  // Same user, same hash
   }
   ```

2. **Over-Masking**

   ```json
   // Bad: Losing analytical value
   {
     "region": "****",
     "response_time_ms": "****"  // Don't mask metrics!
   }
   
   // Good: Preserve useful data
   {
     "region": "US-WEST",
     "response_time_ms": 123
   }
   ```

{{< insight bookmark >}}
A good masking process turns sensitive data into safe, useful signals. The trick is picking the right transformation for each data type and sticking with it all the way through your telemetry pipeline.

{{< /insight >}}

{{< obs-mascot class="cleric" quip="I have anointed your logs with the holy redaction. The secrets are sealed, the PII is at rest. Go forth and ship." >}}

## See Also

- [Your Traces Are Leaking User Data](/guides/pii-in-telemetry/) — which fields carry risk and why, before you decide how to transform them
- [Observability Under Compliance](/guides/compliance-observability/) — where hashing vs deletion sits in the GDPR, HIPAA, SOC 2, and PCI DSS picture
- [Implementing Audit Trails with OpenTelemetry](/guides/audit-trail-implementation/) — tokenising identifiers inside a record you can't delete
- [Scrub PII from Application Logs in .NET](/howtos/scrub-pii-from-application-logs-dotnet/) — the application-level layer that applies these same techniques before the Collector ever sees the data
