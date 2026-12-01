# Minimal report schemas

`route-inventory.json` array item:
```json
{"url":"https://example.com/path","path":"/path","states":["default"],"discovered_from":"/","reference_capture":"captures/path/reference.png","scroll_complete":false,"pagination":{"observed":false,"pages_checked":0,"stop_reason":"not inspected"},"status":"PARTIAL","blockers":[]}
```

`state-inventory.json` array item:
```json
{"route":"/path","state_id":"dialog-edit-open","trigger_sequence":["click Edit"],"role":"dialog","reference_screenshot":"...","observed_text":[],"viewport":"390x844","status":"OBSERVED"}
```

`asset-manifest.json` array item:
```json
{"source_url":"https://cdn.example.com/font.woff2","type":"font","mime":"font/woff2","used_by":["/path"],"authorized":true,"license_note":"owner-provided rights","local_path":"public/reference-assets/font.woff2","sha256":"...","download_status":"success"}
```

`parity-matrix.md`: route | reference items | local items | missing | extras | states observed | states implemented | mobile evidence | browser evidence | visual diff | status | blocker.

Redact URL query secrets, user emails, signed storage tokens and PII in all committed reports.
