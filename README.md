# URI PC – סוכן פרסום אוטומטי
מפרסם מודעה אחת בכל הרצה לפייסבוק ולאינסטגרם, לפי `posts.json`, ומסמן אותה ב-`state.json`.
## הגדרה (פעם אחת)
1. Settings > Secrets and variables > Actions: להוסיף `META_PAGE_TOKEN`, `FB_PAGE_ID`, `IG_USER_ID`.
2. Actions > Publish next ad > Run workflow (dry run) לבדיקה, ואז dry_run כבוי לפרסום אמיתי.
## שינוי תדירות
לערוך את שורת ה-cron ב-`.github/workflows/post.yml`.
## עריכת טקסטים
לערוך `caption` או `enabled` ב-`posts.json`.
