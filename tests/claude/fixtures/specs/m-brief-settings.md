# Settings page — Design brief

**Goal:** A signed-in user sets the theme and the default page size once, and every list page uses them.
**Size:** M · **Status:** draft · **Stack:** Next.js, Postgres
**Problem:** The reports page resets to 25 rows and the light theme on every visit. Ticket UX-88 counts 31 complaints in one quarter.
**Success metric:** UX-88 complaints; baseline 31 a quarter; target under 5; counted by ticket label.

## Goals and non-goals
- Goal: the preference follows the user to another browser on the same device profile.
- Non-goal: per-page overrides, and preferences for signed-out visitors.
- Do not change: the query in `src/lib/paginate.ts`; the tokens in `src/styles/tokens.css`.

## Users and stories
- As an analyst I want my page size kept so that I do not set it on every visit.
- As a night-shift agent I want the dark theme kept so that the screen does not flash white.

## Approaches
Recommended: a cookie read by the layout, because it needs no migration and the server renders the right theme at once.

| | Cookie read by the layout (recommended) | Row in the users table | Browser storage only |
|---|---|---|---|
| First paint | right theme, no flash | right theme, no flash | wrong theme for about 100 ms |
| Migration | none | 1 migration, 1 column | none |
| Follows the user to another device | no | yes | no |
| Effort | about 1 day, 5 files | about 2 days, 8 files | about 0.5 day, 3 files |

## Architecture
`SettingsForm` posts to the server action `savePreferences`, which validates the values and writes the `prefs` cookie.
The root layout reads the cookie and sets `data-theme` on `<html>`.
`reports/page.tsx` reads the page size from the same helper, `readPreferences()`.

## Requirements
- R1 (must) The user can set the theme to light, dark or system.
  - R1.1 WHEN the user saves a theme THE SYSTEM SHALL render every later page with that theme without a flash of the other one.
  - R1.2 WHILE the theme is system THE SYSTEM SHALL follow the `prefers-color-scheme` value of the browser.
- R2 (must) The user can set the default page size to 10, 25 or 50.
  - R2.1 WHEN the user opens a list page with no `size` parameter THE SYSTEM SHALL show the saved number of rows.
  - R2.2 IF the saved value is not 10, 25 or 50 THEN THE SYSTEM SHALL use 25 and keep the page working.
- R3 (must) A preference is saved only for a signed-in user.
  - R3.1 IF the request has no session THEN THE SYSTEM SHALL respond with status 401 and write no cookie.
- R4 (should) The form says that the values were saved.
  - R4.1 WHEN the save succeeds THE SYSTEM SHALL show the text "Saved" next to the button within 300 ms (mockup: settings-form).
- R5 (should) The page works without JavaScript.
  - R5.1 WHERE JavaScript is off THE SYSTEM SHALL save the form with a full page post.

## Components
- `src/app/settings/page.tsx` (new): the settings page
- `src/app/settings/SettingsForm.tsx` (new): the form and its saved state
- `src/app/settings/actions.ts` (new): `savePreferences`, validation and the cookie write
- `src/lib/preferences.ts` (new): `readPreferences()` with the defaults
- `src/app/layout.tsx` (changed): sets `data-theme` from the cookie

## Assumptions
- Page sizes are 10, 25 and 50: `paginate.ts` already caps a page at 50.
- The cookie lasts 365 days: the session cookie in `src/lib/session.ts` uses the same lifetime.

## Risks and open questions
- Risk: a cached page shows the old theme. The layout marks the theme as dynamic, so it is never cached.
- Open questions: none
