# Sotuv paneli

FastAPI + aiogram + React + PostgreSQL. API, bot va sayt bitta servisda ishlaydi.

## Deploy (Koyeb / Render)
1. PostgreSQL bazasini oching (Neon, Supabase, Koyeb yoki Render Postgres).
2. @BotFather'dan bot tokenini oling.
3. Kodni GitHub'ga yuklang, "Web Service" yarating, build turi: **Dockerfile**.
4. `.env.example` dagi o'zgaruvchilarni kiriting. Health check: `/health`.
5. Faqat **1 ta instance** ishlating (bot polling rejimida).

## Lokal / Termux
    pkg install python nodejs postgresql rust binutils   # Termux
    initdb ~/pg && pg_ctl -D ~/pg start && createdb sotuv
    cp .env.example .env    # DATABASE_URL=postgresql://USER@127.0.0.1:5432/sotuv
    cd frontend && npm install && npm run build
    cd ../backend && pip install -r requirements.txt
    uvicorn app.main:app --port 8000

## Ishga tushirgandan keyin
1. `ADMIN_EMAIL` / `ADMIN_PASSWORD` bilan kiring.
2. Hisob → "Telegramni ulash" (har bir sotuvchi ham qilishi shart, aks holda xabar bormaydi).
3. Hisob → sotuvchi yarating, vazvrat rejimlarini yoqing (boshida o'chirilgan).

## Qoidalar
- Yangi buyurtma barcha ulangan sotuvchi va adminlarga boradi; birinchi qabul qilgan oladi.
- Buyurtmani ko'chirish faqat adminda.
- Holat: new → assigned → in_progress → delivered. Bekor qilinsa qoldiq tiklanadi.
- Ombor buyurtma berilganda kamayadi.
- Sotuvchi faqat o'z buyurtmasini `ID` bo'yicha qaytaradi.
- O'chirilgan sotuvchining ochiq buyurtmalari qayta "yangi" bo'ladi.
- Rasmlar bazada saqlanadi.

## TZ'ga qo'shimchalar
`images` jadvali; `users.link_token`, `users.link_expires`; endpointlar: `/api/images`, `/api/me/telegram-link`,
`/api/orders/{id}/accept`, `/api/returns/modes`, `/api/admin/stats`.
