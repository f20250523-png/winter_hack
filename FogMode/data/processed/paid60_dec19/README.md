## Additional 2026 RailCore sample collected 19 December 2026

The user authorized 60 additional calls on the separate key. The ledger records paid60_dec19, 60 distinct HTTP 200 responses, last header 440 credits remaining. This is independent of seasons2025 and its 80-attempt cap. Preserve the original sample. No fitting or scoring performed.

Sampling plan fixed before fetching. January and April 2026 each cover five dates per pair, AGC 12548 to 12002, NDLS 12419 to 12013, SBC 12007 to 20660. The dates differ across routes. Treat months as calendar groups. Times include IST offsets and gaps use minutes. Missing values stay blank.

- all_station_rows.csv contains all 830 station rows across 60 runs. plan.json lists site, journey date, first train and origin date, second train and origin date, calendar group.
- availability.csv contains the original minimum-data checks. Three 12419 arrivals are missing. audited_connections.csv shows the original audit for the other 27 pairs. Its started_at fallback may be unreliable. strict_connections.csv contains the sole pass (4 April, Bengaluru).
- direct_checks.csv flags when started_at equals a later departure (26 runs). direct_pairs.csv is a separate exploratory subset of 14 pairs. It ignores started_at entirely, requires direct interchange events and original upstream coverage from station fields, and checks chronology and available delay fields within one minute. It includes a 36-minute negative gap at NDLS on January 24. That date failed the original full audit. Keep these results apart from strict validation.
- checked_segments.csv contains 226 non-origin stopping departures to interchange arrivals over 27 Train 1 dates. Both endpoints have direct actuals and agree with their reported delays within one minute. Extra delay is arrival delay minus upstream departure delay. Use these for segment maths only. Split by journey date, since multiple observations on one run are dependent.
