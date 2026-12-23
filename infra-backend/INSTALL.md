# מדריך התקנה והרצה בחשבון AWS נקי — CloudNine UX

המדריך הזה מסביר איך להרים את כל המערכת מאפס בחשבון AWS נקי (AWS Academy Learner Lab או חשבון רגיל עם IAM Role מתאים) בעזרת סקריפט ההתקנה האוטומטי `deploy.ps1`.

---

## דרישות מקדימות (לפני שמריצים)
1. כלי **AWS CLI v2** מותקן ומוגדר עם הרשאות פעילות של החשבון הנקי.
2. **Docker** פועל ברקע, עם התוסף **`docker buildx`** (נדרש כדי לבנות את אימג' ה-Worker ולהעלות אותו ל-ECR). Docker Desktop ו-AWS CloudShell כוללים אותו; ב-Linux מתקינים את החבילה `docker-buildx-plugin` (בחלק מההפצות `docker-buildx`). בהרצה עם <code dir="ltr">-SkipDocker</code> אין צורך ב-Docker כלל.
3. **Node.js 20+** ו-**npm** מותקנים במחשב (לבניית ה-Frontend ואתר הדמו).
4. **PowerShell 5.1+** (ב-Windows).
5. **מפתח Gemini API** תקף (מ-Google AI Studio). לא נדרש בהתקנה עם <code dir="ltr">-LlmProvider mock</code>.
6. בחשבון AWS קיימים Default VPC עם לפחות שני Subnets ציבוריים ו-IAM Role בשם `LabRole` (בחשבון AWS רגיל שאינו Learner Lab, יש ליצור Role בשם `LabRole` או לעדכן את המשתנה <code dir="ltr">$roleArn</code> ב-`deploy.ps1` ל-Role עם הרשאות Lambda, ECS, DynamoDB, S3, Step Functions ו-SNS).

---

## מבנה תיקיות קוד המקור
* <code dir="ltr">frontend/</code> — אפליקציית React + TypeScript + Tailwind CSS.
* <code dir="ltr">demo-site/</code> — אתר חנות דמו (CloudShop) שמשמש כיעד לבדיקות UX.
* <code dir="ltr">worker/</code> — קונטיינר Python + Playwright + Gemini API שרץ על ECS Fargate.
* <code dir="ltr">aws-export/lambdas/</code> — קוד המקור של 5 פונקציות ה-Lambda (`create-job`, `list-jobs`, `get-job`, `delete-job`, `finalize-job`).
* `aws-export/api-gateway-swagger.json` — הגדרת OpenAPI 3.0 (Swagger) של ה-API Gateway.
* `aws-export/step-functions-definition.json` — הגדרת ה-State Machine של Step Functions.
* `aws-export/ecs-task-definition.json` — תבנית הגדרת ה-Task ב-ECS Fargate.
* `infra-backend/deploy.ps1` — סקריפט התקנה אוטומטי מלא.

---

## שלב 1: הגדרת Credentials לחשבון הנקי
הערה: ב-AWS Academy Learner Lab ה-Credentials הזמניים מתחלפים בכל הפעלה מחדש של המעבדה, ולכן יש לעדכן אותם לפני ההתקנה. לאחר סיום ההתקנה המערכת רצה עצמאית בענן על `LabRole` ואינה תלויה ב-Credentials המקומיים.

1. פתחו את קובץ ההרשאות ב-PowerShell:

    notepad "$HOME\.aws\credentials"

2. הדביקו את בלוק ה-<code dir="ltr">[default]</code> העדכני מ-**AWS Details -> AWS CLI** ושמרו.
3. ודאו שהחיבור תקין ושמדובר בחשבון הנקי:

    aws sts get-caller-identity --output table

---

## שלב 2: הרצת סקריפט ההתקנה האוטומטי
מתוך PowerShell, היכנסו לתיקיית `infra-backend` והריצו את הסקריפט עם מפתח ה-Gemini ועם סיסמאות לשני משתמשי הבדיקה:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    cd "<PATH_TO_PROJECT>\infra-backend"
    .\deploy.ps1 -GeminiApiKey '<YOUR_GEMINI_API_KEY>' -AdminPassword '<ADMIN_PASSWORD>' -UserPassword '<USER_PASSWORD>' -NotificationEmail '<YOUR_EMAIL>'

<code dir="ltr">-AdminPassword</code> ו-<code dir="ltr">-UserPassword</code> הם חובה, ו-<code dir="ltr">-GeminiApiKey</code> חובה כשהספק הוא `gemini` (ברירת המחדל). הסיסמאות צריכות לעמוד במדיניות ברירת המחדל של Cognito: לפחות 8 תווים, עם אות גדולה, אות קטנה, ספרה ותו מיוחד.

שאר הפרמטרים אופציונליים: <code dir="ltr">-NotificationEmail</code> (כתובת לקבלת התראות סיום מ-SNS), <code dir="ltr">-AdminEmail</code>, <code dir="ltr">-UserEmail</code>, <code dir="ltr">-LlmProvider</code>, <code dir="ltr">-GeminiModel</code>, <code dir="ltr">-SkipDocker</code> ו-<code dir="ltr">-Region</code>. את <code dir="ltr">-Region</code> השאירו על `us-east-1`, כי פונקציות ה-Lambda כתובות לאזור הזה.

### התקנה בלי מפתח (`mock`)
כדי לבדוק שהתשתית עובדת בלי מפתח Gemini:

    .\deploy.ps1 -LlmProvider mock -AdminPassword '<ADMIN_PASSWORD>' -UserPassword '<USER_PASSWORD>'

במצב הזה לא נשמר מפתח ב-SSM, והממצאים והציונים בדוחות **מדומים** (simulated): הם לא תוצאה של בדיקה אמיתית של האתר, ואין להציג אותם ככאלה. למעבר ל-Gemini מריצים שוב את הסקריפט עם <code dir="ltr">-GeminiApiKey</code>.

### הרצה מתוך AWS CloudShell
ב-CloudShell משתמשים ב-PowerShell 7 (`pwsh`), ואין צורך להגדיר Credentials. בתיקיית הבית יש מעט מקום פנוי (בערך 900MB), ולכן עובדים תחת <code dir="ltr">/tmp</code>:

    cd /tmp
    git clone https://github.com/ilay-fisher/cloud-nine-customers.git
    cd cloud-nine-customers/infra-backend
    pwsh
    $env:npm_config_cache = '/tmp/npm-cache'
    ./deploy.ps1 -LlmProvider mock -AdminPassword '<ADMIN_PASSWORD>' -UserPassword '<USER_PASSWORD>'

אם הסשן מתנתק, מתחברים מחדש ומריצים שוב את אותן הפקודות. אם התיקייה <code dir="ltr">/tmp/cloud-nine-customers</code> עדיין קיימת, מדלגים על `git clone`, כי הוא נכשל כשהתיקייה קיימת. הסקריפט מדלג על מה שכבר קיים.

#### בניית האימג' של ה-Worker
הסקריפט בונה את האימג' ודוחף אותו ל-ECR בעזרת `docker buildx`, עם builder זמני מסוג `docker-container`. כך האימג' הבסיסי של Playwright (בערך 3.8GB) לא מחולץ באחסון של Docker. בסוף הריצה הסקריפט מוחק את ה-builder שהוא עצמו יצר, גם אם הבנייה נכשלה. מבין משאבי Docker הוא לא מוחק שום דבר אחר.

הסיבה שלא משתמשים ב-`docker build` רגיל: ב-CloudShell ‏Docker משתמש ב-`vfs`, שמעתיק את כל מערכת הקבצים בכל שכבה. בהרצה אחת עם ה-Dockerfile הקודם (docker 25, דיסק של 16GB ובו כ-9GB פנויים), חילוץ האימג' הבסיסי נמשך כ-118 שניות והשלב `WORKDIR` לבדו נמשך 180 שניות. עד השלב השלישי מתוך ששת השלבים של אותו Dockerfile ירד המקום הפנוי ל-3.7GB, והבנייה לא הושלמה.

אלה הנתונים שנמדדו בהרצה אחת של `deploy.ps1` ב-CloudShell (Learner Lab, אזור us-east-1, בלי אימג'ים קודמים ב-Docker, עם <code dir="ltr">-LlmProvider mock</code>, מעל פריסה קיימת):

* הסקריפט כולו הסתיים בהצלחה תוך 264 שניות.
* המקום הפנוי בדיסק ירד מ-9.3GB לשפל של 6,881MB (בדגימה כל 5 שניות).
* שכבות האימג' של Playwright לא חולצו, וה-builder שהסקריפט יצר נמחק.
* ב-API Gateway נשארו 8 integrations ו-4 routes, כמו לפני ההרצה.

לפני ההתקנה הסקריפט בודק שיש לפחות 4GB פנויים בדיסק שבו Docker שומר את הנתונים (ב-Windows וב-macOS הדיסק נמצא בתוך מכונה וירטואלית, ולכן הבדיקה מדולגת). אם חסר מקום:

1. בודקים מה תופס אותו:

   ```
   docker system df
   docker buildx ls
   ```

2. אם הסשן מתנתק באמצע הבנייה, עלול להישאר builder ששמו מתחיל ב-`cloud-nine-builder`. מוחקים אותו לפי השם שמופיע ברשימה:

   ```
   docker buildx rm <name>
   ```

3. אפשר לנקות גם שאריות של ניסיונות בנייה קודמים. שימו לב: הפקודה הבאה מוחקת את כל הקונטיינרים העצורים, הרשתות שאינן בשימוש, האימג'ים שאינם בשימוש וה-cache של הבנייה, ולכן הסקריפט לא מריץ אותה בעצמו:

   ```
   docker system prune -a
   ```

4. מריצים שוב את הסקריפט. אם האימג' כבר נמצא ב-ECR, אפשר להריץ אותו עם <code dir="ltr">-SkipDocker</code>.

### מה הסקריפט מקים אוטומטית:
1. טבלת **DynamoDB** בשם `CloudNineJobs` (`jobId` + `itemType`).
2. שלושה באקטים ייחודיים ב-**S3** לפי מספר החשבון: דוחות ומדיה (עם CORS ומדיניות Lifecycle למחיקה אוטומטית אחרי 30 יום), אחסון סטטי ל-Frontend, ואחסון סטטי לאתר הדמו.
3. נושא **Amazon SNS** בשם `cloud-nine-notifications` + רישום המייל להתראות (יש לאשר את מייל האימות שמגיע מ-AWS).
4. **Amazon Cognito User Pool** + App Client + שתי קבוצות הרשאה (`Admins` ו-`Users`) + שני משתמשים מוכנים ומאומתים לבדיקה.
5. **Amazon ECR** + בנייה והעלאה של האימג' של ה-Playwright Worker מתוך `worker/Dockerfile`.
6. **ECS Fargate Cluster** + CloudWatch Log Group (<code dir="ltr">/ecs/cloud-nine-worker-task</code>) + רישום Task Definition (`2048 CPU`, `4096 MB`).
7. פריסה והגדרת משתני סביבה של כל 5 פונקציות ה-**AWS Lambda**.
8. הקמת **AWS Step Functions** (`cloud-nine-orchestrator`) עם Map מקבילי (`MaxConcurrency: 3`), שלב `FinalizeJob` ושלב `NotifyCompletion`.
9. הקמת **HTTP API Gateway** עם CORS, **Cognito JWT Authorizer**, וכל הנתיבים (`POST /jobs`, `GET /jobs`, <code dir="ltr">GET /jobs/{jobId}</code>, <code dir="ltr">DELETE /jobs/{jobId}</code>).
10. הקמת שני **CloudWatch Alarms** (`CloudNine-Orchestrator-Failures` ו-`CloudNine-API-5xx`).
11. בניית אתר הדמו והעלאתו ל-S3, יצירת `frontend/.env` אוטומטית עם המזהים החדשים, ובניית ה-Frontend והעלאתו ל-S3.

---

## שלב 3: אימות שההתקנה עבדה
בסיום הריצה הסקריפט מדפיס את כתובת האתר (`Frontend URL`) ואת פרטי ההתחברות של שני המשתמשים:
1. היכנסו לכתובת ה-Frontend בדפדפן.
2. התחברו עם משתמש ה-**Admin** (`admin@cloudnine-demo.com` / <code dir="ltr"><ADMIN_PASSWORD></code>): ודאו שמופיעים תג `Admin` והטאב `Admin Panel`.
3. הריצו בדיקת UX על אתר הדמו (`Load CloudShop Demo` -> `Run Test`) וודאו שתוך כ-2–3 דקות מתקבל דוח עם צילומי מסך, וידאו וציון UX.
4. התנתקו והתחברו עם המשתמש הרגיל (`user@cloudnine-demo.com` / <code dir="ltr"><USER_PASSWORD></code>): ודאו שמופיע תג `User`, ש-`Admin Panel` מוסתר, ושאין גישה לבדיקות של ה-Admin.

---

## פתרון תקלות נפוצות
* **שגיאת Docker בבנייה או בהעלאה:** ודאו ש-Docker פועל לפני הרצת הסקריפט. ההודעה `no space left on device` או `ResourceExhausted` מעידה על כך שהדיסק מלא (ראו "בניית האימג' של ה-Worker" למעלה). אם האימג' כבר הועלה בעבר ורוצים לעדכן רק תשתית/Frontend, אפשר להריץ עם הדגל <code dir="ltr">-SkipDocker</code>.
* **שגיאת `AccessDenied` ב-`PutBucketPolicy`:** מדיניות ציבורית מוגדרת רק לבאקטים של ה-Frontend ושל אתר הדמו, ובאקט הדוחות נשאר חסום לגמרי. אם השגיאה מופיעה, בדקו אם מופעל בחשבון Block Public Access ברמת החשבון כולו. ייתכן גם עיכוב של כמה שניות, ואז הרצה חוזרת של `deploy.ps1` מספיקה.
* **לא מגיע מייל סיום:** ודאו שלחצתם על קישור ה-`Confirm subscription` במייל שנשלח מ-Amazon SNS.

---

## בדיקה של ריצה אחת: `verify-job.ps1`
אחרי שהרצתם בדיקה באתר, אפשר לוודא מול AWS שהיא נשמרה כמו שצריך. את מזהה הבדיקה (<code dir="ltr">job-...</code>) לוקחים מהדשבורד:

    .\verify-job.ps1 -JobId '<JOB_ID>'

הסקריפט רק קורא נתונים ולא משנה כלום. הוא מדפיס `PASS` או `FAIL` לכל בדיקה:
1. יש שורת `METADATA` לבדיקה ב-`CloudNineJobs`.
2. לכל פרסונה שנבחרה יש שורת <code dir="ltr">PERSONA#</code> במצב `COMPLETED`, עם `uxScore` ו-`reportKey`.
3. לכל שורה שהושלמה קיים `report.json` ב-S3.
4. הגישה הציבורית לבאקט הדוחות חסומה. שם הבאקט נלקח מהגדרות ה-Lambda `cloud-nine-get-job`.
5. בקבוצת הלוגים <code dir="ltr">/ecs/cloud-nine-worker-task</code> יש stream מאז תחילת הבדיקה.

אם בדיקה אחת לפחות נכשלה, הסקריפט מסתיים עם קוד יציאה 1. באזור שאינו `us-east-1` מוסיפים <code dir="ltr">-Region</code>.

---

## סודות והיסטוריית Git
מפתחות וסיסמאות מעבירים לסקריפט כפרמטרים בלבד, ולא שומרים אותם בקבצים. ערכים שנשמרו בעבר בקבצי הפרויקט עדיין קיימים בהיסטוריית Git, גם אחרי שהוסרו מהגרסה הנוכחית, והמאגר ציבורי. לכן סיסמה שהופיעה שם ונמצאת בשימוש בחשבון קיים צריך להחליף בחשבון עצמו, למשל בהרצה חוזרת של `deploy.ps1` עם סיסמאות חדשות.
