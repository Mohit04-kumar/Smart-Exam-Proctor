# TODO - Smart Exam Protecting Platform UI/UX Polish (Light Mode + Student Startup Look)

## Step 1: Light-mode readability fixes (CSS)
- [x] Update `frontend/static/css/styles.css`
- [x] Improve contrast for muted/secondary text in light mode
- [x] Ensure borders/shadows/cards/badges/log text are visible
- [x] Fix table/report badge contrast (Bootstrap-like `.badge` classes)

## Step 2: Landing page polish (minimal structure)
- [x] Update `frontend/templates/landing.html`
- [x] Keep existing sections, but replace the “login/register emphasis” area with About/Team/Portfolio/Projects content
- [x] Make spacing/typography feel more authored

## Step 3: Auth UI upgrades
- [ ] Update `frontend/templates/auth/login.html`
- [ ] Update `frontend/templates/auth/register.html`
- [ ] Update `frontend/static/css/styles.css` (auth focus/light-mode readability)


## Step 4: Student dashboard overflow + styling
- [ ] Update `frontend/templates/student/dashboard.html`
- [ ] Fix any margin/overflow issues (titles/log lines)
- [ ] Add subtle smooth/reveal styling using existing classes

## Step 5: Reports page visuals + light mode fixes
- [ ] Update `frontend/templates/reports/report.html`
- [ ] Enhance screenshot/event rows visuals
- [ ] Add light-mode overrides for table/badges/typography

## Step 6: Admin snapshots delete/open controls
- [ ] Update `frontend/templates/admin/snapshots.html`
- [ ] Verify route exists in `backend/app/admin/routes.py`
- [ ] If missing, add minimal delete endpoint and required template action

## Step 7: Verification
- [ ] Manual UI check in browser: light mode for landing/auth/student/admin snapshots/reports
- [ ] Verify delete/open works in admin snapshots
- [ ] Ensure no broken layout on mobile/tablet/desktop

