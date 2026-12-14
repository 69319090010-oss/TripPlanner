# TripPlanner

## ติดตั้งบน Windows
```powershell
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py app.py
```
เปิด http://127.0.0.1:5000

SQLite จะสร้างไฟล์ `tripplanner.db` อัตโนมัติ

## Deploy บน Render
Push โปรเจกต์ขึ้น GitHub แล้วเลือก New > Blueprint ใน Render เพื่อใช้ `render.yaml`
กำหนด `DATABASE_URL` เป็น PostgreSQL และ `SECRET_KEY` เป็นค่าสุ่มที่ปลอดภัย
คำสั่ง Production: `gunicorn app:app`

## ฟังก์ชัน
- Dashboard และกราฟดึงข้อมูลจริงจาก SQLAlchemy
- CRUD ทริป สถานที่ กำหนดการ และค่าใช้จ่าย
- คำนวณงบประมาณด้วย Python พร้อมตรวจสอบค่าติดลบ/จำนวนคน
- Nominatim geocoding, Overpass nearby places, Leaflet + OpenStreetMap
- รายงานค่าใช้จ่ายด้วย Chart.js

## ข้อจำกัดที่ควรทราบ
- ยังไม่มีระบบสมาชิก/ล็อกอินและสิทธิ์แยกผู้ใช้
- Explore ค้นหาและแสดงสถานที่ได้ แต่การบันทึกต้องคัดลอกชื่อ/พิกัดไปเพิ่มในหน้ารายละเอียดทริป
- ยังไม่มีระบบคำนวณเส้นทาง/เวลาเดินทางจาก routing engine
- API สาธารณะมี rate limit และอาจขัดข้อง; ควรเพิ่ม cache และ rate limiting ก่อนใช้งานจริงในวงกว้าง
- ยังไม่ได้ทดสอบ API ภายนอกในสภาพแวดล้อมนี้
