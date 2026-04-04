---
type: dashboard
status: active
updated: 2026-04-02
tags: [dataview, dashboard, llm, navigation]
---

# Reference Dataview Dashboard

Compact Dataview surfaces for fast LLM navigation across the app-development vault.

## Active Notes by Type

```dataview
TABLE type AS Type, status AS Status, updated AS Updated
FROM ""
WHERE type AND status = "active"
SORT type ASC, updated DESC, file.name ASC
```

## All Notes by Status

```dataview
TABLE file.link AS Note, type AS Type, updated AS Updated
FROM ""
WHERE status
SORT status ASC, type ASC, updated DESC, file.name ASC
```

## Missing Metadata (Fix Queue)

```dataview
TABLE file.link AS Note, type AS Type, status AS Status
FROM ""
WHERE !type OR !status
SORT file.name ASC
```

## Generated Code-Map Notes

```dataview
TABLE file.link AS ModuleNote, hotspot_score AS Hotspot, intent_source AS IntentSource, sim_to_real_impact AS SimToRealImpact, change_risk AS ChangeRisk
FROM "60_code-map/modules"
WHERE type = "code-map-module"
SORT hotspot_score DESC, file.name ASC
```
