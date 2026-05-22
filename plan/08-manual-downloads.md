# Step 08 — Manual Downloads (9 MVP-Blocking Sources)

## Goal
Browser-download the 9 sources that are legally required for the MVP. These cover the four biggest topic gaps: habitability/repairs, security deposits, lockouts, and eviction procedure.

## Prerequisites
- Step 07 complete (ingest_all.py works and can be re-run with --force)

## Time estimate
3–4 hours of browser work. nysenate.gov requires copy-paste; HPD/courts pages are standard browser saves.

## Downloads

For each source below: open the URL in a browser, use File → Save Page As → Web Page, HTML Only, save to the exact target path shown.

---

### 1. `ny_rpl_235b` — RPL § 235-b Warranty of Habitability
- URL: `https://www.nysenate.gov/legislation/laws/RPL/235-B`
- Target: `nyc-tenant-data/raw/html/ny_rpl_235b.html`
- Note: nysenate.gov uses Cloudflare. The page may load slowly. If "Save Page As" produces a tiny file (< 5KB), the JS-rendered content wasn't captured. Instead: select all text on the page, copy, paste into a new `.html` file with a minimal wrapper:
  ```html
  <html><body><pre>PASTE TEXT HERE</pre></body></html>
  ```

### 2. `ny_rpapl_article_7` — RPAPL Article 7 Eviction Proceedings
- URL: `https://www.nysenate.gov/legislation/laws/RPA/A7`
- Target: `nyc-tenant-data/raw/html/ny_rpapl_article_7.html`
- Note: Same Cloudflare issue. Article 7 is long — use the copy-paste fallback if needed.

### 3. `ny_rpapl_768` — RPAPL § 768 Illegal Lockout
- URL: `https://www.nysenate.gov/legislation/laws/RPA/768`
- Target: `nyc-tenant-data/raw/html/ny_rpapl_768.html`
- Note: Single section, short. Copy-paste the text.

### 4. `ny_gol_7_108` — GOL § 7-108 Security Deposits
- URL: `https://www.nysenate.gov/legislation/laws/GOL/7-108`
- Target: `nyc-tenant-data/raw/html/ny_gol_7_108.html`
- Note: Critical source. Contains the 14-day return deadline and forfeiture clause.

### 5. `nyc_tenant_bill_of_rights` — NYC Tenant Bill of Rights
- URL: `https://www.nyc.gov/site/hpd/services-and-information/tenants-rights-and-responsibilities.page`
- Target: `nyc-tenant-data/raw/html/nyc_tenant_bill_of_rights.html`
- Save as HTML Only

### 6. `nyc_hpd_heat_hot_water` — HPD Heat and Hot Water
- URL: `https://www.nyc.gov/site/hpd/services-and-information/heat-hot-water.page`
- Target: `nyc-tenant-data/raw/html/nyc_hpd_heat_hot_water.html`
- Contains: 68°F/55°F rules, heat season dates, 311 process

### 7. `nyc_hpd_illegal_lockout_guide` — HPD Illegal Lockout
- URL: `https://www.nyc.gov/site/hpd/services-and-information/harassment-lockout.page`
- Target: `nyc-tenant-data/raw/html/nyc_hpd_illegal_lockout_guide.html`

### 8. `nyc_housing_maintenance_code` — NYC Housing Maintenance Code
- URL: `https://www.nyc.gov/site/hpd/services-and-information/maintenance-code.page`
- Target: `nyc-tenant-data/raw/html/nyc_housing_maintenance_code.html`
- If a PDF is available on this page, download it to `raw/pdf/nyc_housing_maintenance_code.pdf` instead

### 9. `nycourts_nonpayment_answer` — How to Answer a Nonpayment Petition
- URL: `https://www.nycourts.gov/courts/nyc/housing/tenantanswer.shtml`
- Target: `nyc-tenant-data/raw/html/nycourts_nonpayment_answer.html`
- Note: nycourts.gov 403s on bots. Use browser normally.

---

## After Downloading

### 1. Verify files exist and are non-empty

```bash
ls -la nyc-tenant-data/raw/html/ny_rpl_235b.html
ls -la nyc-tenant-data/raw/html/ny_gol_7_108.html
# etc.
```

Each file should be > 5KB. If any is < 2KB, the browser didn't capture the content.

### 2. Write minimal .meta.yml for each new file

For each source, create a sidecar file at `raw/html/{source_id}.meta.yml`:
```yaml
id: ny_rpl_235b
type: html
jurisdiction: US-NY
topic: habitability
authority_level: primary_law
url: https://www.nysenate.gov/legislation/laws/RPL/235-B
sha256: ""
bytes: 0
http_status: manual
downloaded_at: "2026-05-19T00:00:00"
```
(The sha256 and bytes don't need to be accurate for manual files.)

### 3. Add new sources to sources.yml (if not already present)

Check `sources.yml` for entries matching each source_id. If missing, add them following the existing format. Then re-run step 03's `populate_sources.py`.

### 4. Re-run ingest for new files only

```bash
cd nyc-tenant-data/pipeline
python ingest_all.py
```

New files will be ingested (existing ones skipped). Or use `--force` to re-ingest all.

## Verify Before Moving On

- [ ] All 9 files exist in `raw/html/` or `raw/pdf/` and are > 5KB
- [ ] `ny_rpl_235b.html` contains the text "warranty of habitability" when opened in a text editor
- [ ] `ny_gol_7_108.html` contains "14 days" and "security deposit"
- [ ] `nyc_hpd_heat_hot_water.html` contains "68" and "55" (the temperature requirements)
- [ ] After re-running `ingest_all.py`, `SELECT count(*) FROM chunks` increases by 100–300 compared to step 07
- [ ] `SELECT chunk_text FROM chunks WHERE source_id='ny_rpl_235b' LIMIT 3` returns readable statute text

## Next Step
→ `09-setup-embeddings.md`
