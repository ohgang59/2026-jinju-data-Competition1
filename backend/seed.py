"""Seed an empty DB with synthetic applications (no real contact information)."""
from __future__ import annotations

from datetime import datetime, timedelta

from .db import Application, SessionLocal, init_db
from .predictor import get_predictor

DEMO = [
    {
        "biz": "표준", "category": "KOLAS교정", "subcategory": "압력(KOLAS교정)",
        "sample_name": "디지털 압력계 A-102",
        "received_at": datetime.utcnow() - timedelta(hours=4),
        "company": "데모기업 A", "business_no": "000-00-00001",
        "address": "가상 주소 A (실제 주소 아님)", "ceo": "가상대표A",
        "applicant_name": "데모담당A", "phone": "000-0000-0001",
        "mobile": "000-0000-0001", "email": "demo-a@example.invalid",
        "fax": "000-0000-0001", "payment": "웹결제",
        "report": "국문 성적서, KOLAS", "return_method": "택배회수",
        "return_address": "가상 주소 A (실제 주소 아님)",
        "notes": "성적서에 교정주기 표시 요청",
        "status": "pending",
    },
    {
        "biz": "전기인증", "category": "전기용품안전인증(KC)시험",
        "subcategory": "전기용품안전인증 전기안전시험", "sample_name": "어댑터 KC-240",
        "received_at": datetime.utcnow() - timedelta(hours=2),
        "company": "데모기업 B", "business_no": "000-00-00002",
        "address": "가상 주소 B (실제 주소 아님)",
        "ceo": "가상대표B", "applicant_name": "데모담당B",
        "phone": "000-0000-0002", "mobile": "000-0000-0002",
        "email": "demo-b@example.invalid", "fax": "000-0000-0002",
        "payment": "방문결제", "report": "국문 성적서, 일반",
        "return_method": "방문회수",
        "return_address": "가상 주소 B (실제 주소 아님)",
        "notes": "미승인 부품 포함 여부 확인 필요",
        "status": "pending",
    },
    {
        "biz": "기업지원", "category": "KTL시험", "subcategory": "역학(KTL시험)",
        "sample_name": "알루미늄 시편 AL-7",
        "received_at": datetime.utcnow() - timedelta(days=4),
        "completed_at": datetime.utcnow() - timedelta(days=1),
        "company": "데모기업 C", "business_no": "000-00-00003",
        "address": "가상 주소 C (실제 주소 아님)",
        "ceo": "가상대표C", "applicant_name": "데모담당C",
        "phone": "000-0000-0003", "mobile": "000-0000-0003",
        "email": "demo-c@example.invalid", "fax": "000-0000-0003",
        "payment": "웹결제", "report": "국문 성적서",
        "return_method": "택배회수",
        "return_address": "가상 주소 C (실제 주소 아님)",
        "notes": "파단면 사진 포함",
        "status": "completed",
    },
]


def main() -> None:
    init_db()
    pred = get_predictor()
    db = SessionLocal()
    try:
        if db.query(Application).count() > 0:
            print("DB already seeded; skipping.")
            return
        for d in DEMO:
            recv = d["received_at"].date()
            p = pred.predict(biz=d["biz"], mid=d["category"], sub=d["subcategory"],
                              received_on=recv)
            a = Application(
                **d,
                predicted_days=int(round(p["predicted_days"])),
                predicted_complete_at=datetime.fromisoformat(p["predicted_complete_at"]),
            )
            db.add(a)
        db.commit()
        print(f"seeded {len(DEMO)} applications")
    finally:
        db.close()


if __name__ == "__main__":
    main()
