# Gold reports / تقارير فرصة
The existing site is unchanged. This is an independent GitHub Actions job, not a connection to ChatGPT scheduled-task output.
Before activation, use a licensed CME-derived data feed authorized for automated access and redistribution to the intended Telegram audience. No scraping or bypassing access controls. The adapter expects normalized JSON, not a CME webpage; configure an authorized provider or internal adapter separately.
In repository Settings > Secrets and variables > Actions, create secrets:
- CME_AUTHORIZED_FEED_URL: HTTPS URL returning the JSON described below.
- CME_FEED_TOKEN: optional bearer credential.
- TELEGRAM_BOT_TOKEN: existing bot credential. Never commit or paste in chat.
Set repository variable CME_DISTRIBUTION_AUTHORIZED=true only after confirming rights. Leave GOLD_AUTO_PUBLISH unset initially.
Feed contract: exchange="CME", product="GC", as_of=YYYY-MM-DD trading session, updated_at=ISO-8601 with timezone, status="preliminary" or "final", source_url=public citation without query or credentials. future={symbol,settlement,settlement_date}. series=array of {kind:"daily"|"weekly"|"monthly",symbol,expiry,underlying,complete:boolean,strikes:[{type:"CALL"|"PUT",strike,oi,volume,oi_change}]}.
All series must be unexpired and reference the same future. Set complete=true only for full strike coverage. Do not supply fabricated data. Daily changes are not weekly changes; no historical comparison is implemented.
After merging, manually run CME gold reports with publish=false. Verify source data and destination membership separately. Then run with publish=true to send a real report to @forsah_ksa. Set GOLD_AUTO_PUBLISH=true only after successful verification. Scheduled runs target 06:00 UTC (09:00 Riyadh) weekdays; Monday includes weekly context. GitHub scheduling can be delayed. Do not rerun a successful publication: duplicate prevention across separate runs is not implemented. To pause, unset GOLD_AUTO_PUBLISH or disable the workflow.
The script self-test uses synthetic numbers only and never sends them. Logs do not contain report content or tokens.

## Connection test and scope
When the workflow is first merged to main, GitHub Actions attempts a labeled Telegram test message with no market data. If TELEGRAM_BOT_TOKEN is missing, the connection test fails explicitly. You can repeat the test manually with telegram_test=true. The updated schedule is Monday through Saturday at 06:00 UTC; Saturday is the weekly report. Keep GOLD_AUTO_PUBLISH disabled until the authorized data feed, image format, economic/news analysis, and report review are implemented and verified. The current publisher renders text from normalized CME data only.
