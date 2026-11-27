# Synthetic warehouse weather

`weather-replay.json` is a deterministic, synthetic UTC hourly series for
Harrisburg, Pennsylvania, December 7-24, 2026. It is not measured or forecast
weather. Ordinary hours are 45-65% RH; December 14-15 have a damp episode
at 85-92% RH. Temperature is illustrative.

Replay is the default demo mode and deliberately loads the full scenario,
including future days relative to the December 11 business snapshot.
Live mode uses warehouse coordinates from SCO and Open-Meteo hourly weather.
If live retrieval fails, the service records the error and replays this file.

The default 70% RH limit is a configurable operational assumption: hard candy
and candy canes can absorb moisture and become sticky in humid storage.
It is not a food safety or manufacturer storage specification.
