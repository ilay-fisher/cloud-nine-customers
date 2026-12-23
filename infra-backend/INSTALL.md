# מדריך התקנה והרצה בחשבון AWS נקי — CloudNine UX

המדריך הזה מסביר איך להרים את כל המערכת מאפס בחשבון AWS נקי (AWS Academy Learner Lab או חשבון רגיל עם IAM Role מתאים) בעזרת סקריפט ההתקנה האוטומטי `deploy.ps1`.

---

## דרישות מקדימות (לפני שמריצים)
1. **AWS CLI v2** מותקן ומוגדר עם הרשאות פעילות של החשבון הנקי.
2. **Docker Desktop** פועל ברקע (דרוש לבנייה והעלאה של האימג' של ה-Worker ל-ECR).
3. **Node.js 20+** ו-**npm** מותקנים במחשב (לבניית ה-Frontend ואתר הדמו).
4. **PowerShell 5.1+** (ב-Windows).
5. **מפתח Gemini API** תקף (מ-Google AI Studio).
6. בחשבון AWS קיימים Default VPC עם לפחות שני Subnets ציבוריים ו-IAM Role בשם `LabRole` (בחשבון AWS רגיל שאינו Learner Lab, יש ליצור Role בשם `LabRole` או לעדכן את המשתנה `$roleArn` ב-`deploy.ps1` ל-Role עם הרשאות Lambda, ECS, DynamoDB, S3, Step Functions ו-SNS).

---

## מבנה תיקיות קוד המקור
* `frontend/` — אפליקציית React + TypeScript + Tailwind CSS.
* `demo-site/` — אתר חנות דמו (CloudShop) שמשמש כיעד לבדיקות UX.
* `worker/` — קונטיינר Python + Playwright + Gemini API שרץ על ECS Fargate.
* `aws-export/lambdas/` — קוד המקור של 5 פונקציות ה-Lambda (`create-job`, `list-jobs`, `get-job`, `delete-job`, `finalize-job`).
* `aws-export/api-gateway-swagger.json` — הגדרת OpenAPI 3.0 (Swagger) של ה-API Gateway.
* `aws-export/step-functions-definition.json` — הגדרת ה-State Machine של Step Functions.
* `aws-export/ecs-task-definition.json` — תבנית הגדרת ה-Task ב-ECS Fargate.
* `infra-backend/deploy.ps1` — סקריפט התקנה אוטומטי מלא.

---

## שלב 1: הגדרת Credentials לחשבון הנקי
הערה: ב-AWS Academy Learner Lab ה-Credentials הזמניים מתחלפים בכל הפעלה מחדש של המעבדה, ולכן יש לעדכן אותם לפני ההתקנה. לאחר סיום ההתקנה המערכת רצה עצמאית בענן על `LabRole` ואינה תלויה ב-Credentials המקומיים.

1. פתחו את קובץ ההרשאות ב-PowerShell:

    notepad "$HOME\.aws\credentials"

2. הדביקו את בלוק ה-`[default]` העדכני מ-**AWS Details -> AWS CLI** ושמרו.
3. ודאו שהחיבור תקין ושמדובר בחשבון הנקי:

    aws sts get-caller-identity --output table

---

## שלב 2: הרצת סקריפט ההתקנה האוטומטי
מתוך PowerShell, היכנסו לתיקיית `infra-backend` והריצו את הסקריפט עם מפתח ה-Gemini (ואופציונלית כתובת מייל לקבלת התראות סיום מ-SNS):

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    cd "<PATH_TO_PROJECT>\infra-backend"
    .\deploy.ps1 -GeminiApiKey "<YOUR_GEMINI_API_KEY>" -NotificationEmail "<YOUR_EMAIL>"

### מה הסקריפט מקים אוטומטית:
1. טבלת **DynamoDB** בשם `CloudNineJobs` (`jobId` + `itemType`).
2. שלושה באקטים ייחודיים ב-**S3** לפי מספר החשבון: דוחות ומדיה (עם CORS ומדיניות Lifecycle למחיקה אוטומטית אחרי 30 יום), אחסון סטטי ל-Frontend, ואחסון סטטי לאתר הדמו.
3. נושא **Amazon SNS** בשם `cloud-nine-notifications` + רישום המייל להתראות (יש לאשר את מייל האימות שמגיע מ-AWS).
4. **Amazon Cognito User Pool** + App Client + שתי קבוצות הרשאה (`Admins` ו-`Users`) + שני משתמשים מוכנים ומאומתים לבדיקה.
5. **Amazon ECR** + בנייה והעלאה של האימג' של ה-Playwright Worker מתוך `worker/Dockerfile`.
6. **ECS Fargate Cluster** + CloudWatch Log Group (`/ecs/cloud-nine-worker-task`) + רישום Task Definition (`2048 CPU`, `4096 MB`).
7. פריסה והגדרת משתני סביבה של כל 5 פונקציות ה-**AWS Lambda**.
8. הקמת **AWS Step Functions** (`cloud-nine-orchestrator`) עם Map מקבילי (`MaxConcurrency: 3`), שלב `FinalizeJob` ושלב `NotifyCompletion`.
9. הקמת **HTTP API Gateway** עם CORS, **Cognito JWT Authorizer**, וכל הנתיבים (`POST /jobs`, `GET /jobs`, `GET /jobs/{jobId}`, `DELETE /jobs/{jobId}`).
10. הקמת שני **CloudWatch Alarms** (`CloudNine-Orchestrator-Failures` ו-`CloudNine-API-5xx`).
11. בניית אתר הדמו והעלאתו ל-S3, יצירת `frontend/.env` אוטומטית עם המזהים החדשים, ובניית ה-Frontend והעלאתו ל-S3.

---

## שלב 3: אימות שההתקנה עבדה
בסיום הריצה הסקריפט מדפיס את כתובת האתר (`Frontend URL`) ואת פרטי ההתחברות של שני המשתמשים:
1. היכנסו לכתובת ה-Frontend בדפדפן.
2. התחברו עם משתמש ה-**Admin** (`admin@cloudnine-demo.com` / `<ADMIN_PASSWORD>`): ודאו שמופיעים תג `Admin` והטאב `Admin Panel`.
3. הריצו בדיקת UX על אתר הדמו (`Load CloudShop Demo` -> `Run Test`) וודאו שתוך כ-2–3 דקות מתקבל דוח עם צילומי מסך, וידאו וציון UX.
4. התנתקו והתחברו עם המשתמש הרגיל (`user@cloudnine-demo.com` / `<USER_PASSWORD>`): ודאו שמופיע תג `User`, ש-`Admin Panel` מוסתר, ושאין גישה לבדיקות של ה-Admin.

---

## פתרון תקלות נפוצות
* **שגיאת Docker בזמן Push:** ודאו ש-Docker Desktop פתוח ומחובר לפני הרצת הסקריפט. אם האימג' כבר הועלה בעבר ורוצים לעדכן רק תשתית/Frontend, אפשר להריץ עם הדגל `-SkipDocker`.
* **שגיאת הרשאות ב-S3 Policy:** קורה לפעמים בגלל עיכוב קצר אחרי פתיחת Public Access Block — פשוט מריצים שוב את `deploy.ps1` (הסקריפט אידמפוטנטי ומדלג על מה שכבר קיים).
* **לא מגיע מייל סיום:** ודאו שלחצתם על קישור ה-`Confirm subscription` במייל שנשלח מ-Amazon SNS.