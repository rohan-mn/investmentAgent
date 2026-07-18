# Funds API v1.1 fixes

- Replaced fuzzy MFAPI lookup with reviewed scheme codes for the configured Direct Growth funds.
- Fixed the four reported schemes:
  - Motilal Oswal Nifty Smallcap 250 Index Fund: `147623`
  - Navi Total Stock Market US Specific Equity Passive FoF: `149830`
  - ICICI Prudential Liquid Fund Direct Growth: `120197`
  - HDFC Liquid Fund Direct Growth: `119091`
- Added reviewed codes for the other configured MFAPI funds to reduce future naming failures.
- Added `chartable` and `availability_note` to instrument metadata.
- Changed the generic SGB record to `chartable=false`; it is informational until an exact tranche and data source are selected.
