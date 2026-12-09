# Spec: UI paket A, lepas "rasa demo"

- Status: implemented
- Scope: presentation only. The rule engine, the approval gate, the audit log, `data/*.json` and the login rules
  (ADR 0001, 0012, 0013) are unchanged.

## Why

After the hackathon the app should read like a product. Signed in, the nav is already role-aware, but finance still
lands on a demo welcome page, the brand is written `reimburse-buddy`, every claim purpose ends in "(fictional)", and
the triage page opens with a hackathon pitch number ("Perkiraan waktu tersimpan").

## Changes

1. **`/` sends a signed-in user to their home.** When a session exists, `GET /` redirects (303) to
   `auth.home_for(role)` (finance → `/admin`). With the login gate off (local dev, no session) the landing page stays,
   because it is the only way around a dev instance.
2. **Brand.** The nav brand shows the existing `ICON` as a 20 px `<img alt="">` plus the text "Reimburse Buddy".
   The landing page title becomes "Selamat datang di Reimburse Buddy". Keep `<nav>` a bare element (tests read it).
3. **"(fictional)" only in the data.** A helper `display_purpose(text)` in `app.py` strips one trailing
   ` (fictional)` (case-insensitive, surrounding whitespace). Use it wherever a claim purpose or the policy company
   name is shown on a page. Audit pages (`/admin/claims/<id>/audit`) keep raw values. `data/*.json` is not edited.
4. **Time-saved box hidden in production.** On `/admin` the "Perkiraan waktu tersimpan" line and its assumption
   note render only when `auth.is_production()` is false. The "Triage hanya membaca…" note stays.
5. **Copy.**
   - Meta description: "Reimburse Buddy: ajukan klaim perjalanan, unggah bukti, dan tinjau klaim di satu tempat."
   - Footer (`ui_footer_note`): "Data contoh. Email dan pesan tidak dikirim sungguhan." The data is still
     synthetic, so the footer keeps saying so, more quietly.

Not in this package: the batch selector, the LLM budget in the nav, the demo banner and profile picker (ADR 0013,
already off in production).

## Tests

New `tests/test_web_ui_paket_a.py`:
- with a signed-in finance session (reuse the session helpers the login tests use), `GET /` is 303 to `/admin`;
  with the gate off, `GET /` is 200 and contains "Reimburse Buddy";
- the nav contains "Reimburse Buddy" and not the text `>reimburse-buddy<`;
- `display_purpose("Client visit (fictional)") == "Client visit"`, unchanged for text without the suffix;
- `/employee` and `/admin/claims/CLM-2026-0110` contain no "(fictional)";
- `/admin` shows `id="time-assumption"` outside production and not with `APP_ENV=prod` (monkeypatch
  `auth.is_production`).

Existing tests that assert the old strings are updated, not deleted.

## Done when

All tests pass, and the five pages (`/`, `/employee`, an employee claim, `/admin`, an admin claim) were checked in
the browser at desktop and 375 px width.
