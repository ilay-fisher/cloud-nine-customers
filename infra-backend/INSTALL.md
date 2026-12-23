# מדריך התקנה והרצה בחשבון AWS נקי — CloudNine UX

המדריך הזה מסביר איך להרים את כל המערכת מאפס בחשבון AWS נקי (AWS Academy Learner Lab או חשבון רגיל עם IAM Role מתאים) בעזרת סקריפט ההתקנה האוטומטי <code dir="ltr">deploy.ps1</code>.

---

## דרישות מקדימות (לפני שמריצים)
1. כלי **AWS CLI v2** מותקן ומוגדר עם הרשאות פעילות של החשבון הנקי.
2. **Docker** פועל ברקע, עם התוסף **<code dir="ltr">docker buildx</code>** (נדרש כדי לבנות את אימג' ה-Worker ולהעלות אותו ל-ECR). Docker Desktop ו-AWS CloudShell כוללים אותו; ב-Linux מתקינים את החבילה <code dir="ltr">docker-buildx-plugin</code> (בחלק מההפצות <code dir="ltr">docker-buildx</code>). בהרצה עם <code dir="ltr">-SkipDocker</code> אין צורך ב-Docker כלל.
3. **Node.js** בגרסה 20 ומעלה ו-**npm** מותקנים במחשב (לבניית ה-Frontend ואתר הדמו).
4. **PowerShell** בגרסה 5.1 ומעלה (ב-Windows).
5. **מפתח Gemini API** תקף (מ-Google AI Studio). לא נדרש בהתקנה עם <code dir="ltr">-LlmProvider mock</code>.
6. בחשבון AWS קיימים Default VPC עם לפחות שני Subnets ציבוריים ו-IAM Role בשם <code dir="ltr">LabRole</code> (בחשבון AWS רגיל שאינו Learner Lab, יש ליצור Role בשם <code dir="ltr">LabRole</code> או לעדכן את המשתנה <code dir="ltr">$roleArn</code> ב-<code dir="ltr">deploy.ps1</code> ל-Role עם הרשאות Lambda, ECS, DynamoDB, S3, Step Functions ו-SNS).

---

## מבנה תיקיות קוד המקור
* <code dir="ltr">frontend/</code> — אפליקציית React + TypeScript + Tailwind CSS.
* <code dir="ltr">demo-site/</code> — אתר חנות דמו (CloudShop) שמשמש כיעד לבדיקות UX.
* <code dir="ltr">worker/</code> — קונטיינר Python + Playwright + Gemini API שרץ על ECS Fargate.
* <code dir="ltr">aws-export/lambdas/</code> — קוד המקור של 5 פונקציות ה-Lambda (<code dir="ltr">create-job</code>, <code dir="ltr">list-jobs</code>, <code dir="ltr">get-job</code>, <code dir="ltr">delete-job</code>, <code dir="ltr">finalize-job</code>).
* <code dir="ltr">aws-export/api-gateway-swagger.json</code> — הגדרת OpenAPI 3.0 (Swagger) של ה-API Gateway.
* <code dir="ltr">aws-export/step-functions-definition.json</code> — הגדרת ה-State Machine של Step Functions.
* <code dir="ltr">aws-export/ecs-task-definition.json</code> — תבנית הגדרת ה-Task ב-ECS Fargate.
* <code dir="ltr">infra-backend/deploy.ps1</code> — סקריפט התקנה אוטומטי מלא.

---

## שלב 1: הגדרת Credentials לחשבון הנקי
הערה: ב-AWS Academy Learner Lab ה-Credentials הזמניים מתחלפים בכל הפעלה מחדש של המעבדה, ולכן יש לעדכן אותם לפני ההתקנה. לאחר סיום ההתקנה המערכת רצה עצמאית בענן על <code dir="ltr">LabRole</code> ואינה תלויה ב-Credentials המקומיים.

ראשית, פתחו את קובץ ההרשאות ב-PowerShell:

```
notepad "$HOME\.aws\credentials"
```

לאחר מכן הדביקו את בלוק ה-<code dir="ltr">[default]</code> העדכני מ-**AWS Details -> AWS CLI** ושמרו.

לבסוף ודאו שהחיבור תקין ושמדובר בחשבון הנקי:

```
aws sts get-caller-identity --output table
```

---

## שלב 2: הרצת סקריפט ההתקנה האוטומטי
מתוך PowerShell, היכנסו לתיקיית <code dir="ltr">infra-backend</code> והריצו את הסקריפט עם מפתח ה-Gemini ועם סיסמאות לשני משתמשי הבדיקה:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    cd "<PATH_TO_PROJECT>\infra-backend"
    .\deploy.ps1 -GeminiApiKey '<YOUR_GEMINI_API_KEY>' -AdminPassword '<ADMIN_PASSWORD>' -UserPassword '<USER_PASSWORD>' -NotificationEmail '<YOUR_EMAIL>'

<code dir="ltr">-AdminPassword</code> ו-<code dir="ltr">-UserPassword</code> הם חובה, ו-<code dir="ltr">-GeminiApiKey</code> חובה כשהספק הוא <code dir="ltr">gemini</code> (ברירת המחדל). הסיסמאות צריכות לעמוד במדיניות ברירת המחדל של Cognito: לפחות 8 תווים, עם אות גדולה, אות קטנה, ספרה ותו מיוחד.

שאר הפרמטרים אופציונליים: <code dir="ltr">-NotificationEmail</code> (כתובת לקבלת התראות סיום מ-SNS), <code dir="ltr">-AdminEmail</code>, <code dir="ltr">-UserEmail</code>, <code dir="ltr">-LlmProvider</code>, <code dir="ltr">-GeminiModel</code>, <code dir="ltr">-SkipDocker</code> ו-<code dir="ltr">-Region</code>. את <code dir="ltr">-Region</code> השאירו על <code dir="ltr">us-east-1</code>, כי פונקציות ה-Lambda כתובות לאזור הזה.

### התקנה בלי מפתח (<code dir="ltr">mock</code>)
כדי לבדוק שהתשתית עובדת בלי מפתח Gemini:

    .\deploy.ps1 -LlmProvider mock -AdminPassword '<ADMIN_PASSWORD>' -UserPassword '<USER_PASSWORD>'

במצב הזה לא נשמר מפתח ב-SSM, והממצאים והציונים בדוחות **מדומים** (simulated): הם לא תוצאה של בדיקה אמיתית של האתר, ואין להציג אותם ככאלה. למעבר ל-Gemini מריצים שוב את הסקריפט עם <code dir="ltr">-GeminiApiKey</code>.

### הרצה מתוך AWS CloudShell
ב-CloudShell משתמשים ב-PowerShell 7 (<code dir="ltr">pwsh</code>), ואין צורך להגדיר Credentials. בתיקיית הבית יש מעט מקום פנוי (בערך 900MB), ולכן עובדים תחת <code dir="ltr">/tmp</code>:

    cd /tmp
    git clone https://github.com/ilay-fisher/cloud-nine-customers.git
    cd cloud-nine-customers/infra-backend
    pwsh
    $env:npm_config_cache = '/tmp/npm-cache'
    ./deploy.ps1 -LlmProvider mock -AdminPassword '<ADMIN_PASSWORD>' -UserPassword '<USER_PASSWORD>'

אם הסשן מתנתק, מתחברים מחדש ומריצים שוב את אותן הפקודות. אם התיקייה <code dir="ltr">/tmp/cloud-nine-customers</code> עדיין קיימת, מדלגים על <code dir="ltr">git clone</code>, כי הוא נכשל כשהתיקייה קיימת. הסקריפט מדלג על מה שכבר קיים.

#### בניית האימג' של ה-Worker
הסקריפט בונה את האימג' ודוחף אותו ל-ECR בעזרת <code dir="ltr">docker buildx</code>, עם builder זמני מסוג <code dir="ltr">docker-container</code>. כך האימג' הבסיסי של Playwright (בערך 3.8GB) לא מחולץ באחסון של Docker. בסוף הריצה הסקריפט מוחק את ה-builder שהוא עצמו יצר, גם אם הבנייה נכשלה. מבין משאבי Docker הוא לא מוחק שום דבר אחר.

הסיבה שלא משתמשים ב-<code dir="ltr">docker build</code> רגיל: ב-CloudShell המנוע של Docker משתמש ב-<code dir="ltr">vfs</code>, שמעתיק את כל מערכת הקבצים בכל שכבה. בהרצה אחת עם ה-Dockerfile הקודם (docker 25, דיסק של 16GB ובו כ-9GB פנויים), חילוץ האימג' הבסיסי נמשך כ-118 שניות והשלב <code dir="ltr">WORKDIR</code> לבדו נמשך 180 שניות. כבר בשלב השלישי מתוך ששת השלבים של אותו Dockerfile ירד המקום הפנוי ל-3.7GB, והבנייה הופסקה שם לפני שהסתיימה.

אלה הנתונים שנמדדו בהרצה אחת של <code dir="ltr">deploy.ps1</code> ב-CloudShell (Learner Lab, אזור us-east-1, בלי אימג'ים קודמים ב-Docker, עם <code dir="ltr">-LlmProvider mock</code>, מעל פריסה קיימת):

* הסקריפט כולו הסתיים בהצלחה תוך 264 שניות.
* המקום הפנוי בדיסק ירד מ-9.3GB לשפל של 6,881MB (בדגימה כל 5 שניות).
* שכבות האימג' של Playwright לא חולצו, וה-builder שהסקריפט יצר נמחק.
* ב-API Gateway נשארו 8 integrations ו-4 routes, כמו לפני ההרצה (בהתקנה הראשונה באותו חשבון נוצרו 4 integrations; ארבעת הנוספים הם שאריות של גרסה קודמת של הסקריפט).

לפני ההתקנה הסקריפט בודק שיש לפחות 4GB פנויים בדיסק שבו Docker שומר את הנתונים (ב-Windows וב-macOS הדיסק נמצא בתוך מכונה וירטואלית, ולכן הבדיקה מדולגת). אם חסר מקום:

ראשית, בודקים מה תופס אותו:

```
docker system df
docker buildx ls
```

אם הסשן מתנתק באמצע הבנייה, עלול להישאר builder ששמו מתחיל ב-<code dir="ltr">cloud-nine-builder</code>. מוחקים אותו לפי השם שמופיע ברשימה:

```
docker buildx rm <name>
```

אפשר לנקות גם שאריות של ניסיונות בנייה קודמים. שימו לב: הפקודה הבאה מוחקת את כל הקונטיינרים העצורים, הרשתות שאינן בשימוש, האימג'ים שאינם בשימוש וה-cache של הבנייה, ולכן הסקריפט לא מריץ אותה בעצמו:

```
docker system prune -a
```

בסיום מריצים שוב את הסקריפט. אם האימג' כבר נמצא ב-ECR, אפשר להריץ את הסקריפט עם <code dir="ltr">-SkipDocker</code>.

### מה הסקריפט מקים אוטומטית:
1. טבלת **DynamoDB** בשם <code dir="ltr">CloudNineJobs</code> (<code dir="ltr">jobId</code> + <code dir="ltr">itemType</code>).
2. שלושה באקטים ייחודיים ב-**S3** לפי מספר החשבון: דוחות ומדיה (עם CORS ומדיניות Lifecycle למחיקה אוטומטית אחרי 30 יום), אחסון סטטי ל-Frontend, ואחסון סטטי לאתר הדמו.
3. נושא **Amazon SNS** בשם <code dir="ltr">cloud-nine-notifications</code> + רישום המייל להתראות (יש לאשר את מייל האימות שמגיע מ-AWS).
4. **Amazon Cognito User Pool** + App Client + שתי קבוצות הרשאה (<code dir="ltr">Admins</code> ו-<code dir="ltr">Users</code>) + שני משתמשים מוכנים ומאומתים לבדיקה.
5. **Amazon ECR** + בנייה והעלאה של האימג' של ה-Playwright Worker מתוך <code dir="ltr">worker/Dockerfile</code>.
6. **ECS Fargate Cluster** + CloudWatch Log Group (<code dir="ltr">/ecs/cloud-nine-worker-task</code>) + רישום Task Definition (<code dir="ltr">2048 CPU</code>, <code dir="ltr">4096 MB</code>).
7. פריסה והגדרת משתני סביבה של כל 5 פונקציות ה-**AWS Lambda**.
8. הקמת **AWS Step Functions** (<code dir="ltr">cloud-nine-orchestrator</code>) עם Map מקבילי (<code dir="ltr">MaxConcurrency: 3</code>), שלב <code dir="ltr">FinalizeJob</code> ושלב <code dir="ltr">NotifyCompletion</code>.
9. הקמת **HTTP API Gateway** עם CORS, **Cognito JWT Authorizer**, וכל הנתיבים (<code dir="ltr">POST /jobs</code>, <code dir="ltr">GET /jobs</code>, <code dir="ltr">GET /jobs/{jobId}</code>, <code dir="ltr">DELETE /jobs/{jobId}</code>).
10. הקמת שני **CloudWatch Alarms** (<code dir="ltr">CloudNine-Orchestrator-Failures</code> ו-<code dir="ltr">CloudNine-API-5xx</code>).
11. בניית אתר הדמו והעלאתו ל-S3, יצירת <code dir="ltr">frontend/.env</code> אוטומטית עם המזהים החדשים, ובניית ה-Frontend והעלאתו ל-S3.

---

## שלב 3: אימות שההתקנה עבדה
בסיום הריצה הסקריפט מדפיס את כתובת האתר (<code dir="ltr">Frontend URL</code>) ואת פרטי ההתחברות של שני המשתמשים:
1. היכנסו לכתובת ה-Frontend בדפדפן.
2. התחברו עם משתמש ה-**Admin** (<code dir="ltr">admin@cloudnine-demo.com</code> / <code dir="ltr">&lt;ADMIN_PASSWORD&gt;</code>): ודאו שמופיעים תג <code dir="ltr">Admin</code> והטאב <code dir="ltr">Admin Panel</code>.
3. הריצו בדיקת UX על אתר הדמו (<span dir="ltr"><code>Load CloudShop Demo</code> → <code>Run Test</code></span>) וודאו שתוך כ-2–3 דקות מתקבל דוח עם צילומי מסך, וידאו וציון UX.
4. התנתקו והתחברו עם המשתמש הרגיל (<code dir="ltr">user@cloudnine-demo.com</code> / <code dir="ltr">&lt;USER_PASSWORD&gt;</code>): ודאו שמופיע תג <code dir="ltr">User</code>, ש-<code dir="ltr">Admin Panel</code> מוסתר, ושאין גישה לבדיקות של ה-Admin.

---

## פתרון תקלות נפוצות
* **שגיאת Docker בבנייה או בהעלאה:** ודאו ש-Docker פועל לפני הרצת הסקריפט. ההודעה <code dir="ltr">no space left on device</code> או <code dir="ltr">ResourceExhausted</code> מעידה על כך שהדיסק מלא (ראו "בניית האימג' של ה-Worker" למעלה). אם האימג' כבר הועלה בעבר ורוצים לעדכן רק תשתית/Frontend, אפשר להריץ עם הדגל <code dir="ltr">-SkipDocker</code>.
* **שגיאת <code dir="ltr">AccessDenied</code> ב-<code dir="ltr">PutBucketPolicy</code>:** מדיניות ציבורית מוגדרת רק לבאקטים של ה-Frontend ושל אתר הדמו, ובאקט הדוחות נשאר חסום לגמרי. אם השגיאה מופיעה, בדקו אם מופעל בחשבון Block Public Access ברמת החשבון כולו. ייתכן גם עיכוב של כמה שניות, ואז הרצה חוזרת של <code dir="ltr">deploy.ps1</code> מספיקה.
* **לא מגיע מייל סיום:** ודאו שלחצתם על קישור ה-<code dir="ltr">Confirm subscription</code> במייל שנשלח מ-Amazon SNS.

---

## בדיקה של ריצה אחת: <code dir="ltr">verify-job.ps1</code>
אחרי שהרצתם בדיקה באתר, אפשר לוודא מול AWS שהיא נשמרה כמו שצריך. את מזהה הבדיקה (<code dir="ltr">job-...</code>) לוקחים מהדשבורד:

    .\verify-job.ps1 -JobId '<JOB_ID>'

הסקריפט רק קורא נתונים ולא משנה כלום. הוא מדפיס <code dir="ltr">PASS</code> או <code dir="ltr">FAIL</code> לכל בדיקה:
1. יש שורת <code dir="ltr">METADATA</code> לבדיקה ב-<code dir="ltr">CloudNineJobs</code>.
2. לכל פרסונה שנבחרה יש שורת <code dir="ltr">PERSONA#</code> במצב <code dir="ltr">COMPLETED</code>, עם <code dir="ltr">uxScore</code> ו-<code dir="ltr">reportKey</code>.
3. לכל שורה שהושלמה קיים <code dir="ltr">report.json</code> ב-S3.
4. הגישה הציבורית לבאקט הדוחות חסומה. שם הבאקט נלקח מהגדרות ה-Lambda <code dir="ltr">cloud-nine-get-job</code>.
5. בקבוצת הלוגים <code dir="ltr">/ecs/cloud-nine-worker-task</code> יש stream מאז תחילת הבדיקה.

אם בדיקה אחת לפחות נכשלה, הסקריפט מסתיים עם קוד יציאה 1. באזור שאינו <code dir="ltr">us-east-1</code> מוסיפים <code dir="ltr">-Region</code>.

---

## סודות והיסטוריית Git
מפתחות וסיסמאות מעבירים לסקריפט כפרמטרים בלבד, ולא שומרים אותם בקבצים. ערכים שנשמרו בעבר בקבצי הפרויקט עדיין קיימים בהיסטוריית Git, גם אחרי שהוסרו מהגרסה הנוכחית, והמאגר ציבורי. לכן סיסמה שהופיעה שם ונמצאת בשימוש בחשבון קיים יש להחליף בחשבון עצמו, למשל בהרצה חוזרת של <code dir="ltr">deploy.ps1</code> עם סיסמאות חדשות.
