# LinkedIn auto-posting

`linkedin/queue.json` holds every scheduled post (the daily verse at 5:00 AM IST and the evening posters), with its time,
images and LinkedIn caption. `.github/workflows/linkedin.yml` runs every 30 minutes and posts whatever has come due to:

- **Your profile:** repository secret `LI_PERSON_TOKEN` (LinkedIn token with `openid profile w_member_social`).
- **The Company Page:** secrets `LI_ORG_TOKEN` (token with `w_organization_social`, from a page admin) and `LI_ORG_ID` (the Page's number).

Leave a secret out and that target is skipped. Progress is in `linkedin/posted.json`, so nothing is posted twice.

LinkedIn tokens last 60 days. When one expires the run turns red with "token has expired"; make a new one in the
LinkedIn developer portal (Token generator) and paste it over the old secret.

Test: Actions → LinkedIn posts → Run workflow with "Test only" ticked. To post one item now, untick it and enter its id.
